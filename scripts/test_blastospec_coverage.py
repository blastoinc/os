"""Tests for blastospec_coverage.py. Run: python3 scripts/test_blastospec_coverage.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
import blastospec_coverage as coverage

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "blastospec_coverage.py"


def found(source):
    return {(method + " " + path).strip() for method, path in coverage.blasto_routes(source)}


class BlastoRoutes(unittest.TestCase):
    def test_absolute_routes(self):
        cases = {
            '@GET("/reports")': "GET /reports",
            '@post("/api/reports")': "POST /api/reports",
            'if (action === "PUT /api/reports") {}': "PUT /api/reports",
            'if (action === "GET /device") {}': "GET /device",
            'if (path == "/api/reports") {}': "/api/reports",
            'if (path === "/reports") {}': "/reports",
            'if (url.pathname === "/reports") {}': "/reports",
            'return `/icons/${name}.svg` === path;': "/icons/${name}.svg",
            'const paths = ["/api/reports"];': "/api/reports",
        }
        for source, route in cases.items():
            with self.subTest(source):
                self.assertIn(route, found(source))

    def test_match_arms(self):
        source = 'match (path) { "/api/a" => one(), "/b" | "/c" => two(), _ => none() }'
        self.assertEqual(found(source), {"/api/a", "/b", "/c"})

    def test_prefixes(self):
        source = '''
            if (path.startsWith("/api/v1/files/")) {}
            if (action.startsWith("POST /api/totp/")) {}
            const file = action.stripPrefix("GET packages/");
            if (value.startsWith("https://") || value.startsWith("bearer ")) {}
        '''
        self.assertEqual(found(source), {"/api/v1/files/*", "POST /api/totp/*", "GET packages/*"})

    def test_relative_tables(self):
        self.assertEqual(found('if (key === "POST audit/:id/undo") {}'), {"POST audit/:id/undo"})
        self.assertEqual(found('if (rest === "invites/redeem" || rest === "") {}'), {"invites/redeem"})
        self.assertEqual(found('const row = record(rest.stripPrefix("billing/"), "products deals", "none");'), {"products", "deals"})
        self.assertEqual(found('const part = record(rest, "tenants", "extend status");'), {"tenants", "{}/extend", "{}/status"})

    def test_comments_and_assertions_are_not_routes(self):
        source = '''
            /// Answers "GET /api/comment".
            /* path === "/api/block" */
            const link = "https://example.test"; if (path === "/api/real") {}
test(command("route.resolve", ["GET", "/api/absent; still a string"]) ===
    "missing /api/absent");
test(route("GET /api/absent") === "missing");
if (path === "/api/after") {}
        '''
        self.assertEqual(found(source), {"/api/real", "/api/after"})

    def test_code_routes_skips_comments_in_blasto_files(self):
        source = '''
// path === "/api/retired"
// if (action === "GET /api/retired/line") {}
/* if (url.pathname === "/api/retired/block") {}
   "POST /api/retired/multiline" */
if (path === "/api/live") {} // path === "/api/retired/trailing"
'''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "routes.blasto").write_text(source, encoding="utf-8")
            self.assertEqual(coverage.code_routes(root), {"/api/live": "routes.blasto"})

    def test_prefix_parameters_are_normalized(self):
        cases = {
            'path.startsWith(`/api/users/${id}/`)': "/api/users/{}/*",
            'path.startsWith(`/api/users/${user?.id}/`)': "/api/users/{}/*",
            'path.startsWith("/api/files/:id/")': "/api/files/{}/*",
            'action.startsWith(`GET /api/files/${id}/part-`)': "GET /api/files/{}/part-*",
            'path.startsWith("//")': "//*",
        }
        with tempfile.TemporaryDirectory() as directory:
            for source, route in cases.items():
                with self.subTest(source):
                    (Path(directory) / "routes.blasto").write_text(f"if ({source}) {{}}", encoding="utf-8")
                    self.assertEqual(set(coverage.code_routes(Path(directory))), {route})

    def test_repository_programs_are_scanned(self):
        # Blasto OS has native programs and no HTTP routes. Check that its sources reach the scanner.
        programs = set((REPO / "src").glob("*.blasto"))
        self.assertTrue(programs)
        self.assertLessEqual(programs, set(coverage.walk(REPO)))


class Comments(unittest.TestCase):
    """Comments in sources other than Blasto. Every case names /api/live in code and /api/retired in a comment."""

    def routes(self, name, source):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / name).write_text(source, encoding="utf-8")
            return set(coverage.code_routes(Path(directory)))

    def test_every_language_has_string_forms(self):
        self.assertEqual(set(coverage.STRING_FORMS), coverage.SOURCE_EXT - {".blasto"})

    def test_comments_are_not_routes(self):
        slashes = 'if (path === "/api/live") {} // path === "/api/retired"\n/* path === "/api/retired"\n"GET /api/retired" */'
        nested = '/* a /* b */ path == "/api/retired" */ if (path == "/api/live") {} // "GET /api/retired"'
        cases = [(name, slashes) for name in ["a.js", "a.mjs", "a.cjs", "a.ts", "a.tsx", "a.jsx", "a.dart", "a.rs", "a.swift", "a.kt"]]
        cases += [(name, nested) for name in ["a.dart", "a.rs", "a.swift", "a.kt"]]
        cases += [
            ("a.py", '# path == "/api/retired"\nif path == "/api/live":  # "GET /api/retired"\n    pass'),
            ("a.ts", '/* a /* b */ if (path === "/api/live") {}'),  # These comments do not nest.
            ("a.ts", 'if (path === /* was "/api/retired" */ "/api/live") {}'),
            ("a.tsx", '<A b={c} /> {/* path === "/api/retired" */} {path === "/api/live"}'),
            ("a.ts", 'const a = `${b /* "GET /api/retired" */}`; if (path === "/api/live") {}'),
        ]
        for name, source in cases:
            with self.subTest(name=name, source=source):
                self.assertEqual(self.routes(name, source), {"/api/live"})

    def test_dart_calls_in_comments_are_not_routes(self):
        self.assertEqual(self.routes("a.dart", "// request('/retired');\nrequest('/live'); /* _call('/retired') */"), {"GET /api/live"})

    def test_comment_marks_in_literals_keep_the_code_after_them(self):
        live = ' if (path == "/api/live") {} '
        cases = {
            "a.ts": ['const a = "https://x/*";', "const a = 'it\\'s //';", "const a = `//\n/*`;", "const a = `${b ? `//${c}` : '/*'}`;",
                     r"a.replace(/\/*$/, '');", "a = [ // b\n  /* c */ /^\\//];", r"a.replace(/[/*'\"]/g, b);", "return /['\"`]\\/*/.test(a);", "const a = b / c;", "const a = 0 < /['/]\\/\\//.exec(b).length;",
                     "const a = <p>Don't</p>;\n", "const a = <b>x</b>;", "const a = <><b.c>x</b.c></>;"],
            "a.py": ['a = "#"\n', "a = \'\'\'\n# ' \"\n\'\'\'\n", 'a = "//" ; b = c // d ;', 'a = r"\\"#" ;'],
            "a.dart": ["var a = r'\\'; var b = '//';", "var a = '${b['//']}/*';", "var a = \'\'\'\n' // /*\'\'\';", 'var a = r"""\\""";'],
            "a.rs": ['let a = r#"" // /*"#;', "let a = '\"';", "let a = '\\'';", "fn a<'a>(b: &'a str) {}", 'let a = "\n//";', "let a = '\\u{22}';"],
            "a.swift": ['let a = #"" // /*"#', 'let a = "\\(b["//"])/*"', 'let a = """\n" // /*\n"""'],
            "a.kt": ['val a = """\\""" ', "val a = '\"'", 'val a = "${b["//"]}/*"', 'val a = """\n" // /*\n"""'],
        }
        for name, sources in cases.items():
            for source in sources:
                with self.subTest(name=name, source=source):
                    self.assertEqual(self.routes(name, source + live), {"/api/live"})
                    # The scanner is back in code, so it still finds comments.
                    mark = "#" if name == "a.py" else "//"
                    self.assertEqual(self.routes(name, source + live + "\n" + mark + ' path == "/api/retired"'), {"/api/live"})

    def test_unclosed_text_is_kept(self):
        for source in ['a /* path === "/api/live"', 'a `${ path === "/api/live"', 'a ` path === "/api/live"']:
            with self.subTest(source):
                self.assertEqual(self.routes("a.ts", source), {"/api/live"})


