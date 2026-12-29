"""Use temporary machine IDs, local files and simulated boot replies only."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
import re
import runpy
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
            identity.Trial(arch, profile, ["qcow2"]).compare(None, image, size, "qcow2", 500, exercise)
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
    selected = {38: [], 45: [], 46: formats + ["qcow2"], 47: formats + ["raw"]}.get(case, formats)
    profile = "desktop" if case == 43 else "core"
    (root / "out").mkdir()
    vm = {"run": Mock()}
    def conversion(command, *, check):
        assert check
        if command[0] == "qemu-img":
            assert command[1:5] == ["create", "-q", "-f", "qcow2"] and command[5].name == "test.qcow2"
            return
        assert command[0].name == "export-vm" and command[2:4] == [arch, profile]
        exports = command[0].parent.parent / "out/exports"
        exports.mkdir(exist_ok=True)
        (exports / f"blasto-{profile}-{arch}.{command[-1]}").touch(exist_ok=False)

    with (patch.object(export_boot, "ROOT", root), patch.object(export_boot, "formats", return_value=selected),
          patch.object(export_boot.install_usb, "media", side_effect=["one", "two" if case in (41, 49) else "one"]),
          patch.object(export_boot.runpy, "run_path", return_value=vm),
          patch.object(export_boot.shutil, "copy2", side_effect=lambda p, dst: dst / p.name),
          patch.object(export_boot.subprocess, "run", side_effect=conversion) as process,
          patch.object(export_boot, "digest", side_effect=["a", "b" if case in (40, 48) else "a", "a", "a", "a"]),
          patch.object(export_boot, "exercise") as exercise, patch.object(identity.Trial, "compare", autospec=True) as compare,
          redirect_stdout(StringIO())):
        try:
            export_boot.test_exports(arch, profile, 150, check_identity=case in (37, 38, 40, 41, 44),
                                     check_all_identities=case >= 42)
        except ValueError:
            if case in (38, 44, 45, 46, 47):
                process.assert_not_called()
                vm["run"].assert_not_called()
            elif case in (40, 41, 48):
                compare.assert_called_once()
            elif case == 49:
                assert compare.call_count == len(formats)
            return 0
        assert vm["run"].call_count == 1 and vm["run"].call_args.args[3] == "install"
        if case == 39:
            compare.assert_not_called()
            assert [call.args[1] for call in exercise.call_args_list] == selected
        else:
            exercise.assert_not_called()
            requested = selected if case >= 42 else ["qcow2"]
            assert compare.call_count == len(requested) and process.call_count == len(requested) + 1
            trial = compare.call_args.args[0]
            assert (trial.arch, trial.profile) == (arch, profile)
            for fmt, call in zip(requested, compare.call_args_list, strict=True):
                size = 8 if profile == "desktop" else 4
                assert call.args[:2] == (trial, vm)
                assert call.args[2].name == f"blasto-{profile}-{arch}.{fmt}"
                assert call.args[3:] == (size << 30, fmt, 150, exercise)
        return 1


def across_formats(root, case):
    # These are x86 product layouts, with fake responses on either test host.
    # The selector cases above exercise the actual plan of each target CPU.
    formats = ["qcow2", "vmdk", "vhdx", "vdi"]
    if case == 63:
        formats.reverse()
    replies = [f"{i + 1:064x}".encode() for i in range(8) for _ in range(2)]
    if case in (51, 52, 53, 54):
        offset, first = {51: (4, 0), 52: (10, 6), 53: (14, 0), 54: (14, 12)}[case]
        replies[offset:offset + 2] = [replies[first]] * 2
    if case == 57:
        replies[11] = replies[0]
    if case == 58:
        replies[7] = None

    challenge, output, calls = "d" * 32, StringIO(), []
    def exercise(path, fmt, size, session):
        assert path.name == f"disk.{fmt}" and size == 4 << 30
        calls.append(fmt)
        for phase in ("installed", "unchanged"):
            session(root / str(len(calls)), phase)

    with (patch.object(identity, "boot", side_effect=replies) as boot,
          patch.object(identity.secrets, "token_hex", return_value=challenge) as token, redirect_stdout(output)):
        try:
            cpu = "arm64" if case == 60 else "amd64"
            selected = {59: ["qcow2"], 61: formats[:-1]}.get(case, formats)
            profile = "other" if case == 62 else "core"
            trial = identity.Trial(cpu, profile, selected, all_formats=case != 59)
            for fmt in formats:
                if case == 56 and fmt == "vmdk":
                    fmt = "qcow2"
                suffix = "vdi" if case == 55 else fmt
                trial.compare(None, root / f"disk.{suffix}", 4 << 30, fmt, 150, exercise)
        except ValueError as exc:
            if case in (55, 60, 61, 62):
                boot.assert_not_called()
            if case in (56, 59):
                assert len(calls) == 2
            assert all(not v or v.decode() not in str(exc) + output.getvalue() for v in replies)
            assert challenge not in str(exc) + output.getvalue()
            return 0
        token.assert_called_once_with(16)
    assert calls == [fmt for fmt in formats for _ in range(2)] and boot.call_count == 16
    for i, call in enumerate(boot.call_args_list):
        assert call.args[:5] == (None, "amd64", "core", root / str(i // 2 + 1), 150)
        copy = ("one", "two")[(i // 2) % 2]
        assert call.args[-1] == identity.check_command(challenge, copy, ("installed", "unchanged")[i % 2])
    assert all(v.decode() not in output.getvalue() for v in replies)
    assert challenge not in output.getvalue()
    return 1


def shutdown(arch, case):
    with tempfile.TemporaryDirectory() as tmp:
        return copy_reply(arch, Path(tmp).resolve(), case)


def copy_reply(arch, root, case):
    """Pass buffered and new bytes through the real copy test and serial reader."""
    from desktop_poweroff_fixture import REASON, STOP, WARNING

    vm = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))
    profile = "core" if case in (0, 5) else "desktop"
    before, after = {
        0: (b"", STOP),
        1: (b"", STOP),
        2: (STOP + WARNING, b""),
        3: (STOP + WARNING[:27], WARNING[27:]),
        4: (b"", STOP + WARNING),
        5: (b"", STOP + WARNING),
        6: (b"", STOP + b"WARNING: CPU: 0 unrelated\n"),
        7: (WARNING, STOP),
        8: (b"", STOP),
        9: (STOP[:22], STOP[22:] + WARNING),
    }[case]
    reply = b"3" * 64
    read, write = os.pipe()
    with os.fdopen(read, "rb") as source, os.fdopen(write, "wb", buffering=0) as serial:
        proc = Mock(stdin=BytesIO(), stdout=source)
        proc.poll.return_value = proc.wait.return_value = 1 if case == 8 else 0
        vm["launch"] = Mock(return_value=proc)
        serial.write(b"BLASTO_CONSOLE_READY\nBLASTO_PRIVATE_READY\nBLASTO_DISK_READY\n")
        if profile == "desktop":
            serial.write(b"BLASTO_PANEL_OK\n")
        serial.write(b"BLASTO_COPY_OK " + reply + b"\r\n" + before)

        def poweroff(parent, password, keyboard):
            assert keyboard is (proc.stdin if profile == "desktop" else None)
            serial.write(after)
            serial.close()

        vm["poweroff"] = poweroff
        try:
            observed = identity.boot(vm, arch, profile, root, 5, b"test")
        except RuntimeError as error:
            if str(error) == (REASON if case != 8 else "Copy did not shut down cleanly"):
                return 0
            raise
        assert observed == reply and proc.stdin.closed and source.closed
        return 1


def measure(arch, case):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        if case < 14:
            return lifecycle(arch, folder, case)
        if case < 37:
            return command(folder, case)
        if case < 50:
            return selector(arch, folder, case)
        return across_formats(folder, case)
