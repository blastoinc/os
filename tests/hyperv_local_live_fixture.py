"""Measure the one-runner handoff with sparse ISO headers and simulated Windows calls."""
from contextlib import redirect_stdout
from functools import cache
from io import StringIO
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import hyperv_local_live as live
from hyperv_exchange import require


ENV = {"GITHUB_REPOSITORY": "blastoinc/os", "GITHUB_EVENT_NAME": "workflow_dispatch",
       "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTIONS": "true",
       "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_ARCH": "X64", "RUNNER_OS": "Windows",
       "GITHUB_RUN_ID": "121", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "3" * 40,
       "BLASTO_WINDOWS_CHECK": "core-live", "GITHUB_JOB": "probe"}
NAME = "BlastoProbe-" + "c" * 32
COUNT = 256 << 20


def extract(n, base):
    source = "amd64/blasto-core-amd64.iso"
    if n == 38:
        source = "desktop-amd64/blasto-desktop-amd64.iso"
    path = base / ("windows-kit.zip" if n == 39 else source.split("/")[-1])
    name = {1: NAME + "/other", 2: "Debian", 3: NAME[:-1]}.get(n, NAME)

    def run(args, **kw):
        assert n != 39
        assert args[1:] == ["--distribution", NAME, "--user", "builder", "--exec",
                            "/usr/bin/env", "-i", "/bin/cat", "/home/builder/source/out/" + source]
        assert args[0] == base / "System32" / "wsl.exe" and kw["cwd"] == base
        assert kw["timeout"] == 300 and "WSLENV" not in kw["env"]
        assert kw["stdin"] == subprocess.DEVNULL and kw["stderr"] == subprocess.PIPE
        kw["stdout"].write(b"\x00\n\xff")
        return subprocess.CompletedProcess(args, int(n == 4))

    env = dict(SystemRoot=str(base), LOCALAPPDATA=str(base), WSLENV="private")
    with patch.dict(os.environ, env), patch.object(subprocess, "run", run):
        if n == 5:
            path.write_bytes(b"unchanged")
        try:
            live.copy(name, path)
        except FileExistsError:
            assert path.read_bytes() == b"unchanged"
            raise ValueError("Preserved existing destination") from None
        assert path.read_bytes() == b"\x00\n\xff"


@cache
def checksum_of_original(count):
    with tempfile.TemporaryDirectory() as other:
        original = Path(other) / live.ISO
        with original.open("xb") as f:
            f.seek(32768)
            f.write(b"\x01CD001\x01" + bytes(33) + b"BLASTO_LIVE_" + b"F0" * 10)
            f.truncate(count)
        return live.digest(original)


def handoff(n, base):
    env = dict(ENV, BLASTO_WINDOWS_CHECK="core-install") if n == 37 else ENV
    if n in (40, 41, 42):
        env = dict(ENV, BLASTO_WINDOWS_CHECK="desktop-live")
    if n == 47:
        env = dict(ENV, BLASTO_WINDOWS_CHECK="desktop-input")
    if n == 52:
        env = dict(ENV, BLASTO_WINDOWS_CHECK="desktop-install")
    desktop = env["BLASTO_WINDOWS_CHECK"] in ("desktop-live", "desktop-input", "desktop-install")
    count = (640 << 20) + 2048 if desktop else COUNT
    calls = []
    active = [("other", Path("private"), 2)] if n == 19 else []

    def copy(name, path):
        assert name == NAME and path == base / (live.DESKTOP_ISO if desktop else live.ISO)
        with path.open("xb") as f:
            f.seek(16 * 2048)
            f.write(b"\x01CD001\x01")
            f.seek(16 * 2048 + 40)
            f.write(b"BLASTO_LIVE".ljust(32) if n == 13 else b"BLASTO_LIVE_" + b"F0" * 10)
            f.truncate(count)
        calls.append("copy")

    def git(args, **kw):
        assert args[0] == "git" and calls == ["copy"]
        if args[1:] == ["rev-parse", "HEAD"]:
            return ("4" * 40 if n == 20 else ENV["GITHUB_SHA"]) + "\n"
        assert args[1:] == ["status", "--porcelain"]
        return b"changed" if n == 21 else b""

    def apply(folder, trial):
        assert trial == env["BLASTO_WINDOWS_CHECK"] and folder == base and calls == ["copy"]
        calls.append("boot")
        if n == 22:
            with boot.iso.open("r+b") as stream:
                stream.write(b"!")
        if n == 23:
            boot.note.write_bytes(b"{}\n")
        if n == 24:
            raise ValueError("Guest failure")

    boot = live.Boot(base, live.selection(env))
    size = {7: COUNT - 1, 8: (640 << 20) + 1, 9: True, 10: COUNT + 1, 41: COUNT}.get(n, count)
    with patch.dict(os.environ, env, clear=True), patch.object(live, "copy", copy), \
            patch.object(live, "power", apply), patch.object(live.host, "registered", return_value=active), \
            patch.object(subprocess, "check_output", git):
        if n == 14:
            (base / "stale").touch()
        if n == 25:
            return boot.verify()
        checksum = {11: "a" * 63, 12: "0" * 64}.get(n, checksum_of_original(count))
        boot.save(NAME, size, checksum)
        if n == 15:
            boot.save(NAME, size, checksum)
        if n == 16:
            boot.note.write_bytes(b"{}\n")
        if n == 17:
            with boot.iso.open("r+b") as stream:
                stream.write(b"!")
        if n == 18:
            os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        if n == 42:
            os.environ["BLASTO_WINDOWS_CHECK"] = "core-live"
        if n == 26:
            os.link(boot.iso, base / "second")
        if n == 27:
            (base / "extra").touch()
        try:
            boot.start()
        finally:
            assert calls == (["copy", "boot"] if n in (6, 22, 23, 24, 37, 40, 47, 52) else ["copy"])


