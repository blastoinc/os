#!/usr/bin/env python3
"""BlastoSpec coverage check. Reads .blastospec files by default and still reads .json specs.

Usage: python3 scripts/blastospec_coverage.py [--root DIR] [--repos DIR] [--report FILE] [--json]
Each check is off, warn or required. Defaults are warn.
In GitHub Actions it also prints annotations: on stdout with the text report, on stderr with --json.
Exit status: 0 when no required check failed, 1 when one did, 2 when the enforcement settings are invalid.
"""
import json
import os
import posixpath
import re
import sys
from pathlib import Path

CHECKS = ["coverage_check", "require_spec", "cross_repo", "scheduled_review", "pr_reminder"]
LEVELS = ["off", "warn", "required"]
SETTINGS_FILE = "blastospec.enforcement.json"
# Settings that belong to other BlastoSpec tools. Their levels are checked here but not used.
OTHER_SETTINGS = ["spec_ask_check"]
SKIP_DIRS = {".git", "node_modules", "vendor", "target", "build", "dist", "out", "coverage", ".dart_tool", ".build", "Pods", "spec", "docs", "test", "tests", "__pycache__", ".wrangler", "examples", "verification", ".github", "benchmarks"}
SOURCE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".dart", ".rs", ".swift", ".kt", ".blasto"}
METHODS = "GET|POST|PUT|PATCH|DELETE|WS|HEAD|OPTIONS"
QUOTE = "[\"'\x60]"
STRING = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\x60(?:\\.|[^\x60\\])*\x60'
INTERP = r"\$(?:\w+|\{(?:[^{}]|\{[^}]*\})*\})"
# The string forms of each language: opening pattern, spans lines, \ escapes, start of an interpolation.
TRIPLE, SINGLE = "\"\"\"|\'\'\'", "[\"']"
JS_STRINGS = [("\x60", True, True, "${"), (SINGLE, False, True, "")]
STRING_FORMS = {
    **dict.fromkeys([".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"], JS_STRINGS),
    ".py": [(TRIPLE, True, True, ""), (SINGLE, False, True, "")],
    ".dart": [(r"\br(?:" + TRIPLE + ")", True, False, ""), (r"\br" + SINGLE, False, False, ""),
              (TRIPLE, True, True, "${"), (SINGLE, False, True, "${")],
    ".rs": [(r'\b[bc]?r#*"', True, False, ""), ('"', True, True, "")],
    ".swift": [('#+"""', True, False, ""), ('#+"', False, False, ""), ('"""', True, True, "\\("), ('"', False, True, "\\(")],
    ".kt": [('"""', True, False, "${"), ('"', False, True, "${")],
}
NESTED_COMMENTS = {".dart", ".rs", ".swift", ".kt"}
CHARACTER = r"'(?:\\[^'\n]{1,10}|\\'|[^\\'\n])'"  # In Rust and Kotlin. A Rust lifetime such as 'a does not match.
JS_REGEX = re.compile(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/")
JSX_CLOSE = re.compile(r"/[\w.:-]*\s*>")
# A / after one of these starts a regular expression, unless </ closes a JSX tag. After anything else it divides.
BEFORE_JS_REGEX = re.compile(r"(?:^|[<(,=:\[!&|?{;+*%~^-]|=>|\b(?:return|typeof|case|in|of|delete|void|throw|else|do|await|yield))$")


def arg(name, fallback=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else fallback


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def settings(root):
    """Return the level of each check and every problem that makes the settings invalid."""
    result = {k: "warn" for k in CHECKS}
    problems = []
    file = root / SETTINGS_FILE
    data = {}
    if file.exists() or file.is_symlink():
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                problems.append(f"{SETTINGS_FILE} must be a JSON object")
                data = {}
        except OSError:
            problems.append(f"{SETTINGS_FILE} cannot be read")
        except ValueError:
            problems.append(f"{SETTINGS_FILE} is not valid JSON")
    for key, value in data.items():
        if key not in CHECKS + OTHER_SETTINGS:
            problems.append(f"{SETTINGS_FILE}: {key} is not a known check")
        elif value not in LEVELS:
            problems.append(f"{SETTINGS_FILE}: {key} must be off, warn or required")
        elif key in CHECKS:
            result[key] = value
    # Repository variables on GitHub, Bitbucket and Origin override the file when set.
    for key in CHECKS + OTHER_SETTINGS:
        value = os.environ.get("BLASTOSPEC_" + key.upper(), "").strip().lower()
        if not value:
            continue
        if value not in LEVELS:
            problems.append(f"BLASTOSPEC_{key.upper()} must be off, warn or required")
        elif key in CHECKS:
            result[key] = value
    return result, problems


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if Path(name).suffix in SOURCE_EXT and not re.search(r"\.(test|spec)\.[cm]?[jt]s$|_test\.dart$|^test[-_]", name):
                yield Path(dirpath) / name


def spec_files(root):
    spec = root / "spec"
    found = []
    if spec.is_dir():
        for p in sorted(spec.rglob("*")):
            if not p.is_file():
                continue
            if p.name.endswith(".blastospec"):
                found.append(p)
            elif p.name.endswith(".json") and not re.search(r"(results|proposal|candidate)[^/]*\.json$", p.name):
                found.append(p)
    names = set(found)
    # Prefer name.blastospec over name.json when both exist.
    return [p for p in found if not (p.name.endswith(".json") and p.with_suffix(".blastospec") in names)]


def params(p):
    """Drop the query and write every parameter as {}."""
    return re.sub(r"\$\{(?:[^{}]|\{[^}]*\})*\}|\$[A-Za-z_][\w.]*|:[A-Za-z_]\w*|\{[^}]*\}|<[^>]*>", "{}", p).split("?")[0]


def norm(p):
    return params(p).rstrip("/") or "/"


def norm_route(p):
    """Normalize a route. A prefix keeps its trailing slash and *."""
    return params(p[:-1]) + "*" if p.endswith("*") else norm(p)


def provided(text):
    """Return a spec's text without its consumes lists, which describe other services."""
    def strip(value):
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k != "consumes"}
        return [strip(v) for v in value] if isinstance(value, list) else value

    try:
        return json.dumps(strip(json.loads(text)), ensure_ascii=False)
    except ValueError:
        # The lists cannot be separated in a file that does not parse, so it must not count as coverage.
        return "" if re.search(r'"consumes"\s*:', text) else text


def spec_entries(texts):
    """Collect the (method, path) pairs that specs provide, leaving out endpoints they only consume.

    The method is empty when only a path is given.
    """
    entries = set()

    def visit(value):
        if isinstance(value, dict):
            method, path = value.get("method"), value.get("path")
            if isinstance(method, str) and isinstance(path, str) and path.startswith("/"):
                entries.add((method.strip().upper(), norm(path)))
        if isinstance(value, (dict, list)):
            for item in value.values() if isinstance(value, dict) else value:
                visit(item)

    for text in map(provided, texts):
        try:
            visit(json.loads(text))
        except ValueError:
            pass
        for m in re.finditer(r"\b(" + METHODS + r") (/(?:" + INTERP + r"|[^\s\"'\x60,;)\]\\])*)", text):
            entries.add((m.group(1), norm(m.group(2).rstrip(".:"))))
        entries |= {("", norm(m)) for m in re.findall(r"/(?:api|v1)/[A-Za-z0-9_/:{}$.-]*", text)}
        entries |= {("", norm(m)) for m in re.findall(r'"path"\s*:\s*"(/[^"\s]*)"', text)}
    return entries


def spec_references(text):
    """Yield (reference, glob pattern under the root) for each spec file that a document names."""
    for word in re.split(r"[\s()\[\]{}<>\"'\x60,;|]+", text):
        m = re.match(r".+\.(?:blastospec|json)(?![\w-]|\.\w)", word)
        if not m:
            continue
        ref = re.sub(r"^(?:\*\*(?!/)|[*_](?=\.?/?spec/))", "", m.group(0))  # Markdown emphasis
        ref = re.sub(r"^\.?/", "", ref)
        if ref.startswith("spec/"):
            yield ref, ref
        elif "/" not in ref:
            yield ref, "spec/**/" + ref


def matches(root, pattern):
    """Files that a literal path or a *, ** or ? wildcard names."""
    try:
        return {f for f in root.glob(pattern) if f.is_file()}
    except ValueError:
        return set()


def strip_comments(text, suffix):
    """Drop the comments of a source that is not Blasto. Strings stay whole, so "https://" is not a comment.

    Text that cannot be read with certainty is kept, because a dropped route would pass unnoticed.
    """
    forms, js = STRING_FORMS[suffix], STRING_FORMS[suffix] is JS_STRINGS
    parts = [r"(?P<line>#[^\n]*)"] if suffix == ".py" else [r"(?P<line>//[^\n]*)", r"(?P<block>/\*)"]
    if suffix in {".rs", ".kt"}:
        parts.append(CHARACTER)
    parts += [f"(?P<s{n}>{form[0]})" for n, form in enumerate(forms)]
    token = re.compile("|".join(parts + [r"[(){}]"] + ["(?P<slash>/)"] * js))
    out = []

    def block_end(i):
        depth = 1
        for m in re.compile(r"/\*|\*/" if suffix in NESTED_COMMENTS else r"\*/").finditer(text, i):
            depth += 1 if m.group() == "/*" else -1
            if not depth:
                return m.end()
        return None

    def regex_end(i):
        """The end of a regular expression at a /, or of the / alone. Comments before it are already dropped."""
        before = ""
        for piece in reversed(out):
            before = (piece if before else piece.rstrip())[-12:] + before
            if len(before) >= 12:
                break
        closes_tag = before.endswith("<") and JSX_CLOSE.match(text, i)
        m = not closes_tag and BEFORE_JS_REGEX.search(before) and JS_REGEX.match(text, i)
        return m.end() if m else i + 1

    def string(i, closer, multiline, escapes, interpolation):
        """Copy the rest of a string and return its end. A one-line string also ends at a line break."""
        stops = [re.escape(interpolation)] * bool(interpolation) + [r"\\."] * escapes + [re.escape(closer)] + ["\n"] * (not multiline)
        stop = re.compile("|".join(stops), re.S)
        while m := stop.search(text, i):
            out.append(text[i:m.end()])
            i = m.end()
            if m.group() in (closer, "\n"):
                return i
            if interpolation and m.group() == interpolation:
                i = code(i, interpolation[-1])
        out.append(text[i:])
        return len(text)

    def code(i, opener=""):
        """Copy code without comments, up to the end or to the bracket that closes an interpolation."""
        closer, depth = {"{": "}", "(": ")"}.get(opener), 1
        while m := token.search(text, i):
            out.append(text[i:m.start()])
            found, kind, i = m.group(), m.lastgroup or "", m.end()
            if kind == "line":
                continue
            if kind == "block" and block_end(i):
                out.append(" ")
                i = block_end(i)
                continue
            if kind == "slash":
                i = regex_end(m.start())
            out.append(text[m.start():i])
            if kind.startswith("s") and kind[1:].isdigit():
                # r##" closes with "##.
                i = string(i, found.lstrip("bcr")[::-1], *forms[int(kind[1:])][1:])
            elif closer and found in (opener, closer):
                depth += 1 if found == opener else -1
                if not depth:
                    return i
        out.append(text[i:])
        return len(text)

    code(0)
    return "".join(out)


def blasto_code(text):
    """Drop comments and top-level test(...) assertions, which also name routes that must not exist."""
    text = re.sub(STRING + r"|//[^\n]*|/\*.*?\*/", lambda m: "" if m.group(0).startswith("/") else m.group(0), text, flags=re.S)
    return re.sub(r"^test\((?:" + STRING + r"|[^\"'\x60;])*;", "", text, flags=re.M)


def blasto_routes(text):
    """Return the (method, path) of every route in a .blasto source.

    A path that ends with * is a prefix. A path without a leading slash belongs to a route
    table that is mounted elsewhere, such as "GET approvals" under /api/admin/trust/.
    """
    return [(method, p) for method, p, _, _ in blasto_spans(blasto_code(text))]


def blasto_spans(code):
    """Return (method, path, start, end) for every route in code from blasto_code()."""
    found = []
    path = r"(/[^\"'\x60\s]*)"
    name = r"(?:\w+\.)*(?:pathname|path)\b"

    # Prefix guards are not routes themselves. Blank them before reading whole literals, keeping positions.
    def prefix(m):
        method, p = m.group(1) or "", m.group(2)
        if (method or p.startswith("/")) and p != "/":
            found.append((method, p + "*", m.start(), m.end()))
        return "(".ljust(len(m.group(0)))

    code = re.sub(r"\b(?:startsWith|stripPrefix)\(\s*" + QUOTE + "(?:(" + METHODS + r") )?([^\"'\x60\s]+)" + QUOTE, prefix, code)
    for m in re.finditer(QUOTE + "(" + METHODS + r") (/?[^\"'\x60\s]+|/)" + QUOTE, code):
        found.append((m.group(1), m.group(2), m.start(), m.end()))
    for m in re.finditer(r"@(" + METHODS + r")\(\s*" + QUOTE + path + QUOTE, code, re.I):
        found.append((m.group(1).upper(), m.group(2), m.start(), m.end()))
    # An API path counts wherever it appears, so a new way to compare or match paths is not skipped.
    for m in re.finditer(QUOTE + r"(/(?:api|v1)/[^\"'\x60\s]*)" + QUOTE, code):
        found.append(("", m.group(1), m.start(), m.end()))
    # Other paths need a path comparison or a match arm. A lone "/" there checks for an empty path.
    for pattern in [name + r"\s*===?\s*" + QUOTE + path + QUOTE, QUOTE + path + QUOTE + r"\s*===?\s*" + name,
                    QUOTE + path + QUOTE + r"(?=\s*(?:\|[^=;{}]*)?=>)"]:
        found += [("", m.group(1), m.start(), m.end()) for m in re.finditer(pattern, code) if m.group(1) != "/"]
    # rest is what remains of a path after its prefix. record(rest, groups, actions) splits group/id/action.
    for m in re.finditer(r"\brest\s*===?\s*" + QUOTE + r"([a-z][\w:/{}.-]*)" + QUOTE, code):
        found.append(("", m.group(1), m.start(1) - 1, m.end()))
    for m in re.finditer(r"\brecord\([^,;]*,\s*\"([a-z -]+)\"\s*,\s*\"([a-z -]+)\"\s*\)", code):
        names = m.group(1).split() + ["{}/" + action for action in m.group(2).split() if action != "none"]
        found += [("", p, m.start(), m.end()) for p in names]
    return found


class BlastoFile:
    """A .blasto source with the structure needed to tie each relative route to its mounts.

    A mount is an absolute prefix without a method that ends with a slash, such as path.startsWith("/api/a/").
    """

    def __init__(self, rel, text):
        self.rel = rel
        self.code = code = blasto_code(text)
        self.spans = blasto_spans(code)
        # The same text without string contents, so that brackets and names in strings do not count.
        self.bare = bare = re.sub(STRING, lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', code)
        self.closer, self.opener, stack = {}, {}, []
        for i, c in enumerate(bare):
            if c in "([{":
                stack.append(i)
            elif c in ")]}" and stack:
                self.opener[i] = stack.pop()
                self.closer[self.opener[i]] = i
        self.functions = []
        for m in re.finditer(r"\bfunction\s+(\w+)\s*\(", bare):
            body = bare.find("{", self.closer.get(m.end() - 1, len(bare)))
            if body >= 0:
                self.functions.append((body, self.closer.get(body, len(bare)), m.group(1)))
        self.imports = {}  # (file, exported name) -> local name
        for m in re.finditer(r"\bimport\s*\{([^}]*)\}\s*from\s*[\"']([^\"']+)[\"']", code):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), m.group(2)))
            for item in re.finditer(r"(\w+)(?:\s+as\s+(\w+))?", m.group(1)):
                self.imports[target, item.group(1)] = item.group(2) or item.group(1)
        # (mount, position, start and end of the code it guards)
        self.mounts = [(norm_route(p)[:-1], start, *self.scope(start)) for method, p, start, _ in self.spans
                       if p.startswith("/") and p.endswith("/*") and not method]

    def around(self, pos):
        """The innermost bracket that is open at a position, or -1."""
        return max((o for o, c in self.closer.items() if o < pos <= c), default=-1)

    def block(self, pos):
        """The innermost { that is open at a position, or -1."""
        pos = self.around(pos)
        while pos >= 0 and self.bare[pos] != "{":
            pos = self.around(pos)
        return pos

    def scan(self, pos, stops):
        """The next stop character at this bracket level, or the end of the level."""
        while pos < len(self.bare) and self.bare[pos] not in stops + ")]}":
            pos = self.closer.get(pos, pos) + 1
        return pos

    def scope(self, pos):
        """The range of code that a prefix check or strip applies to."""
        bare, block = self.bare, self.block(pos)
        end = self.closer.get(block, len(bare))
        at = pos
        while True:
            # In "check ? a : b" only a is under the prefix.
            mark = self.scan(at, ";,:?")
            while bare[mark:mark + 2] in ("??", "?."):
                mark = self.scan(mark + 2, ";,:?")
            if bare[mark:mark + 1] == "?":
                depth, i = 1, mark
                while depth and bare[i:i + 1] in ("?", ":"):
                    i = self.scan(i + (2 if bare[i:i + 2] in ("??", "?.") else 1), ";,:?")
                    if bare[i:i + 1] == ":":
                        depth -= 1
                    elif bare[i:i + 1] == "?" and bare[i:i + 2] not in ("??", "?."):
                        depth += 1
                return pos, i
            outer = self.around(at)
            if outer <= block:
                break
            if re.search(r"\bif\s*$", bare[max(0, outer - 20):outer]):
                body = self.closer[outer] + 1
                body += len(bare[body:]) - len(bare[body:].lstrip())
                after = self.closer.get(body, len(bare)) if bare[body:body + 1] == "{" else self.scan(body, ";")
                # if (!path.startsWith(...)) return; puts the rest of the block under the prefix.
                if re.search(r"!\s*[\w.]*$", bare[outer:pos]):
                    return after, end
                return outer, after
            at = outer
        return self.statement(pos), end

    def statement(self, pos):
        """The start of the statement that holds a position."""
        block = self.block(pos)
        pos -= 1
        while pos > block and self.bare[pos] not in ";}":
            pos = self.opener.get(pos, pos) - 1
        return pos + 1

    def within(self, start, end):
        return {mount for mount, pos, _, _ in self.mounts if start <= pos < end}

    def names(self, start, end):
        return set(re.findall(r"(?<![\w.])[A-Za-z_]\w*", self.bare[start:end]))

    def declared(self, names, pos, seen=frozenset()):
        """Mounts stripped from the variables with these names, following the variables they came from."""
        found = set()
        for name in names - seen:
            for m in reversed(list(re.finditer(r"\b(?:const|let)\s+" + name + r"\b", self.bare[:pos]))):
                block = self.block(m.start())
                if block < pos <= self.closer.get(block, len(self.bare)):
                    end = self.scan(m.end(), ";")
                    found |= self.within(m.start(), end) or self.declared(self.names(m.end(), end), m.start(), seen | {name})
                    break
        return found

    def compared(self, start, end):
        """The names that a route literal is compared with."""
        before = re.search(r"([\w.]+)\s*===?\s*$", self.bare[max(0, start - 200):start])
        after = re.match(r"\s*===?\s*([\w.]+)", self.bare[end:end + 200])
        arm = re.search(r"\bmatch\s*\(([^()]*)\)\s*$", self.bare[:max(self.block(start), 0)])
        text = " ".join(m.group(1) for m in (before, after) if m) or (arm.group(1) if arm else "")
        return set(re.findall(r"(?<![\w.])[A-Za-z_]\w*", text))

    def local(self, pos, names):
        """Mounts that the code around a position establishes."""
        found = self.declared(names, pos)
        if found:
            return found
        holding = [m for m in self.mounts if m[2] <= pos < m[3]]
        if not holding:
            return set()
        inner = min(holding, key=lambda m: m[3] - m[2])
        holding = [m for m in holding if m[3] == inner[3]]
        # A check for /api/ followed by one for /api/a/ leaves only /api/a/.
        return {m[0] for m in holding if not any(o[2] != m[2] and o[0] != m[0] and o[0].startswith(m[0]) for o in holding)}


