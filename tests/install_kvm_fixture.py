"""Exercise the offline KVM installer path without touching a host disk or KVM device."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import install_kvm
import kvm_fixture
import live_kvm

VM = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))
PHASES = ["install", "installed", "unchanged", "recover", "restored"]


def launch(arch, root, case, *, desktop=False):
    profile = "desktop" if desktop else "core"
    if case == 2:
        profile = "core" if desktop else "desktop"
    (root / "vars.fd").touch()
    options = {3: dict(network=["-netdev", "user,id=test"]), 4: dict(swap=True),
               5: dict(kernel_media=True), 6: dict(docker_media=True), 7: dict(controller="nvme"),
               8: dict(product_server=object()), 9: dict(restore_disk=object()), 10: dict(windows=True),
               11: dict(usb=True), 12: dict(desktop_disk=True), 15: dict(network=None),
               56: dict(reduced=True)}
    args = dict(network=["-nic", "none"], kvm=not desktop and case != 14,
                desktop_kvm=desktop and case != 14)
    args.update(options.get(case, {}))
    with (root / "vars.fd").open("rb") as sock, patch("subprocess.Popen") as proc, patch.dict(os.environ), \
            patch.object(live_kvm, "preflight", side_effect=PermissionError if case == 13 else None) as guard:
        try:
            VM["launch"](arch, profile, root, case not in (1, 56), sock, **args)
        except (PermissionError, ValueError):
            proc.assert_not_called()
            if case == 13:
                guard.assert_called_once_with(arch)
            if case == 56:
                guard.assert_not_called()
            return 0
    cmd = proc.call_args.args[0]

    def option(flag):
        return [cmd[i+1] for i, key in enumerate(cmd) if key == flag]

    assert option("-smp") == ["2"] and option("-nic") == ["none"] and "-netdev" not in cmd
    assert "-nodefaults" in cmd and all("/dev/" not in arg for arg in cmd)
    drives = [v for v in option("-drive") if not v.startswith("if=pflash,")]
    assert drives[0] == f"if=none,id=target,format=qcow2,file={root / 'test.qcow2'}"
    assert any("serial=BLASTO-TARGET" in v for v in option("-device"))
    assert len(drives) == (1 if case == 1 else 2)
    if case != 1:
        assert drives[1].startswith("if=none,id=cd,format=raw,readonly=on,media=cdrom,file=")
        subdir = f"desktop-{arch}" if desktop else arch
        assert drives[1].endswith(f"/{subdir}/blasto-{profile}-{arch}.iso")
    if desktop:
        assert "virtio-gpu-pci" in cmd and option("-m") == ["2560"]
    if case == 14:
        guard.assert_not_called()
        assert option("-cpu") == ["max"] and option("-accel") == ["tcg,thread=single"]
        return 2
    guard.assert_called_once_with(arch)
    assert option("-cpu") == ["host"] and option("-accel") == ["kvm"]
    return 1


def request(arch, root, case):
    options = [
        dict(profile="desktop"), dict(phase="repair"), dict(password=None), dict(fresh=False),
        dict(network="internet"), dict(controller="nvme"), dict(gui=True), dict(apps=True),
        dict(apt=True), dict(kernel=True), dict(docker=True), dict(engine=True),
        dict(mirror=object()), dict(efi=True), dict(link="test"), dict(download_test=object()),
        dict(debian_upgrade=True), dict(unlock=b"fixture"), dict(usb=True), dict(common_apps=True),
    ]
    args = dict(profile="core", phase="installed", password=b"fixture", kvm=True)
    args.update(options[case])
    with patch("socket.socketpair", side_effect=AssertionError("Unexpected guest launch")):
        try:
            VM["run"](arch, folder=root, timeout=1, **args)
        except ValueError:
            assert not list(root.iterdir())
            return 0
    return 1


def trial(arch, root, case, *, desktop=False, nested=False):
    edition = "desktop" if desktop else "core"
    (root / "tests").mkdir()
    subdir = f"desktop-{arch}" if desktop else arch
    image = root / "out" / subdir / f"blasto-{edition}-{arch}.iso"
    image.parent.mkdir(parents=True)

    def media(data):
        image.write_bytes(data)
        image.with_suffix(".iso.sha256").write_text(sha256(data).hexdigest() + "  " + image.name + "\n")

    media(b"original")
    if case == 2:
        image.write_bytes(b"invalid")
    attempts, commands = [], []

    def command(argv, *, check):
        assert check and argv[:2] in (["qemu-img", "create"], ["qemu-img", "check"])
        commands.append(argv)
        if (case == 3 and len(commands) == 1) or (case == 9 and len(commands) == 2):
            raise subprocess.CalledProcessError(1, argv)

    def guest(target, profile, folder, phase, timeout, **options):
        assert (target, profile) == (arch, edition) and timeout > 0
        if nested and phase == "installed":
            assert options == {"password": options["password"], "network": "internet", "nested": "packages"}
        else:
            if nested and phase == "unchanged":
                assert options.pop("nested") == sha256(b"original").hexdigest()
            if desktop:
                assert options.pop("gui") is (phase == "install")
                assert options.pop("desktop_iso") is (phase == "recover")
            choice = "desktop_kvm" if desktop else "kvm"
            assert options[choice] is True and set(options) == {"password", choice}
        assert re.fullmatch(b"[a-f0-9]{32}", options["password"])
        assert folder.is_dir() and folder.stat().st_mode & 0o077 == 0 and folder.name.startswith("blasto-kvm-")
        if attempts:
            assert options["password"] == attempts[0][2]["password"] and folder == attempts[0][1]
        attempts.append((phase, folder, options))
        if case == 3 + len(attempts):
            raise RuntimeError("Stopped guest")
        if (case == 10 and phase == "restored") or (case == 12 and phase == "installed"):
            media(b"replacement")
        if case == 11 and phase == "restored":
            image.write_bytes(b"mismatch")

    capture = StringIO()
    with patch.object(install_kvm, "TESTS", root / "tests"), patch("subprocess.run", command), \
            patch.object(live_kvm, "preflight", side_effect=PermissionError if case == 1 else None) as guard, \
            patch("runpy.run_path", return_value={"run": guest}), redirect_stdout(capture):
        try:
            install_kvm.exercise(arch, desktop=desktop, nested=nested)
            passed = True
        except (PermissionError, ValueError, RuntimeError, subprocess.CalledProcessError):
            passed = False
    guard.assert_called_once_with(arch)
    assert ("offline KVM installation and recovery passed" in capture.getvalue()) == (passed and not nested)
    assert ("two nested KVM Desktop boots and outer recovery passed" in capture.getvalue()) == (passed and nested)
    count = max(0, min(case - 3, 5)) if 1 <= case <= 8 else 5
    if case == 12:
        count = 2
    assert [p for p, _, _ in attempts] == PHASES[:count]
    if case in (1, 2):
        assert not commands
    elif 3 <= case <= 8 or case == 12 or (desktop and case >= 10):
        assert len(commands) == 1
    else:
        assert len(commands) == 2
    if commands:
        disk = commands[0][-2]
        assert not disk.parent.exists() and commands[0] == ["qemu-img", "create", "-q", "-f", "qcow2", disk, "8G" if desktop else "4G"]
        if attempts:
            assert disk == attempts[0][1] / "test.qcow2"
        if len(commands) == 2:
            assert commands[1] == ["qemu-img", "check", "-q", "-f", "qcow2", disk]
    return int(passed)


def monitor(arch, root, case):
    # Exercise the actual disk-boot branch, including query-kvm and its failure path.
    run = VM["run"]
    reply = [{"return": {"present": True, "enabled": True}},
             {"return": {"present": True, "enabled": False}}, {"return": {"enabled": True}},
             {"error": {"class": "CommandNotFound"}}][case]
    console = Mock()
    channels = []
    capture = StringIO()

    def start(target, profile, folder, live, channel, **options):
        assert (target, profile, folder, live) == (arch, "core", root, False)
        assert options["kvm"] is True and options["network"] == ["-nic", "none"]
        channels.append(channel.dup())
        for message in ({"QMP": {}}, {"return": {}}, reply, {"return": {}}):
            channel.sendall(json.dumps(message).encode() + b"\n")
        channel.shutdown(socket.SHUT_WR)
        proc = Mock()
        proc.wait.return_value = proc.poll.return_value = 0
        return proc

    with patch.dict(run.__globals__, launch=start, Serial=Mock(return_value=console),
                    sign_in=Mock(), authenticate=Mock()), redirect_stdout(capture):
        try:
            run(arch, "core", root, "unchanged", 1, password=b"fixture", kvm=True)
            passed = True
        except RuntimeError:
            passed = False
    assert ("verified active KVM via QMP" in capture.getvalue()) == passed
    commands = [call.args[0] for call in console.send.call_args_list]
    assert any(all(v in cmd for v in [b"/sys/class/net", b"/sys/firmware/efi", b"virtio-BLASTO-TARGET",
                                       arch.encode(), b"ISOLATED"]) for cmd in commands)
    console.wait.assert_any_call(b"BLASTO_ISOLATED_OK")
    assert any(b"after-snapshot" in cmd and b"changed" in cmd for cmd in commands)
    with channels[0] as sock, sock.makefile("rb") as stream:
        sock.settimeout(2)
        actual = [json.loads(line)["execute"] for line in stream]
    assert actual == ["qmp_capabilities", "query-kvm"] + (["system_powerdown"] if passed else [])
    return int(passed)


def measure(arch, case):
    if case in (52, 53):
        return kvm_fixture.manual(arch, case - 52 + 11)
    if case in (54, 55):
        return kvm_fixture.hosted(arch, case - 54 + 16)
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if case < 16 or case == 56:
            return launch(arch, root, case)
        if case < 36:
            return request(arch, root, case - 16)
        if case < 48:
            return trial(arch, root, case - 36)
        return monitor(arch, root, case - 48)