class RelativeRoutes(unittest.TestCase):
    TABLE = 'function table(key: string): string { return key === "GET usage" ? "usage" : ""; }'
    USAGE = 'if (key === "GET usage") {}'
    A, B = 'path.startsWith("/api/a/")', 'path.startsWith("/api/b/")'

    def mounts(self, **files):
        with tempfile.TemporaryDirectory() as directory:
            for name, text in files.items():
                (Path(directory) / (name + ".blasto")).write_text(text, encoding="utf-8")
            routes = coverage.relative_routes(Path(directory))
        self.assertEqual({route for route, _ in routes}, {"GET usage"})
        return "".join(sorted(mount.removeprefix("/api/").rstrip("/") for _, mount in routes))

    def test_surrounding_code_sets_the_mount(self):
        a, b, usage = self.A, self.B, self.USAGE
        strip_a, strip_b = 'path.stripPrefix("/api/a/")', 'path.stripPrefix("/api/b/")'
        cases = {
            f"if ({a}) {{ {usage} }} if ({b}) {{ {usage} }}": "ab",
            f"if ({a}) {{ {usage} }} if ({b}) {{}}": "a",
            f"if ({a}) {{}} else if ({b}) {{ {usage} }}": "b",
            f"if ({a} || {b}) {{ {usage} }}": "ab",
            f'if ({a}) return 1; if ({b} && key === "GET usage") return 2;': "b",
            f'return {a} ? one ?? two : {b} ? (key === "GET usage" ? 1 : 2) : 0;': "b",
            f'if (path.startsWith("/api/")) {{ if ({a}) {{ {usage} }} }}': "a",
            f"function one() {{ if (!{a}) return; {usage} }} function two() {{ if ({b}) {{}} }}": "a",
            f'const other = {strip_a}; const rest = {strip_b}; const key = method + " " + rest; {usage}': "b",
            f"const key = {a} ? {strip_a} : {strip_b}; {usage}": "ab",
            f'const other = {strip_a}; const key = {strip_b}; match (key) {{ "GET usage" => one() }}': "b",
        }
        for source, expected in cases.items():
            with self.subTest(source):
                self.assertEqual(self.mounts(routes=source), expected)

    def test_calls_set_the_mount(self):
        calls = f"function route(path: string) {{ if ({self.A}) return one(path); if ({self.B}) return two(path); }}"
        self.assertEqual(self.mounts(routes=calls.replace("two", "table") + self.TABLE), "b")
        imports = 'import { table as one } from "./x.blasto"; import { table as two } from "./y.blasto";'
        self.assertEqual(self.mounts(routes=imports + calls, x=self.TABLE), "a")
        self.assertEqual(self.mounts(routes=imports + calls, x=self.TABLE, y=self.TABLE), "ab")

    def test_file_sets_the_mount(self):
        guards = f"if ({self.A}) {{}} if ({self.B}) {{}}"
        self.assertEqual(self.mounts(routes=guards, b=self.USAGE), "b")
        self.assertEqual(self.mounts(routes=f'if ({self.A}) return routed("table"); if ({self.B}) return routed("x");', table=self.USAGE), "a")
        self.assertEqual(self.mounts(x=f"if ({self.A}) {{}} {self.USAGE}", y=f"if ({self.B}) {{}}"), "a")

    def test_unknown_mount_needs_every_mount(self):
        self.assertEqual(self.mounts(routes=f"if ({self.A}) {{}} if ({self.B}) {{}}", table=self.USAGE), "ab")
        self.assertEqual(self.mounts(table=self.USAGE), "")

    def test_listed_needs_an_entry_under_each_mount(self):
        entries = {("GET", "/api/a/usage"), ("GET", "/api/b/health"), ("GET", "/api/b/billing/deals")}
        for route in ["GET usage", "usage"]:
            for mounts, expected in [({"/api/a/"}, True), ({"/api/b/"}, False), ({"/api/a/", "/api/b/"}, False)]:
                with self.subTest(route=route, mounts=mounts):
                    self.assertEqual(coverage.listed(route, entries, mounts), expected)
        # rest.stripPrefix("billing/") can come between a mount and a path without a method.
        self.assertTrue(coverage.listed("deals", entries, {"/api/b/"}))