def called_mounts(files, file, pos, names, seen=frozenset()):
    """Mounts of a position from its own code, or else from the calls to its function."""
    found = file.local(pos, names)
    function = max((f for f in file.functions if f[0] < pos <= f[1]), default=None)
    if found or not function or (file.rel, function[2]) in seen:
        return found
    seen = seen | {(file.rel, function[2])}
    for other in files:
        name = function[2] if other is file else other.imports.get((file.rel, function[2]))
        for m in re.finditer(r"(?<![\w.])(?<!function )" + name + r"\s*\(", other.bare) if name else []:
            end = other.closer.get(m.end() - 1, len(other.bare))
            found |= other.within(m.start(), end) or called_mounts(files, other, m.start(), other.names(m.end(), end), seen)
    return found


def route_mounts(files, file, route):
    """The mounts of a relative route.

    When neither the surrounding code nor a call settles it, use the file's own mounts, then those that name the
    file, as in routed("trust") for trust.blasto. Otherwise every mount in the repository applies, so that a spec
    for one table cannot hide a gap in another.
    """
    _, _, start, end = route
    if file.bare[start] == '"':
        names = file.compared(start, end)
    else:  # A call such as record(rest, ...) or action.stripPrefix(...)
        names = file.names(re.search(r"[\w.]*$", file.bare[:start]).start(), end)
    found = file.within(start, end) or called_mounts(files, file, start, names) or {m[0] for m in file.mounts}
    if found:
        return found
    word = re.compile(r"(?<![\w-])" + re.escape(Path(file.rel).stem) + r"(?![\w-])")
    mounts = [(m, other) for other in files for m in other.mounts]
    return {m[0] for m, other in mounts if word.search(m[0].rstrip("/").rpartition("/")[2]) or word.search(other.code[m[2]:m[3]])} \
        or {m[0] for m, _ in mounts}


