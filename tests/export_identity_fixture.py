"""Use temporary machine IDs, local files and simulated boot replies only."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import re
import subprocess
import tempfile
from unittest.mock import Mock, patch

import export_boot
import export_identity as identity


def lifecycle(arch, root, case):
    profile = "desktop" if case == 1 else "core"
    first, second = b"a" * 64, b"b" * 64
    replies = [first, first, second, second]
    if case == 2:
        replies[2:] = [first, first]
    if case == 3:
        replies[1] = second
    if case == 4:
        replies[-1] = first
    if case in (8, 9, 10):
        replies[-1] = {8: None, 9: b"c" * 32, 10: b"?" * 64}[case]
    if case == 11:
        replies[-1] = RuntimeError("Simulated boot failure")
    runs = []
    image = root / "disk.qcow2"
    size = (8 if profile == "desktop" else 4) << 30

    def exercise(path, fmt, disk_size, boot):
        assert (path, fmt, disk_size) == (image, "qcow2", size)
        runs.append(fmt)
        phases = ["installed", "unchanged"]
        if case in (5, 6) and len(runs) == case - 4:
            phases.pop()
        if case == 7:
            phases.reverse()
        if case == 12:
            phases.append("installed")
        if case == 13:
            phases[-1] = "installed"
        for phase in phases:
            boot(root / str(len(runs)), phase)

    output = StringIO()
    challenge = "c" * 32
    with (patch.object(identity, "boot", side_effect=replies) as boot,
          patch.object(identity.secrets, "token_hex", return_value=challenge) as token, redirect_stdout(output)):
        try:
            identity.compare(None, image, size, arch, profile, 500, exercise)
        except (ValueError, RuntimeError) as exc:
            assert "independent QCOW2 identities verified" not in output.getvalue()
            assert not any(x.decode() in (str(exc) + output.getvalue()) for x in (first, second))
            return 0
        token.assert_called_once_with(16)
    assert len(runs) == 2 and boot.call_count == 4
    for i, call in enumerate(boot.call_args_list):
        assert call.args[:-1] == (None, arch, profile, root / str(i // 2 + 1), 500)
        expect = identity.check_command(challenge, ("one", "two")[i // 2], ("installed", "unchanged")[i % 2])
        assert call.args[-1] == expect
    assert not any(x in output.getvalue() for x in (first.decode(), second.decode(), challenge))
    return 1


def command(root, case):
    machine = root / "etc/machine-id"
    dbus = root / "var/lib/dbus/machine-id"
    marker = root / "home/blasto/.blasto-copy-test"
    for item in (machine, dbus, marker):
        item.parent.mkdir(parents=True)
    value = "abcd1234" * 4
    text = {18: "", 19: "0" * 32 + "\n", 20: value.upper() + "\n",
            21: value[1:] + "\n", 22: value + "a\n", 23: value, 24: "\n" + value}
    other = root / "other"
    other.write_text(value + "\n")
    if case == 25:
        machine.symlink_to(other)
    elif case != 17:
        machine.write_text(text.get(case, value + "\n"))
    if case == 26:
        dbus.write_text(value + "\n")
    elif case != 28:
        # Only readlink is used on this fixture, never the target.
        dbus.symlink_to("/wrong" if case == 27 else "/etc/machine-id")
    if case in (29, 31):
        marker.write_text("two\n")
    if case in (32, 33):
        if case == 32:
            other.write_text("one\n")
        marker.symlink_to(other if case == 32 else root / "missing")

    def run(challenge, copy, phase):
        probe = identity.check_command(challenge, copy, phase)
        script = subprocess.run(["bash", "--noprofile", "--norc", "-c", probe], cwd=root, capture_output=True,
                                env={"PATH": "/usr/bin:/bin"}, timeout=10)
        assert value.encode() not in script.stdout + script.stderr
        if script.returncode:
            assert not script.stdout
            return None
        match = re.fullmatch(rb"\nBLASTO_COPY_OK ([0-9a-f]{64})\n", script.stdout)
        assert not script.stderr and match
        return match.group(1)

    token = "a" * 32
    name = "two" if case == 15 else "one"
    phase = "unchanged" if case in (30, 31, 32) else "installed"
    try:
        reply = run("invalid" if case == 34 else token, "third" if case == 35 else name,
                    "recover" if case == 36 else phase)
    except ValueError:
        return 0
    if reply is None:
        return 0
    if case in (14, 15, 16):
        assert marker.read_text() == name + "\n"
        again = run("b" * 32 if case == 16 else token, name, "unchanged")
        return int(again is not None and (reply != again if case == 16 else reply == again))
    return 1


def selector(arch, root, case):
    formats = ["qcow2"] if arch == "arm64" else ["qcow2", "vmdk", "vhdx", "vdi"]
    selected = formats if case != 38 else []
    (root / "out").mkdir()
    vm = {"run": Mock()}
    def conversion(command, *, check):
        assert check
        if command[0] == "qemu-img":
            assert command[1:5] == ["create", "-q", "-f", "qcow2"] and command[5].name == "test.qcow2"
            return
        assert command[0].name == "export-vm" and command[2:4] == [arch, "core"]
        exports = command[0].parent.parent / "out/exports"
        exports.mkdir(exist_ok=True)
        (exports / f"blasto-core-{arch}.{command[-1]}").touch(exist_ok=False)

    with (patch.object(export_boot, "ROOT", root), patch.object(export_boot, "formats", return_value=selected),
          patch.object(export_boot.install_usb, "media", side_effect=["one", "two" if case == 41 else "one"]),
          patch.object(export_boot.runpy, "run_path", return_value=vm),
          patch.object(export_boot.shutil, "copy2", side_effect=lambda p, dst: dst / p.name),
          patch.object(export_boot.subprocess, "run", side_effect=conversion) as process,
          patch.object(export_boot, "digest", side_effect=["a", "b" if case == 40 else "a", "a", "a", "a"]),
          patch.object(export_boot, "exercise") as exercise, patch.object(identity, "compare") as compare,
          redirect_stdout(StringIO())):
        try:
            export_boot.test_exports(arch, "core", 150, check_identity=case != 39)
        except ValueError:
            if case == 38:
                process.assert_not_called()
            elif case in (40, 41):
                compare.assert_called_once()
            return 0
        assert vm["run"].call_count == 1 and vm["run"].call_args.args[3] == "install"
        if case == 39:
            compare.assert_not_called()
            assert [call.args[1] for call in exercise.call_args_list] == selected
        else:
            exercise.assert_not_called()
            compare.assert_called_once()
            assert compare.call_args.args[1].name == f"blasto-core-{arch}.qcow2"
            assert compare.call_args.args[2:] == (4 << 30, arch, "core", 150, exercise)
            assert process.call_count == 2
        return 1


def measure(arch, case):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        if case < 14:
            return lifecycle(arch, folder, case)
        if case < 37:
            return command(folder, case)
        return selector(arch, folder, case)
