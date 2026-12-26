"""Run the BlastoSpec coverage checker on small temporary repositories."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts/blastospec_coverage.py"
SETTINGS = "blastospec.enforcement.json"
BLOCKING = {"coverage_check": 3, "require_spec": 4, "cross_repo": 5}


def listing(*routes, **extra):
    entries = [dict(zip(("method", "path"), route.split(" "))) for route in routes]
    return json.dumps(dict(endpoints=entries, **extra))


def consumer(service="billing"):
    return listing("GET /api/listed", consumes=[
        {"service": service, "required_endpoints": [{"method": "GET", "path": "/api/invoices"}]}])


def prepare(scenario, root, repos):
    """Write the files for one case. Return the variables and arguments for the checker."""
    def write(name, text, base=root):
        file = base / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def source(text):
        write("src/routes.blasto", text)

    def level(**changes):
        write(SETTINGS, json.dumps(dict(shipped, **changes)))

    # Each case starts from the settings this repository ships and one covered route.
    shipped = json.loads((ROOT / SETTINGS).read_text(encoding="utf-8"))
    level()
    pointer = "Read spec/service.blastospec."
    write("CLAUDE.md", pointer)
    write("AGENTS.md", pointer)
    write(".github/pull_request_template.md", "List the affected BlastoSpec files.")
    write("spec/service.blastospec", listing("GET /api/listed"))
    source('if (action === "GET /api/listed") {}')
    gap = 'if (action === "GET /api/extra") {}'
    mounted = 'if (path.startsWith("/api/admin/")) {}\nif (key === "%s usage") {}'

    if scenario == 1:
        source(gap)
    if scenario == 2:
        source('if (action === "POST /api/listed") {}')
    if scenario == 3:
        source('if (path === "/api/listed") {}')
    if scenario == 4:
        source('if (path === "/api/extra") {}')
    if scenario in (5, 6):
        write("spec/service.blastospec", listing("GET /api/admin/usage"))
        source(mounted % ("GET" if scenario == 5 else "POST"))
    if scenario == 7:
        write("src/help.blasto", "const help = `\n  blasto extra\n`;")
    if scenario == 8:
        write("web/extra.html", "<title>Extra</title>")
    if scenario == 9:
        (root / "spec/service.blastospec").unlink()
        source("")  # A route would be a coverage failure too.
    if scenario == 10:
        write("AGENTS.md", "No pointer.")
    if scenario == 11:
        (root / "CLAUDE.md").unlink()
    if scenario == 12:
        write("AGENTS.md", "Read spec/deleted.blastospec.")
    if scenario == 13:
        write("AGENTS.md", pointer + " Then read spec/deleted.blastospec.")
    if scenario == 14:
        write("AGENTS.md", "Read `spec/*.blastospec`.")
    if scenario == 15:
        write("AGENTS.md", "Read `spec/deleted-*.blastospec`.")
    if 16 <= scenario <= 21:
        source(gap)
    if scenario == 16:
        level(coverage_check="warn")
    if scenario == 17:
        level(coverage_check="off", scheduled_review="off")
    if scenario == 18:
        return {"BLASTOSPEC_COVERAGE_CHECK": "warn"}, []
    if scenario == 19:
        level(coverage_check="warn")
        return {"BLASTOSPEC_COVERAGE_CHECK": "required"}, []
    if scenario == 20:
        return {"BLASTOSPEC_COVERAGE_CHECK": ""}, []
    if scenario == 21:
        (root / SETTINGS).unlink()
    if scenario == 22:
        write(SETTINGS, '{"coverage_check": "required",')
    if scenario == 23:
        level(coverage_check="require")
    if scenario == 24:
        write(SETTINGS, '["required"]')
    if scenario == 25:
        level(coverage_checks="required")
    if scenario == 26:
        return {"BLASTOSPEC_COVERAGE_CHECK": "require"}, []
    if 27 <= scenario <= 31:
        write("spec/service.blastospec", consumer())
        level(cross_repo="warn" if scenario == 29 else "required")
        if scenario >= 30:
            write("billing/spec/api.blastospec",
                  listing("GET /api/invoices" if scenario == 30 else "POST /api/invoices"), repos)
        return {}, [] if scenario == 27 else ["--repos", str(repos)]
    if scenario == 32:
        level(cross_repo="required")
    if scenario in (33, 34):
        source('if (action === "GET /api/invoices") {}')
        level(cross_repo="off")
        write("spec/client.blastospec", consumer())
        if scenario == 34:
            write("spec/service.blastospec", listing("GET /api/invoices"))
    if scenario == 35:
        level(cross_repo="required")
        write("spec/service.blastospec", consumer())
        write("billing/spec/api.blastospec", consumer("ledger"), repos)
        return {}, ["--repos", str(repos)]
    if 36 <= scenario <= 38:
        write("src/help.blasto", "const help = `\n  blasto extra\n" + ("  blasto extra run\n" if scenario == 38 else "") + "`;")
        named = {36: "blasto extras", 37: "blasto extra", 38: "blasto extra run"}[scenario]
        write("spec/cli.blastospec", json.dumps({"rule": f"Run {named}."}))
    if scenario in (39, 40):
        for name in "ab":
            write(f"src/{name}.blasto", f'if (path.startsWith("/api/{name}/")) {{ if (key === "GET usage") {{}} }}')
        write("spec/tables.blastospec", listing("GET /api/a/usage", "GET /api/b/" + ("health" if scenario == 39 else "usage")))
    if scenario == 41:
        write("src/mounts.blasto", 'if (path.startsWith("/api/a/")) {}\nif (path.startsWith("/api/b/")) {}')
        write("src/table.blasto", 'if (key === "GET usage") {}')
        write("spec/tables.blastospec", listing("GET /api/a/usage", "GET /api/b/health"))
    if scenario in (42, 43):
        source("if (path.startsWith(`/api/users/${id}/`)) {}")
        write("spec/users.blastospec", listing("GET /api/users/{id}" + ("/reports" if scenario == 42 else "")))
    if 44 <= scenario <= 46:
        write("web/admin/index.html", "<title>Admin</title>")
        if scenario != 46:
            write("web/home/index.html", "<title>Home</title>")
        named = {44: "web/home/index.html", 45: "web/home/index.html and web/admin/index.html", 46: "index.html"}[scenario]
        write("spec/screens.blastospec", json.dumps({"rule": f"Open {named}."}))
    if scenario in (47, 48):
        (root / "spec/service.blastospec").unlink()
        level(require_spec="off" if scenario == 47 else "warn")
    if scenario == 49:
        write("src/routes.ts", '// if (path === "/api/retired") {}\nif (path === "/api/listed") {} /* "GET /api/retired" */')
    if scenario == 50:
        write("src/routes.py", '# if path == "/api/retired":\nif path == "/api/listed":\n    pass')
    if scenario == 51:
        write("src/routes.ts", 'const site = "https://example.test"; if (path === "/api/extra") {}')
    if 52 <= scenario <= 54:
        source(gap)
        if scenario == 53:
            level(coverage_check="warn")
        if scenario == 54:
            write(SETTINGS, '{"coverage_check": "required",')
        return {"GITHUB_ACTIONS": "true"}, []
    if scenario in (55, 56):
        write("src/help." + ("blasto" if scenario == 55 else "rs"), "/* Retired:\n  blasto extra\n*/")
    if scenario == 57:
        write("src/help.blasto", "const help = `/*\n  blasto extra\n*/`;")
    if scenario == 58:
        write("src/help.rs", 'const HELP: &str = "/*\n  blasto extra\n*/";')
    return {}, []


def measure(target, scenario):
    """Return 0 clean, 1 warnings, 2 invalid settings, 3 coverage, 4 spec or pointer, 5 cross-repository."""
    with TemporaryDirectory() as tmp:
        root, repos = Path(tmp) / "repo", Path(tmp) / "siblings"
        root.mkdir()
        repos.mkdir()
        variables, args = prepare(scenario, root, repos)
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLASTOSPEC_") and k != "GITHUB_ACTIONS"}
        done = subprocess.run([sys.executable, CHECKER, "--root", root, "--json", *args],
                              env=dict(env, **variables), text=True, capture_output=True, timeout=30)
        # In GitHub Actions the annotations go to stderr, so stdout is still one JSON document.
        messages = done.stderr.splitlines()
        annotated = "GITHUB_ACTIONS" in variables
        if bool(messages) != annotated or not all(m.startswith(("::error ", "::warning ")) for m in messages):
            raise ValueError(f"Unexpected messages: {done.stderr!r}")
        report = json.loads(done.stdout)
        if report["fail"] != (done.returncode != 0):
            raise ValueError("The report and exit status disagree")
        if done.returncode == 2:
            return 2
        found = {check for check, items in report["findings"].items() if items}
        if done.returncode == 0:
            return 1 if found else 0
        blocking = [check for check in found if report["level"][check] == "required"]
        if done.returncode != 1 or len(blocking) != 1:
            raise ValueError(f"Expected one blocking check: {done.returncode} {blocking}")
        return BLOCKING[blocking[0]]
