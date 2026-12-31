"""Exercise the one-job probe without importing a real distribution."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from arm_dispatch_fixture import require
import hyperv_local as host
import hyperv_local_probe as probe


def workflow():
    import yaml
    path = Path(__file__).resolve().parents[1] / ".github/workflows/hyperv-local.yml"
    doc = yaml.load(path.read_bytes(), Loader=yaml.BaseLoader)
    require(set(doc) == {"name", "on", "permissions", "jobs"} and doc["permissions"] == {"contents": "read"}
            and list(doc["on"]) == ["workflow_dispatch"] and list(doc["jobs"]) == ["probe"],
            "One manual read-only job")
    choices = ["probe", "core", "core-live", "core-install",
               "desktop-live", "desktop-input", "desktop-install", "core-link", "desktop-session", "core-services",
               "core-reservation", "core-app", "core-import"]
    guard = " || ".join(f"inputs.stage == '{name}'" for name in choices)
    stage = doc["on"]["workflow_dispatch"]["inputs"]["stage"]
    require(list(doc["on"]["workflow_dispatch"]["inputs"]) == ["stage"] and
            stage["type"] == "choice" and stage["required"] == "true" and
            stage["default"] == "probe" and stage["options"] == choices and list(host.STAGES) == choices,
            "Probe is the default")
    job = doc["jobs"]["probe"]
    require(set(job) == {"if", "runs-on", "timeout-minutes", "steps", "env"} and job["runs-on"] == "windows-2025"
            and job["timeout-minutes"] == "325" and job["env"] == {"BLASTO_WINDOWS_CHECK": "${{ inputs.stage }}"}
            and job["if"] == (
                "github.repository == 'blastoinc/os' && github.ref == 'refs/heads/main' && "
                f"github.event_name == 'workflow_dispatch' && ({guard})"), "Hosted Windows on main")
    checkout, step = job["steps"]
    require(checkout == {
        "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "with": {"persist-credentials": "false", "sparse-checkout-cone-mode": "false",
                 "sparse-checkout": "/*\n!/docs/screenshots/*\n/docs/screenshots/README.md\n"}},
        "Use the reviewed checkout without gallery payloads")
    require(set(step) == {"name", "run"} and step["run"] == "python -IB tests/hyperv_local.py",
            "No input path, build flags or artifact operations")


def selection(n):
    env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "blastoinc/os",
           "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_JOB": "probe",
           "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows",
           "RUNNER_ARCH": "X64", "GITHUB_SHA": "8" * 40, "BLASTO_WINDOWS_CHECK": "probe"}
    if n >= 49:
        env["BLASTO_WINDOWS_CHECK"] = ("core", "", "windows-kit", "desktop")[n - 49]
        return host.context(env)
    env.update(({}, {"GITHUB_REPOSITORY": "fork/os"}, {"GITHUB_EVENT_NAME": "push"},
                {"GITHUB_JOB": "recipient"}, {"GITHUB_REF_TYPE": "tag"},
                {"GITHUB_REF": "refs/heads/work"}, {"RUNNER_ENVIRONMENT": "self-hosted"},
                {"RUNNER_OS": "Linux"}, {"RUNNER_ARCH": "ARM64"}, {"GITHUB_SHA": "5" * 39})[n - 1])
    host.context(env)


def layer(n):
    def pin(data):
        return len(data), hashlib.sha256(data).hexdigest()

    raw = b"example"
    data = gzip.compress(raw, mtime=0)
    reply = io.BytesIO({14: data[:-1], 15: data + b"x", 16: b"X" + data[1:]}.get(n, data))
    reply.status = 404 if n == 12 else 200
    reply.url = host.URL + ("/custom" if n == 13 else "")
    wanted = {17: raw[:-1], 18: raw + b"x", 19: b"E" + raw[1:]}.get(n, raw)
    require(host.unpack(reply, pin(data), pin(wanted)) == raw, "Verified layer")


def lifecycle(n):
    entries, calls = [], []
    if n == 21:
        entries.append(("Existing", Path("other"), 1))

    def download(target):
        calls.append("fetch")
        if n == 22:
            raise ValueError("Fetch failed")

    def wsl(args, source=None, timeout=180):
        if args[0] == "--import":
            calls.append("import")
            name, location = args[1], Path(args[2])
            assert name.startswith("BlastoProbe-") and args[4:] == ["--version", "2"]
            assert location == base / "temporary" and location.is_dir()
            assert Path(args[3]) == base / "debian.tar"
            if n == 23:
                raise ValueError("Import refused")
            version = {43: 1, 44: None}.get(n, 2)
            entries.append(("Other" if n == 25 else name, Path("other") if n == 26 else location, version))
            if n == 24:
                raise ValueError("Incomplete import")
        elif args[0] == "--unregister":
            calls.append("remove")
            assert args[1:] == [entries[0][0]] and n not in {21, 25, 26, 34}
            if n == 32:
                raise ValueError("Unregister failed")
            if n != 33:
                entries.clear()
        else:
            assert n not in (43, 44)
            assert args[:3] == ["--distribution", entries[0][0], "--user"]
            assert args[4:7] == ["--exec", "/usr/bin/env", "-i"]
            if args[3] == "root":
                calls.append("apt")
                assert source == host.PACKAGES and args[-2:] == ["/bin/sh", "-s"]
                if n == 27:
                    raise ValueError("Package failure")
            else:
                calls.append("guest")
                assert args[3] == "probe" and args[7:9] == ["-C", "/home/probe"]
                assert args[-5:] == ["HOME=/home/probe", "USER=probe", "/usr/bin/python3", "-IB", "-"]
                assert b"useradd --user-group --create-home --shell /bin/bash probe\n" in host.PACKAGES
                assert source == host.PROBE.read_bytes()
                if n == 28:
                    raise ValueError("Guest failed")
                if n == 34:
                    entries[0] = ("Other", entries[0][1], 2)
                lines = [b"ARM program passed.", b"QEMU monitor passed."]
                return b"\r\n".join({29: lines[:1], 30: lines[::-1], 31: lines + [b"x"]}.get(n, lines))
        return b""

    def build(name, commit, profile):
        assert profile == ("desktop" if n in (61, 62, 63, 65) else "core")
        assert entries == [(name, base / "temporary", 2)] and commit == "8" * 40
        assert calls == ["fetch", "import", "apt", "guest"]
        calls.append("build")
        if n == 54:
            raise ValueError("Build failed")
        return count, "c" * 64

    class Guest:
        @staticmethod
        def save(name, count, checksum):
            assert name == entries[0][0] and (count, checksum) == (count, "c" * 64)
            calls.append("save")
            if n == 56:
                raise ValueError("Copy failed")

    with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), \
            patch.object(host, "build_image", build), \
            patch.object(host, "registered", side_effect=lambda: list(entries)), \
            patch.object(host, "download", download), patch.object(host, "wsl", wsl):
        base = Path(folder)
        try:
            choice = "core" if n in (53, 54) else "probe"
            if 55 <= n <= 57:
                choice = "core-live"
            if n in (59, 60):
                choice = "core-install"
            if n == 61:
                choice = "desktop-live"
            if n == 62:
                choice = "desktop-input"
            if n == 63:
                choice = "desktop-install"
            if n == 64:
                choice = "core-link"
            if n == 65:
                choice = "desktop-session"
            if n == 66:
                choice = "core-services"
            if n == 67:
                choice = "core-reservation"
            if n == 68:
                choice = "core-app"
            if n == 69:
                choice = "core-import"
            count = 795664384 if n in (61, 62, 63, 65) else 390309888
            guest = Guest() if n in (55, 56, 58, 59, 61, 62, 63, 64, 65, 66, 67, 68, 69) else None
            host.trial(base, choice, "8" * 40, guest)
        finally:
            if n in (21, 57, 58, 60):
                assert not calls
            elif n in {22, 23, 25, 26, 34}:
                assert "remove" not in calls
            else:
                assert calls.count("remove") == 1
            if n not in {21, 25, 26, 32, 33, 34}:
                assert not entries
        extra = {53: ["build"], 55: ["build", "save"], 59: ["build", "save"], 61: ["build", "save"],
                 62: ["build", "save"], 63: ["build", "save"], 64: ["build", "save"],
                 65: ["build", "save"], 66: ["build", "save"], 67: ["build", "save"], 68: ["build", "save"],
                 69: ["build", "save"]}.get(n, [])
        assert calls == ["fetch", "import", "apt", "guest"] + extra + ["remove"]


def socket_check(n):
    replies = [{} if n == 36 else {"QMP": {}}, {"return": {}},
               {"return": {"enabled": n == 37}}, {"return": {"running": n != 38}},
               {"return": [0] if n == 39 else [0, 1]}, {"return": {}}]
    if n in (40, 41):
        replies[2:2] = [{"event": "RESUME"}] * (1 if n == 40 else 16)
    if n == 42:
        replies.pop()
    data = io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in replies))
    commands = []

    class Stream:
        readline = data.readline
        flush = data.flush

        def write(self, payload):
            commands.append(json.loads(payload)["execute"])

    probe.monitor(Stream())
    assert commands == ["qmp_capabilities", "query-kvm", "query-status", "query-cpus-fast", "quit"]


def tools(n):
    ran = []

    def arm(directory, errors):
        ran.append("arm")
        if n == 1:
            errors.write(b"private-path: Permission denied")
            raise subprocess.CalledProcessError(-11, "arm")
        if n == 2:
            raise FileNotFoundError(2, "private-path")
        if n == 3:
            raise subprocess.TimeoutExpired("private-path", 12)
        if n == 4:
            raise subprocess.CalledProcessError(1, "assemble")

    def system(directory, errors):
        ran.append("system")
        if n == 4:
            errors.write(b"private-path: Function not implemented")
            raise OSError(38, "private-path")
        if n == 5:
            raise ValueError("private-path")
        if n == 6:
            raise TimeoutError("private-path")

    out, err = io.StringIO(), io.StringIO()
    with patch.object(probe, "arm", arm), patch.object(probe, "system", system), \
            patch.object(probe.os, "geteuid", return_value=1000), \
            redirect_stdout(out), redirect_stderr(err):
        status = probe.main()
    assert ran == ["arm", "system"] and status in (0, 1)
    if n == 0:
        assert out.getvalue().encode().splitlines() == host.REPLIES and not err.getvalue()
    else:
        failures = {
            1: ["arm exit -11 denied"], 2: ["arm errno 2 other"], 3: ["arm timeout 0 other"],
            4: ["assemble exit 1 other", "system errno 38 unsupported"],
            5: ["system response 0 other"], 6: ["system timeout 0 other"]}
        assert err.getvalue().splitlines() == ["probe " + item for item in failures[n]]
        assert out.getvalue().encode().splitlines() == (
            [] if n == 4 else host.REPLIES[1:] if n < 4 else host.REPLIES[:1])
    require(status == 0, "Probe failed")


def diagnostics(n):
    good = b"probe arm exit -11 denied"
    lines = [good, b"probe check exit 1 invalid", b"probe system errno 38 unsupported",
             b"probe system timeout 0 other", b"probe arm exit 1 private-path",
             b"probe arm exit 1234 denied", b"probe private-path exit 0 invalid",
             b"probe arm error 0 other", good + b" ::warning::private",
             b"::error::" + good, b"\xff" + good, good + b"\x1b", b"private-path\n" * 8 + good,
             good, good]
    args = ["--distribution", "test", "/usr/bin/python3", "-IB", "-"]
    data = b"private-path" if n == 13 else host.PROBE.read_bytes()
    if n == 14:
        args = ["--import", "test"]
    reply = subprocess.CompletedProcess(args, 1, b"private-path\r\n", lines[n])
    stream = io.StringIO()
    with patch.dict(host.os.environ, {"SystemRoot": "root", "LOCALAPPDATA": "profile"}), \
            patch.object(host.subprocess, "run", return_value=reply), redirect_stdout(stream):
        try:
            host.wsl(args, data)
        except ValueError as exc:
            assert str(exc) == "WSL exited with status 1"
        else:
            raise AssertionError("Failed command was accepted")
    result = stream.getvalue()
    if result:
        assert result.encode() == b"Failed " + lines[n] + b"\n"
    require(bool(result), "Omit unrecognized diagnostics")


def command(n):
    with patch.object(probe.subprocess, "run", return_value=subprocess.CompletedProcess([], n, b"", b"")):
        try:
            probe.execute("arm", ["qemu-aarch64", "./test"], Path("/tmp"), io.BytesIO(), expected=42)
        except subprocess.CalledProcessError as exc:
            assert exc.returncode == n and exc.cmd == "arm"
            raise ValueError("Unexpected guest exit") from None


def probe_case(scenario):
    try:
        if scenario <= 6:
            tools(scenario)
        elif scenario <= 21:
            diagnostics(scenario - 7)
        elif scenario <= 24:
            command((42, 0, -11)[scenario - 22])
        elif scenario == 25:
            with patch.object(probe.os, "geteuid", return_value=0), \
                    patch.object(probe, "check", side_effect=AssertionError("Started as root")):
                probe.main()
        else:
            stream = io.StringIO()
            with redirect_stdout(stream):
                host.probe_diagnostics(host.REPLIES[scenario - 26] + b"\nprivate-path", b"")
            assert stream.getvalue().encode() == b"Completed " + host.REPLIES[scenario - 26] + b"\n"
    except ValueError:
        return 0
    return 1


def registration(n):
    """Read a synthetic Windows registration using the actual parser."""
    from contextlib import nullcontext
    from types import SimpleNamespace
    import sys

    def value(key, field):
        assert key == "guid"
        if field == "DistributionName":
            return "Probe", 1
        if field == "BasePath":
            return r"\\?\C:\Probe", 1
        assert field == "Version"
        if n == 48:
            raise FileNotFoundError()
        return (1 if n == 46 else 2), (1 if n == 47 else 4)

    api = SimpleNamespace(HKEY_CURRENT_USER=object(), REG_DWORD=4,
                          OpenKey=lambda parent, key: nullcontext(key),
                          QueryInfoKey=lambda key: (1, 0, 0),
                          EnumKey=lambda key, index: "guid", QueryValueEx=value)
    with patch.dict(sys.modules, {"winreg": api}):
        records = host.registered()
    assert len(records) == 1 and records[0][:2] == ("Probe", Path(r"C:\Probe"))
    require(records[0][2] == 2, "Only WSL 2")


def measure(scenario):
    try:
        if scenario == 0:
            workflow()
        elif scenario <= 10 or 49 <= scenario <= 52:
            selection(scenario)
        elif scenario <= 19:
            layer(scenario)
        elif scenario <= 34 or scenario >= 55 or scenario in (43, 44, 53, 54):
            lifecycle(scenario)
        elif 45 <= scenario <= 48:
            registration(scenario)
        else:
            socket_check(scenario)
    except ValueError:
        return 0
    return 1