def listed(route, entries, mounts):
    """Whether the spec covers a route, a prefix that ends with *, or a relative route under all of its mounts.

    A route with a method needs an entry with the same method. A path guard without one accepts any entry.
    """
    method, _, p = route.rpartition(" ")
    if method and not p.startswith("/"):
        return bool(mounts) and all(listed(f"{method} {mount}{p}", entries, mounts) for mount in mounts)
    paths = {q for m, q in entries if not method or m == method}
    if p.startswith("/"):
        return any(q.startswith(p[:-1]) for q in paths) if p.endswith("*") else p in paths
    # A path without a method can follow another part of the path, as in rest.stripPrefix("billing/").
    return all(any(q.startswith(mount) and q[len(mount) - 1:].endswith("/" + p) for q in paths) for mount in mounts or {"/"})


def relative_routes(root):
    """Map each (route, mount) of the .blasto route tables to a file. The mount is empty when there is none."""
    routes = {}
    files = [BlastoFile(f.relative_to(root).as_posix(), read(f) or "") for f in walk(root) if f.suffix == ".blasto"]
    for file in files:
        for span in file.spans:
            method, p = span[:2]
            if not p.startswith("/"):
                for mount in sorted(route_mounts(files, file, span)) or [""]:
                    routes.setdefault(((method + " " if method else "") + norm_route(p), mount), file.rel)
    return routes