class SpecEntries(unittest.TestCase):
    def test_methods_stay_with_their_paths(self):
        entries = coverage.spec_entries([
            json.dumps({"routes": [{"method": "get", "path": "/reports/:id"}, {"path": "/open"}]}),
            json.dumps({"rule": "Send `POST /api/reports/${id}`, then (PUT /api/done)."}),
        ])
        self.assertEqual({e for e in entries if e[0]}, {("GET", "/reports/{}"), ("POST", "/api/reports/{}"), ("PUT", "/api/done")})
        self.assertLessEqual({("", "/open"), ("", "/api/done")}, entries)

    def test_consumed_endpoints_are_not_entries(self):
        consumes = [{"service": "billing", "required_endpoints": [{"method": "POST", "path": "/api/invoices"}],
                     "optional_endpoints": [{"path": "/v1/refunds"}], "notes": "Call GET /api/invoices/:id."}]
        provided = [{"method": "GET", "path": "/api/listed"}]
        expected = {("GET", "/api/listed"), ("", "/api/listed")}
        for spec in [{"endpoints": provided, "consumes": consumes}, {"service": {"consumes": consumes, "endpoints": provided}}]:
            for indent in [None, 2]:
                with self.subTest(spec=spec, indent=indent):
                    self.assertEqual(coverage.spec_entries([json.dumps(spec, indent=indent)]), expected)
        # A spec that provides the endpoint counts even when another part or file consumes it.
        entries = coverage.spec_entries([json.dumps({"consumes": consumes}), json.dumps({"rule": "Serve POST /api/invoices."})])
        self.assertIn(("POST", "/api/invoices"), entries)

    def test_unparsed_spec_with_consumed_endpoints_has_no_entries(self):
        self.assertEqual(coverage.spec_entries(['{"consumes": [{"required_endpoints": [{"method": "POST", "path": "/api/invoices"}]}],']), set())
        self.assertIn(("GET", "/api/listed"), coverage.spec_entries(["Serve GET /api/listed."]))

    def test_listed_compares_method_and_path(self):
        entries = {("GET", "/api/files/{}"), ("GET", "/api/admin/usage"), ("", "/api/open")}
        cases = {
            "GET /api/files/{}": True, "POST /api/files/{}": False, "/api/files/{}": True,
            "GET /api/files/*": True, "POST /api/files/*": False, "/api/files/*": True,
            "GET usage": True, "POST usage": False, "usage": True,
            "GET /api/open": False, "/api/open": True,
        }
        for route, expected in cases.items():
            with self.subTest(route):
                self.assertEqual(coverage.listed(route, entries, {"/api/admin/"}), expected)

    def test_dart_method_after_a_nested_call(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "api.dart").write_text("request('/files', data: body(a(1)), method: 'PUT'); request('/list');", encoding="utf-8")
            self.assertEqual(set(coverage.code_routes(root)), {"PUT /api/files", "GET /api/list"})


