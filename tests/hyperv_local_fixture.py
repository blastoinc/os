"""Exercise the one-job probe without importing a real distribution."""
from contextlib import redirect_stdout
import gzip
import hashlib
import io
import json
from pathlib import Path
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
            and doc["on"] == {"workflow_dispatch": ""} and list(doc["jobs"]) == ["probe"],
            "One manual read-only job")
    job = doc["jobs"]["probe"]
    require(set(job) == {"if", "runs-on", "timeout-minutes", "steps"} and job["runs-on"] == "windows-2022"
            and job["timeout-minutes"] == "28" and job["if"] == (
                "github.repository == 'blastoinc/os' && github.ref == 'refs/heads/main' && "
                "github.event_name == 'workflow_dispatch'"), "Hosted Windows on main")
    checkout, step = job["steps"]
    require(checkout == {
        "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "with": {"persist-credentials": "false", "sparse-checkout-cone-mode": "false",
                 "sparse-checkout": "/tests/hyperv_local.py\n/tests/hyperv_local_probe.py\n"}},
        "Only the two reviewed programs")
    require(set(step) == {"name", "run"} and step["run"] == "python -IB tests/hyperv_local.py",
            "No input path, build flags or artifact operations")


def selection(n):
    env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "blastoinc/os",
           "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_JOB": "probe",
           "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows",
           "RUNNER_ARCH": "X64", "GITHUB_SHA": "8" * 40}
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
        entries.append(("Existing", Path("other")))

    def download(target):
        calls.append("fetch")
        if n == 22:
            raise ValueError("Fetch failed")

    def wsl(args, source=None, timeout=180):
        if args[0] == "--import":
            calls.append("import")
            name, location = args[1], Path(args[2])
            assert name.startswith("BlastoProbe-") and args[4:] == ["--version", "1"]
            assert location == base / "temporary" and location.is_dir()
            assert Path(args[3]) == base / "debian.tar"
            if n == 23:
                raise ValueError("Import refused")
            entries.append(("Other" if n == 25 else name, Path("other") if n == 26 else location))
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
            assert args[:3] == ["--distribution", entries[0][0], "--user"]
            assert args[4:7] == ["--exec", "/usr/bin/env", "-i"]
            if args[3] == "root":
                calls.append("apt")
                assert source == host.PACKAGES and args[-2:] == ["/bin/sh", "-s"]
                if n == 27:
                    raise ValueError("Package failure")
            else:
                calls.append("guest")
                assert args[3] == "nobody" and args[-3:] == ["/usr/bin/python3", "-IB", "-"]
                assert source == host.PROBE.read_bytes()
                if n == 28:
                    raise ValueError("Guest failed")
                if n == 34:
                    entries[0] = ("Other", entries[0][1])
                lines = [b"ARM program passed.", b"QEMU monitor passed."]
                return b"\r\n".join({29: lines[:1], 30: lines[::-1], 31: lines + [b"x"]}.get(n, lines))
        return b""

    with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), \
            patch.object(host, "registered", side_effect=lambda: list(entries)), \
            patch.object(host, "download", download), patch.object(host, "wsl", wsl):
        base = Path(folder)
        try:
            host.trial(base)
        finally:
            if n == 21:
                assert not calls
            elif n in {22, 23, 25, 26, 34}:
                assert "remove" not in calls
            else:
                assert calls.count("remove") == 1
            if n not in {21, 25, 26, 32, 33, 34}:
                assert not entries
        assert calls == ["fetch", "import", "apt", "guest", "remove"]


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


def measure(scenario):
    try:
        if scenario == 0:
            workflow()
        elif scenario <= 10:
            selection(scenario)
        elif scenario <= 19:
            layer(scenario)
        elif scenario <= 34:
            lifecycle(scenario)
        else:
            socket_check(scenario)
    except ValueError:
        return 0
    return 1