def code_routes(root):
    """Map each absolute route to a file."""
    routes = {}
    for file in walk(root):
        text = read(file) or ""
        rel = str(file.relative_to(root))
        dart = file.suffix == ".dart"
        if file.suffix == ".blasto":
            for method, p in blasto_routes(text):
                if p.startswith("/"):
                    routes.setdefault((method + " " if method else "") + norm_route(p), rel)
            continue
        text = strip_comments(text, file.suffix)

        def add(method, p):
            full = p
            if dart and not re.match(r"^/(api|v1)/", full):
                full = "/api" + full
            if not re.match(r"^/(api|v1)/", full):
                return
            key = (method + " " if method else "") + norm(full)
            routes.setdefault(key, rel)

        for m in re.finditer(QUOTE + "(" + METHODS + r") (/(?:api|v1)/[^\"'\x60\s]*)", text):
            add(m.group(1), m.group(2))
        for m in re.finditer(r"(?:pathname|path|url\.pathname)\s*===?\s*[\"'](/(?:api|v1)/[^\"']*)[\"']", text):
            add("", m.group(1))
        if dart:
            # The method can follow an argument that has its own parentheses, as in data: body(), method: 'PUT'.
            nested = r"((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)"
            pattern = r"(?:request|_call|_list)\(\s*(['\"])(/[A-Za-z](?:[^'\"$]|" + INTERP + r")*)\1" + nested
            for m in re.finditer(pattern, text):
                explicit = re.search(r"method:\s*['\"]([A-Z]+)['\"]", m.group(3))
                add(explicit.group(1) if explicit else ("POST" if re.search(r"\bdata:", m.group(3)) else "GET"), m.group(2))
    return routes