class ImplementedCommands(unittest.TestCase):
    def commands(self, name, source):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / name).write_text(source, encoding="utf-8")
            return coverage.cli_commands(Path(directory))

    def test_commands_in_comments_are_not_implemented(self):
        cases = [(name, source) for name in ["a.rs", "a.blasto"] for source in [
            "/*\n  blasto removed\n*/",
            "/**\n  blasto removed\n  blasto removed run\n */\n",
            "//   blasto removed\n  // blasto removed\n",
            "// don't\n/* it's \"\n  blasto removed\n*/",
        ]]
        cases.append(("a.rs", "/* a /* b */\n  blasto removed\n*/"))  # Rust comments nest.
        for name, source in cases:
            with self.subTest(name=name, source=source):
                self.assertEqual(self.commands(name, source), set())

    def test_commands_in_help_strings_are_implemented(self):
        cases = {
            "a.blasto": ["const help = `\n  blasto real\n`;", 'const help = "\n  blasto real\n";',
                         "const help = `https://x /*\n  blasto real\n*/`;"],
            "a.rs": ['const HELP: &str = "\n  blasto real\n";', 'const HELP: &str = "\\\n  blasto real\n";',
                     'const HELP: &str = r#"\n  blasto real "a"\n"#;', 'const HELP: &str = "https://x /*\n  blasto real\n*/";'],
        }
        for name, sources in cases.items():
            for source in sources:
                for text in [source, "/*\n  blasto removed\n*/\n" + source + "\n/*\n  blasto removed\n*/"]:
                    with self.subTest(name=name, source=text):
                        self.assertEqual(self.commands(name, text), {"blasto real"})


