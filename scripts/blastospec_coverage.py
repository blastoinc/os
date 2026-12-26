#!/usr/bin/env python3
"""BlastoSpec coverage check. Reads .blastospec files by default and still reads .json specs.

Usage: python3 scripts/blastospec_coverage.py [--root DIR] [--repos DIR] [--report FILE] [--json]
Each check is off, warn or required. Defaults are warn.
Exit status: 0 when no required check failed, 1 when one did, 2 when the enforcement settings are invalid.
"""
import json
import os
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
INTERP = r"\$(?:\w+|\{(?:[^{}]|\{[^}]*\})*\})"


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


def norm(p):
    p = p.split("?")[0]
    p = re.sub(r"\$\{(?:[^{}]|\{[^}]*\})*\}|\$[A-Za-z_][\w.]*|:[A-Za-z_]\w*|\{[^}]*\}|<[^>]*>", "{}", p)
    return p.rstrip("/") or "/"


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


def blasto_code(text):
    """Drop comments and top-level test(...) assertions, which also name routes that must not exist."""
    string = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\x60(?:\\.|[^\x60\\])*\x60'
    text = re.sub(string + r"|//[^\n]*|/\*.*?\*/", lambda m: "" if m.group(0).startswith("/") else m.group(0), text, flags=re.S)
    return re.sub(r"^test\((?:" + string + r"|[^\"'\x60;])*;", "", text, flags=re.M)


def blasto_routes(text):
    """Yield (method, path) for every route in a .blasto source.

    A path that ends with * is a prefix. A path without a leading slash belongs to a route
    table that is mounted elsewhere, such as "GET approvals" under /api/admin/trust/.
    """
    code = blasto_code(text)
    found = []
    path = r"(/[^\"'\x60\s]*)"
    name = r"(?:\w+\.)*(?:pathname|path)\b"

    # Prefix guards are not routes themselves. Take them out before reading whole literals.
    def prefix(m):
        method, p = m.group(1) or "", m.group(2)
        if (method or p.startswith("/")) and p != "/":
            found.append((method, p + "*"))
        return "("

    code = re.sub(r"\b(?:startsWith|stripPrefix)\(\s*" + QUOTE + "(?:(" + METHODS + r") )?([^\"'\x60\s]+)" + QUOTE, prefix, code)
    for m in re.finditer(QUOTE + "(" + METHODS + r") (/?[^\"'\x60\s]+|/)" + QUOTE, code):
        found.append((m.group(1), m.group(2)))
    for m in re.finditer(r"@(" + METHODS + r")\(\s*" + QUOTE + path + QUOTE, code, re.I):
        found.append((m.group(1).upper(), m.group(2)))
    # An API path counts wherever it appears, so a new way to compare or match paths is not skipped.
    for m in re.finditer(QUOTE + r"(/(?:api|v1)/[^\"'\x60\s]*)" + QUOTE, code):
        found.append(("", m.group(1)))
    # Other paths need a path comparison or a match arm. A lone "/" there checks for an empty path.
    for pattern in [name + r"\s*===?\s*" + QUOTE + path + QUOTE, QUOTE + path + QUOTE + r"\s*===?\s*" + name,
                    QUOTE + path + QUOTE + r"(?=\s*(?:\|[^=;{}]*)?=>)"]:
        found += [("", m.group(1)) for m in re.finditer(pattern, code) if m.group(1) != "/"]
    # rest is what remains of a path after its prefix. record(rest, groups, actions) splits group/id/action.
    for m in re.finditer(r"\brest\s*===?\s*" + QUOTE + r"([a-z][\w:/{}.-]*)" + QUOTE, code):
        found.append(("", m.group(1)))
    for m in re.finditer(r"\brecord\([^,;]*,\s*\"([a-z -]+)\"\s*,\s*\"([a-z -]+)\"\s*\)", code):
        found += [("", group) for group in m.group(1).split()]
        found += [("", "{}/" + action) for action in m.group(2).split() if action != "none"]
    return found


def listed(route, entries, mounts):
    """Whether the spec covers a route, a prefix that ends with *, or a route relative to its mount.

    A route with a method needs an entry with the same method. A path guard without one accepts any entry.
    """
    method, _, p = route.rpartition(" ")
    if method and not p.startswith("/"):
        return any(listed(f"{method} {mount}{p}", entries, mounts) for mount in mounts)
    paths = {q for m, q in entries if not method or m == method}
    if p.startswith("/"):
        return any(q.startswith(p[:-1]) for q in paths) if p.endswith("*") else p in paths
    return any(q.endswith("/" + p) for q in paths)


def code_routes(root):
    routes = {}
    for file in walk(root):
        text = read(file) or ""
        rel = str(file.relative_to(root))
        dart = file.suffix == ".dart"
        if file.suffix == ".blasto":
            for method, p in blasto_routes(text):
                full = p if p.endswith("*") else norm(p)
                routes.setdefault((method + " " if method else "") + full, rel)
            continue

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
    commands = set()
    for file in walk(root):
        if file.suffix not in {".rs", ".blasto"}:
            continue
        for m in re.finditer(r"^ {2}blasto ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", read(file) or "", re.M):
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

    if (level["coverage_check"] != "off" or level["scheduled_review"] != "off") and specs:
        gaps = []
        entries = spec_entries(texts)
        routes = code_routes(root)
        mounts = {r[:-1] for r in routes if r.startswith("/") and r.endswith("/*")}
        for route, file in routes.items():
            if not listed(route, entries, mounts):
                gaps.append(f"{route} ({file}) is not listed in the BlastoSpec.")
        lower = text.lower()
        commands = cli_commands(root)
        for cmd in sorted(commands - named_commands(commands, text)):
            gaps.append(f"CLI command '{cmd}' is not listed in the BlastoSpec.")
        for file, label in screens(root).items():
            if Path(file).name not in text and label.lower() not in lower:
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
    print(json.dumps({"level": level, "findings": findings, "problems": problems, "fail": fail or bool(problems)}, indent=2) if "--json" in sys.argv else output)
    report = arg("--report")
    if report:
        Path(report).write_text("# BlastoSpec drift report\n\n\x60\x60\x60\n" + output + "\n\x60\x60\x60\n", encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS"):
        for problem in problems:
            print(f"::error title=BlastoSpec settings::{problem}")
        for key in CHECKS:
            for item in findings[key]:
                print(f"::{'error' if level[key] == 'required' else 'warning'} title=BlastoSpec {key}::{item}")
    return 2 if problems else 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