def cli_commands(root):
    """Commands that a help line in a string names. A line in a comment can document a command that is gone."""
    commands = set()
    for file in walk(root):
        if file.suffix not in {".rs", ".blasto"}:
            continue
        text = read(file) or ""
        text = blasto_code(text) if file.suffix == ".blasto" else strip_comments(text, file.suffix)
        for m in re.finditer(r"^ {2}blasto ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", text, re.M):
            if all(len(w) >= 2 for w in m.group(1).split(" ")):
                commands.add("blasto " + m.group(1))
    return commands


def named_commands(commands, text):
    """Return the commands that a spec names in full.

    "blasto extras" does not name "blasto extra". Neither does "blasto extra run" when that is a command too.
    """
    if not commands:
        return set()
    text = re.sub(r"\\.", " ", text.lower())  # An escaped newline must not join the word after it.
    longest_first = "|".join(re.escape(c) for c in sorted(commands, key=len, reverse=True))
    return set(re.findall(r"(?<![\w-])(?:" + longest_first + r")(?![\w-])", text))


def screens(root):
    found = {}
    lib = root / "lib"
    if lib.is_dir():
        for f in sorted(lib.iterdir()):
            if re.search(r"(screen|page|view)s?\.dart$", f.name):
                found["lib/" + f.name] = f.stem.replace("_", " ")
    for pub in ["public", "website/public", "web"]:
        base = root / pub
        if base.is_dir():
            for f in sorted(base.rglob("*.html")):
                found[str(f.relative_to(root))] = f.name
    return found