class NamedCommands(unittest.TestCase):
    def test_complete_names(self):
        cases = {
            "blasto extra": True, "Run `blasto extra`.": True, "Run Blasto Extra, then stop.": True, "/usr/bin/blasto extra --all": True,
            json.dumps("Usage:\nblasto extra\nblasto other"): True,
            "blasto extras": False, "blasto extra-files": False, "blasto extra_files": False, "blasto extra2": False,
            "my-blasto extra": False, "notblasto extra": False, "blasto": False,
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(coverage.named_commands({"blasto extra"}, text), {"blasto extra"} if expected else set())

    def test_subcommand_does_not_name_its_parent(self):
        commands = {"blasto extra", "blasto extra run"}
        self.assertEqual(coverage.named_commands(commands, "blasto extra run"), {"blasto extra run"})
        self.assertEqual(coverage.named_commands(commands, "blasto extra runs"), {"blasto extra"})
        self.assertEqual(coverage.named_commands(commands, "blasto extra, blasto extra run"), commands)
        self.assertEqual(coverage.named_commands(set(), "blasto extra"), set())


class NamedPages(unittest.TestCase):
    def test_names(self):
        home, admin = "web/home/index.html", "web/admin/index.html"
        cases = {
            "Open web/home/index.html.": {home}, "Open `./home/index.html`": {home}, "(/Admin/index.html)": {admin},
            json.dumps("Pages:\nweb/admin/index.html"): {admin}, f"{home}, {admin}": {home, admin},
            "index.html": set(), "old/web/home/index.html": set(), "web/home/index.html.bak": set(),
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual({f for f in (home, admin) if coverage.names_page(text, f, [home, admin])}, expected)

    def test_unique_filename(self):
        for text, expected in {"index.html": True, "home/index.html": False, "old-index.html": False}.items():
            with self.subTest(text):
                self.assertEqual(coverage.names_page(text, "web/admin/index.html", ["web/admin/index.html", "web/help.html"]), expected)


class SpecReferences(unittest.TestCase):
    def test_references(self):
        cases = {
            "[guard](spec/guard.blastospec).": ["spec/guard.blastospec"],
            "**spec/guard.blastospec** and `./spec/a/*.blastospec`": ["spec/guard.blastospec", "spec/a/*.blastospec"],
            "guard.blastospec#rules": ["guard.blastospec"],
            "https://example.test/spec/guard.blastospec": [],
            "other/spec/guard.blastospec": [],
            "spec/guard.blastospec.bak": [],
            "a `.blastospec` file": [],
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual([ref for ref, _ in coverage.spec_references(text)], expected)


class Enforcement(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("CLAUDE.md", "Read spec/service.blastospec.")
        self.write("AGENTS.md", "Read spec/service.blastospec.")
        self.write(coverage.SETTINGS_FILE, (REPO / coverage.SETTINGS_FILE).read_text(encoding="utf-8"))
        self.spec("/api/listed")

    def write(self, name, text):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def spec(self, *paths):
        self.write("spec/service.blastospec", json.dumps({"endpoints": [{"method": "GET", "path": p} for p in paths]}))

    def level(self, **levels):
        self.write(coverage.SETTINGS_FILE, json.dumps(levels))

    def run_checker(self, *args, **variables):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLASTOSPEC_") and k != "GITHUB_ACTIONS"}
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), *args], env={**env, **variables}, capture_output=True, text=True)

    def check(self, *args, **variables):
        done = self.run_checker(*args, **variables)
        return done.returncode, done.stdout

    def test_repository_requires_coverage_and_spec(self):
        level = json.loads((REPO / coverage.SETTINGS_FILE).read_text(encoding="utf-8"))
        self.assertEqual((level["coverage_check"], level["require_spec"]), ("required", "required"))

    def test_listed_route_passes(self):
        self.write("blasto/routes.blasto", 'if (action === "GET /api/listed") {}')
        # The workflow passes unset repository variables as empty strings.
        self.assertEqual(self.check(BLASTOSPEC_COVERAGE_CHECK="", BLASTOSPEC_REQUIRE_SPEC="")[0], 0)

    def test_unlisted_routes_fail(self):
        for source in ['if (action === "GET /api/extra") {}', 'if (action === "GET /extra") {}', 'if (path.startsWith("/api/extra/")) {}',
                       'const part = record(rest, "extra", "none");']:
            with self.subTest(source):
                self.write("blasto/routes.blasto", source)
                code, output = self.check()
                self.assertEqual(code, 1, output)
                self.assertIn("extra", output)
                self.assertIn("(blasto/routes.blasto) is not listed", output)

    def test_unlisted_command_fails(self):
        self.write("blasto/help.blasto", "const help = `\n  blasto extra\n`;")
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("CLI command 'blasto extra'", output)

    def test_command_needs_its_complete_name(self):
        self.write("blasto/help.blasto", "const help = `\n  blasto extra\n`;")
        self.write("spec/cli.blastospec", json.dumps({"rule": "Run blasto extras."}))
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("CLI command 'blasto extra'", output)
        self.write("spec/cli.blastospec", json.dumps({"rule": "Run blasto extra."}))
        self.assertEqual(self.check()[0], 0)

    def test_consumed_endpoint_does_not_cover_a_local_route(self):
        self.write("blasto/routes.blasto", 'if (action === "POST /api/invoices") {}')
        endpoint = {"method": "POST", "path": "/api/invoices"}
        spec = {"consumes": [{"service": "billing", "required_endpoints": [endpoint]}]}
        self.write("spec/service.blastospec", json.dumps(spec))
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("POST /api/invoices (blasto/routes.blasto) is not listed", output)
        self.assertIn("1 consumed endpoint(s) were not checked", output)
        self.write("spec/service.blastospec", json.dumps(dict(spec, endpoints=[endpoint])))
        self.assertEqual(self.check()[0], 0)

    def test_consumed_text_does_not_cover_a_command_or_screen(self):
        self.write("blasto/help.blasto", "const help = `\n  blasto extra\n`;")
        self.write("web/invoices.html", "")
        self.write("spec/service.blastospec", json.dumps({"consumes": [{"service": "billing", "notes": "blasto extra opens invoices.html"}]}))
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("CLI command 'blasto extra'", output)
        self.assertIn("Screen web/invoices.html", output)

    def test_relative_route_needs_an_entry_under_a_mount(self):
        self.write("blasto/routes.blasto", 'if (path.startsWith("/api/admin/trust/")) {}')
        self.write("blasto/trust.blasto", 'if (key === "GET usage") {}')
        # The same path on a consumed service is not an entry for this one.
        self.spec("/api/admin/trust/audit", "/api/trust/usage")
        self.assertEqual(self.check()[0], 1)
        self.spec("/api/admin/trust/usage")
        self.assertEqual(self.check()[0], 0)

    def test_each_route_table_needs_its_own_entries(self):
        for name in "ab":
            self.write(f"blasto/{name}.blasto", f'if (path.startsWith("/api/{name}/")) {{ if (key === "GET usage") {{}} }}')
        self.spec("/api/a/usage", "/api/b/health")
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("GET usage under /api/b/ (blasto/b.blasto) is not listed", output)
        self.assertNotIn("under /api/a/", output)
        self.spec("/api/a/usage", "/api/b/usage")
        self.assertEqual(self.check()[0], 0)

    def test_parameterized_prefix_matches_the_spec(self):
        for source, path in [("/api/users/${id}/", "/api/users/{id}/reports"), ("/api/files/${id}/", "/api/files/:id/download")]:
            with self.subTest(source):
                self.write("blasto/routes.blasto", f"if (path.startsWith(`{source}`)) {{}}")
                self.spec(path)
                code, output = self.check()
                self.assertEqual(code, 0, output)
                self.spec("/api/listed", path.rpartition("/")[0])
                self.assertEqual(self.check()[0], 1)

    def test_screens_that_share_a_filename_need_their_paths(self):
        self.write("web/home/index.html", "")
        self.write("web/admin/index.html", "")
        self.write("spec/screens.blastospec", json.dumps({"rule": "Open web/home/index.html."}))
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("Screen web/admin/index.html", output)
        self.assertNotIn("Screen web/home/index.html", output)
        self.write("spec/screens.blastospec", json.dumps({"rule": "Open web/home/index.html or web/admin/index.html."}))
        self.assertEqual(self.check()[0], 0)

    def test_missing_spec_or_pointer_fails(self):
        self.write("AGENTS.md", "No pointer.")
        self.assertEqual(self.check()[0], 1)
        self.write("AGENTS.md", "Read spec/service.blastospec.")
        (self.root / "spec/service.blastospec").unlink()
        self.assertEqual(self.check()[0], 1)

    def test_coverage_is_required_without_specs(self):
        (self.root / "spec/service.blastospec").unlink()
        gaps = {
            "blasto/routes.blasto": ('if (action === "GET /api/unlisted") {}', "GET /api/unlisted (blasto/routes.blasto) is not listed"),
            "blasto/table.blasto": ('if (key === "GET usage") {}', "GET usage (blasto/table.blasto) is not listed"),
            "blasto/help.blasto": ("const help = `\n  blasto extra\n`;", "CLI command 'blasto extra'"),
            "web/extra.html": ("", "Screen web/extra.html"),
        }
        for name, (text, _) in gaps.items():
            self.write(name, text)
        for require_spec in ["warn", "off"]:
            for coverage_check, status in [("required", 1), ("warn", 0), ("off", 0)]:
                with self.subTest(require_spec=require_spec, coverage_check=coverage_check):
                    self.level(coverage_check=coverage_check, require_spec=require_spec, scheduled_review="off")
                    code, output = self.check()
                    self.assertEqual(code, status, output)
                    for _, message in gaps.values():
                        (self.assertNotIn if coverage_check == "off" else self.assertIn)(message, output)
        # With nothing to cover, a repository without specs passes.
        for name in gaps:
            (self.root / name).unlink()
        self.level(coverage_check="required", require_spec="off")
        self.assertEqual(self.check()[0], 0)

    def test_commented_route_does_not_need_a_spec(self):
        self.write("src/routes.ts", '// if (path === "/api/retired") {}\nif (path === "/api/listed") {}')
        code, output = self.check()
        self.assertEqual(code, 0, output)
        self.assertNotIn("/api/retired", output)
        self.write("src/routes.ts", 'const site = "https://example.test"; if (path === "/api/extra") {}')
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("/api/extra (src/routes.ts) is not listed", output)

    def test_commented_command_does_not_need_a_spec(self):
        sources = {"src/help.rs": 'const HELP: &str = "\n  blasto extra\n";', "src/help.blasto": "const help = `\n  blasto extra\n`;"}
        for name, source in sources.items():
            with self.subTest(name):
                self.write(name, "/*\n  blasto removed\n*/")
                code, output = self.check()
                self.assertEqual(code, 0, output)
                self.assertNotIn("blasto removed", output)
                self.write(name, "/*\n  blasto removed\n*/\n" + source)
                code, output = self.check()
                self.assertEqual(code, 1, output)
                self.assertIn("CLI command 'blasto extra'", output)
                self.assertNotIn("blasto removed", output)
                (self.root / name).unlink()

    def test_other_method_on_a_listed_path_fails(self):
        self.write("blasto/routes.blasto", 'if (action === "POST /api/listed") {}')
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("POST /api/listed (blasto/routes.blasto) is not listed", output)
        self.write("blasto/routes.blasto", 'if (path === "/api/listed") {}')
        self.assertEqual(self.check()[0], 0)

    def test_relative_route_keeps_its_method(self):
        self.write("blasto/routes.blasto", 'if (path.startsWith("/api/admin/trust/")) {}')
        self.write("blasto/trust.blasto", 'if (key === "DELETE usage") {}')
        self.spec("/api/admin/trust/usage")
        code, output = self.check()
        self.assertEqual(code, 1, output)
        self.assertIn("DELETE usage", output)

    def test_invalid_settings_fail(self):
        cases = {
            '{"coverage_check": "required",': "is not valid JSON",
            '["required"]': "must be a JSON object",
            '{"coverage_check": "require"}': "coverage_check must be off, warn or required",
            '{"coverage_check": ["required"]}': "coverage_check must be off, warn or required",
            '{"coverage_checks": "required"}': "coverage_checks is not a known check",
            '{"spec_ask_check": "always"}': "spec_ask_check must be off, warn or required",
        }
        for text, message in cases.items():
            with self.subTest(text):
                self.write(coverage.SETTINGS_FILE, text)
                code, output = self.check()
                self.assertEqual(code, 2, output)
                self.assertIn(message, output)
                code, output = self.check("--json")
                self.assertEqual((code, json.loads(output)["fail"]), (2, True))

    def test_unreadable_settings_fail(self):
        (self.root / coverage.SETTINGS_FILE).unlink()
        (self.root / coverage.SETTINGS_FILE).mkdir()
        code, output = self.check()
        self.assertEqual(code, 2, output)
        self.assertIn("cannot be read", output)

    def test_invalid_variable_fails(self):
        for name in ["BLASTOSPEC_COVERAGE_CHECK", "BLASTOSPEC_SPEC_ASK_CHECK"]:
            with self.subTest(name):
                code, output = self.check(**{name: "require"})
                self.assertEqual(code, 2, output)
                self.assertIn(f"{name} must be off, warn or required", output)

    def test_invalid_settings_are_annotated(self):
        self.write(coverage.SETTINGS_FILE, "{")
        self.assertIn("::error title=BlastoSpec settings::", self.check(GITHUB_ACTIONS="true")[1])

    def test_annotations_stay_out_of_json(self):
        self.write("blasto/routes.blasto", 'if (action === "GET /api/unlisted") {}')
        cases = {
            '{"coverage_check": "required"}': (1, "::error title=BlastoSpec coverage_check::GET /api/unlisted"),
            '{"coverage_check": "warn"}': (0, "::warning title=BlastoSpec coverage_check::GET /api/unlisted"),
            "{": (2, "::error title=BlastoSpec settings::"),
        }
        for text, (status, annotation) in cases.items():
            with self.subTest(text):
                self.write(coverage.SETTINGS_FILE, text)
                expected = self.run_checker("--json")
                done = self.run_checker("--json", GITHUB_ACTIONS="true")
                self.assertEqual(done.returncode, status, done.stderr)
                self.assertEqual(json.loads(done.stdout), json.loads(expected.stdout))
                self.assertIn(annotation, done.stderr)
                self.assertEqual(expected.stderr, "")
                # The text report keeps its annotations on stdout.
                done = self.run_checker(GITHUB_ACTIONS="true")
                self.assertIn(annotation, done.stdout)
                self.assertEqual((done.returncode, done.stderr), (status, ""))

    def test_empty_repository_reports_json_in_actions(self):
        self.root = self.root / "empty"
        self.root.mkdir()
        done = self.run_checker("--json", GITHUB_ACTIONS="true")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["findings"]["require_spec"])
        self.assertIn("::warning title=BlastoSpec require_spec::", done.stderr)

    def test_pointers_must_resolve(self):
        cases = {
            "Read spec/deleted.blastospec.": "AGENTS.md points at spec/deleted.blastospec, which does not exist.",
            # The name of a real spec at the end of a longer name is not a pointer to it.
            "Read spec/old-service.blastospec.": "AGENTS.md points at spec/old-service.blastospec",
            "Read old-service.blastospec.": "AGENTS.md does not point at",
            "Read spec/service.blastospec and spec/deleted.blastospec.": "AGENTS.md points at spec/deleted.blastospec",
            "Read spec/deleted-*.blastospec.": "AGENTS.md points at spec/deleted-*.blastospec",
        }
        for text, message in cases.items():
            with self.subTest(text):
                self.write("AGENTS.md", text)
                code, output = self.check()
                self.assertEqual(code, 1, output)
                self.assertIn(message, output)

    def test_literal_and_wildcard_pointers_resolve(self):
        self.write("spec/nested/other.blastospec", "{}")
        for ref in ["spec/service.blastospec", "service.blastospec", "other.blastospec", "spec/*.blastospec",
                    "spec/serv?ce.blastospec", "spec/**/other.blastospec", "*.blastospec"]:
            with self.subTest(ref):
                self.write("AGENTS.md", f"Read `{ref}`.")
                code, output = self.check()
                self.assertEqual(code, 0, output)
        # A single * stays inside one folder.
        self.write("AGENTS.md", "Read `spec/oth*.blastospec`.")
        self.assertEqual(self.check()[0], 1)

    def test_missing_checkouts_are_findings(self):
        self.write("spec/client.blastospec", json.dumps({"consumes": [
            {"service": "billing", "required_endpoints": [{"method": "GET", "path": "/api/invoices"}]}]}))
        with tempfile.TemporaryDirectory() as repos:
            for args, message in [((), "1 consumed endpoint(s) were not checked"), (("--repos", repos), "for service billing")]:
                for level, status in [("required", 1), ("warn", 0), ("off", 0)]:
                    with self.subTest(level=level, args=args):
                        self.level(cross_repo=level)
                        code, output = self.check(*args)
                        self.assertEqual(code, status, output)
                        (self.assertNotIn if level == "off" else self.assertIn)(message, output)

            self.level(cross_repo="required")
            listing = Path(repos) / "blasto-billing" / "spec" / "api.blastospec"
            listing.parent.mkdir(parents=True)
            for method, status in [("GET", 0), ("POST", 1)]:
                with self.subTest(method):
                    listing.write_text(json.dumps({"endpoints": [{"method": method, "path": "/api/invoices"}]}), encoding="utf-8")
                    code, output = self.check("--repos", repos)
                    self.assertEqual(code, status, output)
            # A service that only consumes the endpoint does not provide it.
            listing.write_text((self.root / "spec/client.blastospec").read_text(encoding="utf-8"), encoding="utf-8")
            code, output = self.check("--repos", repos)
            self.assertEqual(code, 1, output)
            self.assertIn("blasto-billing does not list it", output)

    def test_no_consumed_endpoints_need_no_checkout(self):
        self.level(cross_repo="required")
        self.assertEqual(self.check()[0], 0)


if __name__ == "__main__":
    unittest.main()