def powershell(n, base):
    steps = list(live.DESKTOP_RESULTS if n in (43, 45, 46) else live.RESULTS)
    if n in (48, 49, 50, 51):
        steps = list(live.DESKTOP_RESULTS)
        if n != 49:
            steps.insert(2 if n == 51 else 1, b"The guest received a virtual mouse click, six keystrokes and Return.")
    if n == 46:
        steps[2] = live.RESULTS[2]
    if 29 <= n <= 32:
        steps.pop(n - 29)
    if n == 33:
        steps.reverse()
    if n == 34:
        steps.append(steps[0])
    if n == 35:
        steps[0] += b" ::error::private"
    data = b"private\n" + b"\r\n".join(steps) + b"\r\n"

    def run(args, **kw):
        assert args[:5] == ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File"]
        assert Path(args[-1]) == Path(__file__).parent / "windows" / "hyperv-live.ps1"
        assert kw["capture_output"] and kw["stdin"] == subprocess.DEVNULL and kw["timeout"] == 6600
        assert kw["env"]["BLASTO_LOCAL_FOLDER"] == base.name
        return subprocess.CompletedProcess(args, int(n == 36), data, b"private")

    trace = StringIO()
    with patch.object(subprocess, "run", run), redirect_stdout(trace):
        try:
            choice = "desktop-live" if n in (43, 44, 46, 50) else "core-live"
            live.power(base, "desktop-input" if n in (48, 49, 51) else choice)
        finally:
            assert "private" not in trace.getvalue()


def installation(n):
    lines = []
    for i in (1, 2):
        phases = ("install", "installed", "unchanged", "recover", "restored")
        lines.extend(f"Verified Desktop {phase} and guest shutdown in 800 ms.".encode() for phase in phases)
        lines.extend([b"Verified the disposable VHDX after recovery.", b"Removed the temporary Desktop VM.",
                      b"Verified the unchanged Desktop ISO.", f"Removed the temporary files for guest {i}.".encode()])
    if n == 54:
        del lines[9:]
    if n == 55:
        lines[3] = lines[3].replace(b"Desktop", b"Core")
    if n == 56:
        lines[16] = b"Verified the unchanged Core ISO."
    if n == 57:
        lines[1], lines[2] = lines[2], lines[1]
    if n == 58:
        lines.pop(4)
    if n == 59:
        lines.pop(17)
    if n == 60:
        lines.insert(5, live.INPUT_REPLY)
    if n == 61:
        lines[0] = lines[0].replace(b"800", b"0")
    live.replies(lines, "core-install" if n == 62 else "desktop-install")


def measure(scenario):
    try:
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            base = Path(folder).resolve()
            if scenario < 6 or scenario in (38, 39):
                extract(scenario, base)
            elif scenario < 28 or scenario in (37, 40, 41, 42, 47, 52):
                handoff(scenario, base)
            elif scenario < 52:
                powershell(scenario, base)
            else:
                installation(scenario)
    except ValueError:
        return 0
    return 1