def names_page(text, file, files):
    """Whether a spec names an HTML screen by its path, or by an ending of the path that no other screen has."""
    text = re.sub(r"\\.", " ", text)  # An escaped newline must not join the word after it.
    parts = file.split("/")
    for i in range(len(parts)):
        name = "/".join(parts[i:])
        if i and sum(("/" + f).lower().endswith("/" + name.lower()) for f in files) > 1:
            return False
        # home/index.html does not name admin/index.html, and old-index.html does not name index.html.
        if re.search(r"(?<![\w./-])(?:\.?/)?" + re.escape(name) + r"(?![\w/-]|\.\w)", text, re.I):
            return True
    return False


def consumed(files):
    out = []
    for f in files:
        try:
            data = json.loads(read(f) or "")
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        for c in data.get("consumes") or []:
            if not isinstance(c, dict):
                continue
            for e in (c.get("required_endpoints") or []) + (c.get("optional_endpoints") or []):
                if isinstance(e, dict) and e.get("path"):
                    out.append((c.get("service"), e.get("method", ""), e["path"]))
    return out


def find_repo(repos_dir, name):
    if not repos_dir or not name:
        return None
    for candidate in [name, "blasto-" + name, re.sub(r"^blasto-", "", name)]:
        d = Path(repos_dir) / candidate
        if (d / "spec").is_dir():
            return d
    return None


