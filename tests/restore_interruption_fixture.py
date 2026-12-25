"""Measure stop, inspection and boot decisions without access to guest disks."""
from pathlib import Path
import re
import signal
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from recovery_fixture import checkpoints
import restore_interruption as restore
import restore_interruption_guest as guest

KEY = b"20261225T123456Z-0123456789ab"


def stop(case):
    stage = {0: "before", 1: "exchange", 2: "synced", 3: "before", 4: "exchange",
             5: "exchange", 6: "synced", 7: "before", 8: "synced", 9: "unknown"}.get(case, "before")
    inspect = 3 <= case <= 8 or case == 40
    label = b"CHECKED" if inspect else b"PAUSED"
    state = b"restored" if case in (1, 2, 5, 6, 7, 19) else b"original"
    line = b"BLASTO_RESTORE_" + label + b" " + stage.encode() + b" " + KEY + b" " + state + b"\r\n"
    if case == 10:
        line = line.replace(KEY, KEY[:-1] + b"c")
    elif case == 11:
        line = line.replace(b"before", b"synced")
    elif case == 12:
        line = line.replace(b"PAUSED", b"CHECKED")
    elif case == 13:
        line = b"prefix " + line
    elif case == 14:
        line = line.replace(b"original", b"original pending")
    elif case == 15:
        line = b""
    if case in (39, 40, 41):
        line = line.rstrip(b"\r\n") + b"\r" * (3 if case == 41 else 2) + b"\n"
    events = []

    class Guest:
        def poll(self):
            return 0 if case == 17 else None

        def kill(self):
            assert events == ["stopped"]
            events.append("killed")

        def wait(self, timeout):
            assert timeout > 0 and events == ["stopped", "killed"]
            return 0 if case == 18 else -signal.SIGKILL

    def wait(pattern):
        match = re.search(pattern, line)
        if not match:
            raise TimeoutError("Missing recovery evidence")
        return match

    def execute(command):
        assert command == {"execute": "stop"}
        if case == 16:
            raise RuntimeError("No acknowledgement")
        events.append("stopped")

    console = SimpleNamespace(wait=wait)
    try:
        if inspect:
            outcome = restore.evidence(console, KEY, stage, inspect=True)
            assert not events
        else:
            key = b"" if case == 20 else KEY
            outcome = restore.interrupt(console, key, stage, execute, Guest())
            assert events == ["stopped", "killed"]
    except (ValueError, TimeoutError, RuntimeError):
        if case != 18:
            assert "killed" not in events
        return 0
    return {"original": 1, "restored": 2}[outcome]


def attach(root, case):
    current = root / "test.qcow2"
    other = root / "offline.qcow2"
    current.touch()
    if case == 24:
        other.symlink_to(current)
    elif case == 25:
        other.hardlink_to(current)
    elif case != 23:
        other.touch()
    mode = "inspect" if case == 22 else "other" if case == 26 else "restore"
    try:
        args = restore.device(root, mode)
    except ValueError:
        return 0
    assert args[0] == "-drive" and args[2] == "-device"
    assert f"file={other}" in args[1] and "format=qcow2" in args[1]
    assert "serial=BLASTO-OFFLINE" in args[3] and len(args) == 4
    return 2 if "readonly=on" in args[1] else 1 if "readonly=off" in args[1] else 0


def inspect(root, case, arch):
    active = root / "@root"
    prior = root / ("@failed-" + ("bad" if case == 35 else KEY.decode()))
    snapshot = root / "snapshot"
    home = root / "@home/blasto"
    home.mkdir(parents=True)
    (home / "after-snapshot").write_text("gone" if case == 32 else "survived")
    for path in (active, prior, snapshot):
        (path / "var/tmp").mkdir(parents=True)
        (path / "boot").write_text(arch)
    if case == 33:
        (prior / "boot").write_text("changed")
    if case == 34:
        (root / "@failed-second").mkdir()
    marker = "var/tmp/blasto-after-snapshot"
    if case != 29:
        ((prior if case == 28 else active) / marker).write_text("wrong" if case == 31 else "changed")
    if case == 30:
        (prior / marker).write_text("changed")
    if case == 36:
        (snapshot / marker).write_text("changed")
    calls = []

    def verify(key):
        assert key == KEY.decode()
        calls.append("verify")
        return snapshot, {"kernel": "6.12", "files": {"boot": arch}}

    def property_get(*args):
        assert args[:4] == ("btrfs", "property", "get", "-ts") and args[-1] == "ro"
        return "ro=true" if case == 37 and args[-2] == prior else "ro=false"

    def boot(path, version):
        assert version == "6.12"
        calls.append(path)
        return {"boot": (path / "boot").read_text()}

    store = SimpleNamespace(offline=lambda: calls.append("offline"), verify=verify, top=root, root=active)
    with patch.object(checkpoints, "directory", return_value=SimpleNamespace(st_ino=0 if case == 38 else 256)), \
            patch.object(checkpoints, "run", side_effect=property_get), \
            patch.object(checkpoints, "boot_files", side_effect=boot):
        try:
            state = guest.roots(checkpoints, store, KEY.decode())
        except (ValueError, checkpoints.Refused):
            return 0
    assert calls == ["offline", "verify", active, prior]
    return {"original": 1, "restored": 2}[state]


def measure(arch, case):
    if case < 21 or case >= 39:
        return stop(case)
    with tempfile.TemporaryDirectory() as folder:
        if case < 27:
            return attach(Path(folder), case)
        return inspect(Path(folder), case, arch)
