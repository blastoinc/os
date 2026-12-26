"""Exercise the opt-in Desktop-in-Desktop trial without a network or real KVM device."""
import base64
from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import desktop_kvm_fixture
import install_kvm_fixture as core
import kvm_fixture
import live_kvm
import nested_kvm

ISO = "b" * 64


def request(arch, case):
    online = case < 6
    args = dict(stage="packages" if online else ISO, arch=arch, profile="desktop", owner=True, fresh=True,
                other=False, phase="installed" if online else "unchanged",
                network="internet" if online else "offline", accelerated=not online)
    changes = [{}, dict(phase="unchanged"), dict(network="offline"), dict(accelerated=True), dict(fresh=False),
               dict(profile="core"), {}, dict(phase="installed"), dict(phase="recover"), dict(network="internet"),
               dict(accelerated=False), dict(owner=False), dict(other=True), dict(arch="other"), dict(stage=ISO[:-1]),
               dict(stage=ISO + "0"), dict(stage="z" * 64), dict(stage=ISO + "\n"), dict(stage=True)]
    try:
        nested_kvm.validate(**(args | changes[case]))
    except ValueError:
        return 0
    return 1


def launch(arch, root, case):
    (root / "vars.fd").touch()
    changes = [{}, dict(live=True), dict(network=["-netdev", "user,id=n1"]), dict(desktop_kvm=False),
               dict(profile="core"), dict(usb=True), dict(controller="nvme"), dict(windows=True)]
    args = dict(arch=arch, profile="desktop", folder=root, live=False, desktop_kvm=True, nested_boot=True,
                network=["-nic", "none"])
    with patch("subprocess.Popen") as proc, patch.object(live_kvm, "preflight") as guard, \
            (root / "vars.fd").open("rb") as sock:
        try:
            core.VM["launch"](channel=sock, **(args | changes[case]))
        except ValueError:
            proc.assert_not_called()
            return 0
    guard.assert_called_once_with(arch)
    cmd = proc.call_args.args[0]

    def values(option):
        return [cmd[i+1] for i, word in enumerate(cmd) if word == option]

    assert values("-cpu") == ["host"] and values("-accel") == ["kvm"] and values("-m") == ["4096"]
    assert values("-nic") == ["none"] and "-netdev" not in cmd and "-nodefaults" in cmd
    disks = [v for v in values("-drive") if not v.startswith("if=pflash,")]
    assert len(disks) == 2 and disks[0] == f"if=none,id=target,format=qcow2,file={root / 'test.qcow2'}"
    assert disks[1].startswith("if=none,id=cd,format=raw,readonly=on,media=cdrom,file=")
    assert disks[1].endswith(f"/out/desktop-{arch}/blasto-desktop-{arch}.iso")
    ordered = [v for v in values("-device") if "bootindex" in v]
    assert len(ordered) == 2 and ordered[0].endswith("serial=BLASTO-TARGET,bootindex=2")
    assert "drive=cd," in ordered[1] and ordered[1].endswith("bootindex=3")
    return 1


def transfer(arch, case):
    console, output = Mock(), StringIO()
    stage = {0: "packages", 6: ISO + ";other"}.get(case, ISO)
    events = ["MEDIA", "OWNER", "FIRST", "SECOND", "COMPLETE"]
    if case in (2, 3, 4, 5):
        events[case - 1] = ["ERROR", "DEVICE", "SESSION", "UNEXPECTED"][case - 2]
    if case == 7:
        events[3] = "FIRST"
    if case == 8:
        events[0] = "OWNER"

    def reply(pattern):
        if stage == "packages":
            assert pattern == b"BLASTO_NEST_PACKAGES_OK"
            return
        event = events.pop(0)
        elapsed = {"FIRST": " 13.7", "SECOND": " 0.0" if case == 9 else " 16.2"}.get(event, "")
        line = "BLASTO_NEST_" + event + elapsed + "\r\n"
        return re.search(pattern, line.encode())

    console.wait.side_effect = reply
    with redirect_stdout(output):
        try:
            nested_kvm.check(console, arch, stage, b" || echo FAILED")
        except (RuntimeError, ValueError) as exc:
            if case in (2, 3, 4, 5):
                assert ("guest command", "inner KVM", "inner session", "unexpected response")[case-2] in str(exc)
            assert "UNEXPECTED" not in str(exc) and "UNEXPECTED" not in output.getvalue() and "COMPLETE" not in output.getvalue()
            if case == 6:
                console.send.assert_not_called()
            return 0
    if stage != "packages":
        assert not events and "offline nested Desktop COMPLETE" in output.getvalue()
        assert "FIRST 13.7 seconds" in output.getvalue() and "SECOND 16.2 seconds" in output.getvalue()
    console.send.assert_called_once()
    start, *data, end = console.send.call_args.args[0].splitlines()
    assert end == b"BLASTONEST"
    assert start.endswith(b" || echo FAILED" if stage == "packages" else b"NEST ERROR")
    assert all(len(line) <= 76 for line in data)
    script = gzip.decompress(base64.b64decode(b"".join(data), validate=True))
    assert script == nested_kvm.payload(arch, stage)
    subprocess.run(["bash", "-n"], input=script, check=True, timeout=5)
    if stage == "packages":
        assert b"--simulate" in script and b"--no-remove" in script and b"setpriv" not in script
    else:
        assert ISO.encode() in start and b"--live-kvm" in script and b"--no-new-privs" in script
        assert b"apt-get" not in script and b"usermod" not in script
    return 1