def run(root, repos_dir):
    level, problems = settings(root)
    findings = {k: [] for k in CHECKS}
    specs = spec_files(root)
    texts = [read(f) or "" for f in specs]
    text = "\n".join(map(provided, texts))

    if level["require_spec"] != "off":
        if not specs:
            findings["require_spec"].append("No BlastoSpec file found under spec/ (.blastospec or .json).")
        for doc in ["CLAUDE.md", "AGENTS.md"]:
            doc_text = read(root / doc)
            if doc_text is None:
                findings["require_spec"].append(f"{doc} is missing.")
                continue
            pointed = False
            for ref, pattern in spec_references(doc_text):
                files = matches(root, pattern)
                pointed = pointed or not files.isdisjoint(specs)
                if not files and ref.startswith("spec/"):
                    findings["require_spec"].append(f"{doc} points at {ref}, which does not exist.")
            if not pointed:
                findings["require_spec"].append(f"{doc} does not point at the repo's BlastoSpec.")

    # Without specs every route, command and screen is a gap. require_spec does not turn this check off.
    if level["coverage_check"] != "off" or level["scheduled_review"] != "off":
        gaps = []
        entries = spec_entries(texts)
        for route, file in code_routes(root).items():
            if not listed(route, entries, set()):
                gaps.append(f"{route} ({file}) is not listed in the BlastoSpec.")
        for (route, mount), file in relative_routes(root).items():
            if not listed(route, entries, {mount} - {""}):
                gaps.append(f"{route}{' under ' + mount if mount else ''} ({file}) is not listed in the BlastoSpec.")
        lower = text.lower()
        commands = cli_commands(root)
        for cmd in sorted(commands - named_commands(commands, text)):
            gaps.append(f"CLI command '{cmd}' is not listed in the BlastoSpec.")
        found = screens(root)
        for file, label in found.items():
            if file.endswith(".html"):
                covered = names_page(text, file, found)
            else:
                covered = Path(file).name in text or label.lower() in lower
            if not covered:
                gaps.append(f"Screen {file} is not listed in the BlastoSpec.")
        if level["coverage_check"] != "off":
            findings["coverage_check"] += gaps
        if level["scheduled_review"] != "off":
            findings["scheduled_review"] += ["Drift: " + g for g in gaps]

    if level["cross_repo"] != "off":
        calls = consumed(specs)
        if calls and not repos_dir:
            findings["cross_repo"].append(f"{len(calls)} consumed endpoint(s) were not checked. Pass --repos DIR (or BLASTOSPEC_REPOS_DIR) with sibling checkouts.")
        elif calls:
            missing, listings = set(), {}
            for service, method, p in calls:
                other = find_repo(repos_dir, service)
                if not other:
                    missing.add(str(service))
                    continue
                if other not in listings:
                    listings[other] = spec_entries(read(f) or "" for f in spec_files(other))
                route = f"{str(method).upper()} {norm(p)}".strip()
                if not listed(route, listings[other], set()):
                    findings["cross_repo"].append(f"{route} is called from this repo but {other.name} does not list it.")
            for service in sorted(missing):
                findings["cross_repo"].append(f"No checkout with a spec directory was found for service {service}.")

    if level["pr_reminder"] != "off":
        templates = [".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md", "docs/pull_request_template.md", "pull_request_template.md"]
        hit = next((t for t in (read(root / t) for t in templates) if t is not None), None)
        if hit is None:
            findings["pr_reminder"].append("No pull request template asks whether the BlastoSpec was updated.")
        elif not re.search("blastospec", hit, re.I):
            findings["pr_reminder"].append("The pull request template does not ask whether the BlastoSpec was updated.")
    return level, findings, problems


