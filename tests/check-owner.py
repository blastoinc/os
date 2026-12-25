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

cli = runpy.run_path(str(ROOT / "installer/blasto-install"))
owner.POLICY = (str(ROOT / "out/account-action-amd64"),)
password = secrets.token_urlsafe(21)
phrase = "INSTALL vda abcd1234"


def exercise(args, reply=phrase, hidden=(), tty=True):
    calls = []

    def request(op, confirmation="", **kwargs):
        calls.append(op)
        if op == "preview":
            assert "account" not in kwargs
            return {"profile": "core", "disk": "vda", "model": "VirtIO",
                    "size": 4294967296, "products": {}, "confirmation": phrase}
        assert op == "install" and confirmation == phrase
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
    assert password not in result.getvalue() + str(error)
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