def packages(arch, case):
    with TemporaryDirectory() as tmp:
        return package_plan(arch, Path(tmp).resolve(), case)


def package_plan(arch, root, case):
    """Run the actual guest shell with a temporary PATH and simulated device and APT responses."""
    if arch == "amd64":
        packages, emulator = "qemu-system-x86 ovmf", "qemu-system-x86_64"
    else:
        packages, emulator = "qemu-system-arm qemu-efi-aarch64", "qemu-system-aarch64"
    option = "--no-install-recommends --no-remove -o Acquire::Retries=2"
    simulate = f"-n apt-get --simulate {option} install {packages}"
    install = f"-n env DEBIAN_FRONTEND=noninteractive apt-get -q -y {option} install {packages}"
    check = "-n apt-get check"
    plan = "".join(f"Inst {package} (1 Debian:13/stable [{arch}])\n" for package in packages.split())
    if case == 1:
        plan += "Inst libfoo [1] (2 Debian:13/stable)\n"
    if case == 2:
        plan += "Remv libfoo [1]\n"
    if case == 4:
        plan = plan.split("\n")[1] + "\n"

    (root / "grep").symlink_to("/usr/bin/grep")
    (root / "mv").symlink_to("/usr/bin/mv")
    for name in ("startlxqt", "ready"):
        (root / name).touch(mode=0o700)
    # Redirect only the two absolute probe paths to this empty directory.
    script = nested_kvm.payload(arch, "packages").decode()
    script = script.replace("/usr/bin/startlxqt", "./startlxqt").replace("/usr/bin/$emulator", "./$emulator")
    stubs = r"""
id() { if [[ $1 == -un ]]; then echo blasto; else echo 1000; fi; }
systemd-detect-virt() { echo qemu; }
lsblk() { echo BLASTO-TARGET; }
findmnt() { echo 'btrfs /@root'; }
dpkg() {
    case "$*" in
        --print-architecture) echo "$CPU" ;;
        --audit)
            echo audit >> calls
            if [[ $TEST == 7 ]]; then echo 'partially installed'; fi
            if [[ $TEST == 8 ]]; then return 1; fi ;;
        *) return 99 ;;
    esac
}
sudo() {
    echo "$*" >> calls
    case "$*" in
        "$SIMULATE")
            printf '%s' "$PLAN"
            if [[ $TEST == 3 ]]; then return 100; fi ;;
        "$INSTALL")
            if [[ $TEST == 5 ]]; then return 100; fi
            mv ready "$EMULATOR" ;;
        "$CHECK") if [[ $TEST == 6 ]]; then return 100; fi ;;
        *) return 99 ;;
    esac
}
"""
    proc = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-s", "--", arch], input=stubs + script,
                          text=True, capture_output=True, cwd=root, timeout=5,
                          env=dict(PATH=str(root), CPU=arch, TEST=str(case), PLAN=plan, EMULATOR=emulator,
                                   SIMULATE=simulate, INSTALL=install, CHECK=check))
    calls = (root / "calls").read_text().splitlines()
    expected = [simulate, install, check, "audit"]
    if case in (1, 2, 3, 4):
        expected = [simulate]
    elif case == 5:
        expected = [simulate, install]
    elif case == 6:
        expected = [simulate, install, check]
    assert calls == expected, (arch, case, calls)
    if proc.returncode:
        assert not proc.stdout and not proc.stderr
        return 0
    assert proc.stdout == "BLASTO_NEST_PACKAGES_OK\n" and not proc.stderr
    return 1


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if case < 19:
            return request(arch, case)
        if case < 27:
            return launch(arch, root, case - 19)
        if case < 40:
            return core.trial(arch, root, case - 27, desktop=True, nested=True)
        if case < 49 or case == 63:
            return transfer(arch, 9 if case == 63 else case - 40)
        if case < 56:
            return desktop_kvm_fixture.manual(arch, root, case - 49, nested=True)
        return kvm_fixture.hosted(arch, (16, 17, 4, 6, 9, 13, 15)[case - 56], desktop=True, nested=True)