def main():
    root = Path(arg("--root", ".")).resolve()
    repos_dir = arg("--repos", os.environ.get("BLASTOSPEC_REPOS_DIR", ""))
    level, findings, problems = run(root, repos_dir)
    lines, fail = [f"error: {p}" for p in problems], False
    for key in CHECKS:
        items, lvl = findings[key], level[key]
        if lvl == "off":
            lines.append(f"{key}: off")
        elif not items:
            lines.append(f"{key}: ok ({lvl})")
        else:
            fail = fail or lvl == "required"
            lines.append(f"{key}: {len(items)} {'failure(s)' if lvl == 'required' else 'warning(s)'}")
            lines += [f"  {'error' if lvl == 'required' else 'warning'}: {i}" for i in items]
    output = "\n".join(lines)
    as_json = "--json" in sys.argv
    print(json.dumps({"level": level, "findings": findings, "problems": problems, "fail": fail or bool(problems)}, indent=2) if as_json else output)
    report = arg("--report")
    if report:
        Path(report).write_text("# BlastoSpec drift report\n\n\x60\x60\x60\n" + output + "\n\x60\x60\x60\n", encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS"):
        # With --json, stdout must stay one JSON document.
        stream = sys.stderr if as_json else sys.stdout
        for problem in problems:
            print(f"::error title=BlastoSpec settings::{problem}", file=stream)
        for key in CHECKS:
            for item in findings[key]:
                print(f"::{'error' if level[key] == 'required' else 'warning'} title=BlastoSpec {key}::{item}", file=stream)
    return 2 if problems else 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
