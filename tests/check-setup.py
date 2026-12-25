"""Check non-interactive installer boundaries and choices without a guest."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from setup_fixture import products, ROOT


def cli(argv, reply=""):
    calls = []
    phrase = "INSTALL vda sample"
    inventory = {"vibe": SimpleNamespace(version="1")} if "--app-and-trial-link" in argv else {}
    view = {"disk": "vda", "size": 8 * 1024**3, "model": "test", "profile": "desktop",
            "products": products.choices("desktop", inventory), "warning": "", "confirmation": phrase}

    def call(action, confirmation="", *, apps, trial, account=None, docker=False):
        assert docker == ("--docker" in argv)
        calls.append((action, apps, trial))
        if action == "preview":
            return view
        assert account == {"mode": "preview", "password": ""}
        assert (action, confirmation) == ("install", phrase)
        return {"installed": "vda", "checkpoint": "sample"}

    run = runpy.run_path(str(ROOT / "installer/blasto-install"))["main"]
    out = StringIO()
    with patch.dict(run.__globals__, {"request": call}), patch("builtins.input", return_value=reply), \
            patch.object(sys, "argv", ["blasto-install"] + argv), redirect_stdout(out), redirect_stderr(out):
        try:
            run()
        except SystemExit as error:
            assert error.code == 2 and not calls
            return [], "rejected"
    return calls, out.getvalue()


calls, output = cli(["--preview"])
assert calls == [("preview", {}, False)] and "link only" in output and "skip" in output
args = ["--app", "vibe", "--link", "bots", "--link", "command-center", "--trial"]
choices = {"vibe": "install", "bots": "link", "command-center": "link"}
calls, output = cli(args)
assert calls == [("preview", choices, True)] and "Cancelled" in output
calls, output = cli(args + ["--preview-account"], "INSTALL vda sample")
assert calls == [("preview", choices, True), ("install", choices, True)]
assert "install app" in output and "trial signup link" in output and "product information link" in output
combo = ["--app-and-trial-link", "vibe", "--app", "pulse", "--link", "node"]
choices = {"vibe": "install-link", "pulse": "install", "node": "link"}
calls, output = cli(combo + ["--preview-account"], "INSTALL vda sample")
assert calls == [("preview", choices, False), ("install", choices, False)]
assert "install app and add trial signup link" in output and "or both" in output
assert "--app-and-trial-link ID" in output
for args in (["--app-and-trial-link", "vibe", "--app", "vibe"],
             ["--app-and-trial-link", "vibe", "--link", "vibe"],
             ["--checkpoints", "--app-and-trial-link", "vibe"],
             ["--check-efi", "--app-and-trial-link", "vibe"],
             ["--repair-efi", "--app-and-trial-link", "bots"],
             ["--link", "vibe", "--app", "vibe"], ["--app", "node", "--app", "node"],
             ["--checkpoints", "--trial"], ["--restore", "any", "--app", "vibe"],
             ["--trial-days", "14"], ["--trial", "14"]):
    assert cli(args) == ([], "rejected")
calls, output = cli(["--preview", "--docker"])
assert calls == [("preview", {}, False)] and "Install Docker Engine" in output
calls, output = cli(["--docker", "--trial", "--app", "vibe"])
assert calls == [("preview", {"vibe": "install"}, True)] and "Cancelled" in output
for invalid in (["--docker", "--preview-account"], ["--docker", "--checkpoints"]):
    assert cli(invalid) == ([], "rejected")
print("CLI skip, preview, cancellation, mixed selection, consent and invalid input passed")

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    plan = products.Plan({}, {"vibe": "https://blasto.dev/trial/?plan=vibe"}, True)
    with patch.object(subprocess, "run", side_effect=AssertionError("No browser or signup during setup")):
        products.apply(root, plan, print)
    entries = list(root.rglob("*.desktop"))
    assert len(entries) == 2
    for entry in entries:
        subprocess.run(["desktop-file-validate", entry], check=True)
        assert "Autostart" not in entry.read_text()
    before = {entry: entry.read_bytes() for entry in entries}
    # Simulate an unavailable browser. The only service handoff is a standalone
    # launcher. Failure cannot change installed packages or grant entitlement.
    fake = TemporaryDirectory()
    script = Path(fake.name) / "fixture"
    captured = Path(fake.name) / "url"
    script.write_text('#!/bin/sh\nprintf "%s" "$1" > "$CAPTURE"\nexit "$RESULT"\n')
    script.chmod(0o755)
    for entry in entries:
        line, = [s for s in entry.read_text().splitlines() if s.startswith("Exec=")]
        opener, address = shlex.split(line[5:])
        assert opener == "/usr/bin/xdg-open" and address.startswith("https://blasto.dev/trial/")
        for result in (0, 1):
            # No desktop session. The real xdg-open receives only the fixture
            # browser, which records its arguments and never makes a request.
            env = dict(PATH="/usr/bin:/bin", HOME=fake.name, BROWSER=str(script),
                       CAPTURE=str(captured), RESULT=str(result))
            invocation = subprocess.run([opener, address], env=env, capture_output=True, timeout=15)
            assert bool(invocation.returncode) == bool(result)
            assert captured.read_text() == address
            captured.unlink()
    fake.cleanup()
    assert before == {entry: entry.read_bytes() for entry in root.rglob("*") if entry.is_file()}
print("Opt-in link syntax, no automatic signup, and unchanged files on a failed handoff passed")
