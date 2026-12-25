"""CLI consent and failure paths. Never change an account or start a browser."""
from contextlib import redirect_stderr, redirect_stdout
import getpass
from io import StringIO
from pathlib import Path
import runpy
import secrets
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
sys.path.insert(0, str(ROOT / "apps"))
import owner
import home_choice

cli = runpy.run_path(str(ROOT / "installer/blasto-install"))
owner.POLICY = (str(ROOT / "out/account-action-amd64"),)
home_choice.POLICY = (str(ROOT / "out/home-action-amd64"),)
password = secrets.token_urlsafe(21)
unlock = secrets.token_urlsafe(24)
phrase = "INSTALL vda abcd1234"


def exercise(args, reply=phrase, hidden=(), tty=True):
    calls = []
    protected = "--encrypt-home" in args
    approval = phrase + " HOME" if protected else phrase

    def request(op, confirmation="", **kwargs):
        calls.append(op)
        if op == "preview":
            assert "account" not in kwargs and "unlock" not in kwargs
            assert kwargs.get("encrypted", False) is protected
            return {"profile": "core", "disk": "vda", "model": "VirtIO",
                    "size": 12 * 1024 ** 3, "home_system_mib": 8192, "products": {}, "confirmation": phrase}
        assert op == "install" and confirmation == approval
        if protected:
            assert kwargs["encrypted"] is True and kwargs["unlock"] == unlock
        else:
            assert "unlock" not in kwargs and not kwargs.get("encrypted")
        entry = kwargs["account"]
        if "--preview-account" in args:
            assert entry == {"mode": "preview", "password": ""}
        else:
            assert entry == {"mode": "owner", "password": password}
        return {"installed": "vda", "checkpoint": "fixture"}

    main = cli["main"]
    result, error = StringIO(), None
    with patch.object(sys, "argv", ["blasto-install", *args]), \
            patch.dict(main.__globals__, {"request": request}), patch("builtins.input", return_value=reply), \
            patch.object(sys.stdin, "isatty", return_value=tty), \
            patch.object(getpass, "getpass", side_effect=hidden) as prompt, \
            redirect_stderr(result), redirect_stdout(result):
        try:
            main()
        except (ValueError, SystemExit) as exc:
            error = str(exc)
    assert all(value not in result.getvalue() + str(error) for value in (password, unlock))
    return calls, prompt.call_count, error


assert exercise(["--preview"]) == (["preview"], 0, None)
assert exercise([], reply="") == (["preview"], 0, None)
assert exercise([], hidden=[""]) == (["preview"], 1, None)
assert exercise([], hidden=[EOFError()]) == (["preview"], 1, None)
assert exercise([], hidden=[password, KeyboardInterrupt()]) == (["preview"], 2, None)
for prompts in ([password, "different"], ["short", "short"], [getpass.GetPassWarning()]):
    calls, count, error = exercise([], hidden=prompts)
    assert calls == ["preview"] and count == len(prompts) and error
assert exercise([], hidden=[password, password]) == (["preview", "install"], 2, None)
assert exercise(["--preview-account"]) == (["preview", "install"], 0, None)
assert exercise([], tty=False)[0:2] == (["preview"], 0)
assert exercise(["--checkpoints", "--preview-account"]) == ([], 0, "2")
print("Owner CLI hidden entry, cancellation, text checks, preview and failure boundaries passed")

encrypted = ["--encrypt-home"]
assert exercise(encrypted + ["--preview"]) == (["preview"], 0, None)
assert exercise(encrypted + ["--preview-account"]) == ([], 0, "2")
assert exercise(encrypted + ["--checkpoints"]) == ([], 0, "2")
# The old confirmation must never authorize a different partition plan.
assert exercise(encrypted) == (["preview"], 0, None)
confirm = phrase + " HOME"
for sequence in ([""], [EOFError()], [unlock, KeyboardInterrupt()]):
    assert exercise(encrypted, confirm, [password, password, *sequence]) == (["preview"], 2 + len(sequence), None)
for sequence in ([unlock, "different"], [password, password], ["short", "short"],
                 [getpass.GetPassWarning()], [unlock, getpass.GetPassWarning()]):
    calls, count, error = exercise(encrypted, confirm, [password, password, *sequence])
    assert calls == ["preview"] and count == 2 + len(sequence) and error
assert exercise(encrypted, confirm, [password, password, unlock, unlock]) == (["preview", "install"], 4, None)
print("Encrypted home requires independent hidden input and confirmation. Cancellation leaves the disk unchanged.")
