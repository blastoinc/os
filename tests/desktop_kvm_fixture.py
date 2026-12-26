"""Exercise the isolated GTK installation and KVM checks with disposable test inputs."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import common_guest
import desktop_frame
import install_kvm_fixture as core
import kvm_fixture
import live_kvm


def refused(arch, root, case):
    overrides = [
        dict(profile="core"), dict(kvm=True), dict(phase="install"), dict(gui=True),
        dict(phase="recover"), dict(phase="repair"), dict(password=None), dict(fresh=False),
        dict(network="internet"), dict(controller="nvme"), dict(apps=True), dict(apt=True),
        dict(kernel=True), dict(docker=True), dict(engine=True), dict(mirror=object()),
        dict(efi=True), dict(link="test"), dict(download_test=object()), dict(debian_upgrade=True),
        dict(unlock=b"fixture"), dict(usb=True), dict(common_apps=True),
    ]
    options = dict(profile="desktop", phase="installed", password=b"fixture", desktop_kvm=True)
    options.update(overrides[case])
    with patch("socket.socketpair", side_effect=AssertionError("Unexpected guest launch")):
        try:
            core.VM["run"](arch, folder=root, timeout=1, **options)
        except ValueError:
            assert not list(root.iterdir())
            return 0
    return 1


def monitor(arch, root, phase, case):
    """Run the real monitor and poweroff branches, feeding them a simulated QMP socket."""
    run = core.VM["run"]
    response = [
        {"return": {"present": True, "enabled": True}},
        {"return": {"present": True, "enabled": False}},
        {"return": {"enabled": True}},
        {"return": {"present": True, "enabled": 1}},
        {"error": {"class": "CommandNotFound"}},
    ][case]
    channels = []
    checkpoint = b"20000101T000000Z-000000000000"
    if phase == "recover":
        (root / "checkpoint").write_bytes(checkpoint)
    console, proc = Mock(), Mock()
    console.wait.return_value.group.return_value = checkpoint
    device = (f"BLASTO_OWNER_DEVICE Host {arch} | Guest {arch} | qemu-system-{live_kvm.CPUS[arch]} "
              "missing | /dev/kvm restricted\r\n").encode()

    def reply(pattern=None):
        if pattern and b"BLASTO_OWNER_DEVICE" in pattern:
            return re.search(pattern, device)
        return console.wait.return_value

    console.wait.side_effect = reply
    proc.wait.return_value = proc.poll.return_value = 0

    def start(target, profile, folder, live, channel, **options):
        assert (target, profile, folder) == (arch, "desktop", root)
        assert live == (phase in ("install", "recover"))
        assert options["desktop_kvm"] is True and not options["kvm"]
        assert options["network"] == ["-nic", "none"]
        channels.append(channel.dup())
        replies = [{"QMP": {}}, {"return": {}}, {"event": "RESUME"}, response]
        if phase == "recover" and case == 0:
            replies.append({"return": {}})
        for message in replies:
            channel.sendall(json.dumps(message).encode() + b"\n")
        channel.shutdown(socket.SHUT_WR)
        return proc

    capture = StringIO()
    with patch.dict(run.__globals__, launch=start, Serial=Mock(return_value=console),
                    sign_in=Mock(), authenticate=Mock(), type_owner=Mock(), desktop_ready=Mock()), \
            patch.object(desktop_frame, "capture"), patch.object(common_guest, "welcome") as welcome, \
            redirect_stdout(capture):
        try:
            run(arch, "desktop", root, phase, 1, password=b"fixture", gui=phase == "install",
                desktop_iso=phase == "recover", desktop_kvm=True)
            passed = True
        except RuntimeError as error:
            assert "KVM" in str(error) or "QMP" in str(error)
            passed = False
    marker = f"{arch} desktop {phase} verified active KVM via QMP"
    assert (marker in capture.getvalue()) == passed
    with channels[0] as sock, sock.makefile("rb") as stream:
        sock.settimeout(2)
        actual = [json.loads(line)["execute"] for line in stream]
    expected = ["qmp_capabilities", "query-kvm"]
    if phase == "recover" and passed:
        expected.append("screendump")
        proc.stdin.write.assert_called_once_with(b"DISPLAY=:0 lxqt-leave --shutdown\n")
    assert actual == expected
    if passed:
        sent = [call.args[0] for call in console.send.call_args_list]
        assert any(all(v in cmd for v in (b"/sys/class/net", b"/sys/firmware/efi", b"virtio-BLASTO-TARGET",
                                           arch.encode(), b"ISOLATED")) for cmd in sent)
        console.wait.assert_any_call(b"BLASTO_ISOLATED_OK")
        if phase == "install":
            assert (root / "checkpoint").read_bytes() == checkpoint
            assert b"complete" in sent and b"fixture" in sent
        elif phase == "recover":
            assert any(b"VM kvm" in cmd and b"VM qemu" in cmd and b"[occupied]" in cmd for cmd in sent)
            console.wait.assert_any_call(b"Cancelled. No changes made.")
        else:
            state = {"installed": b"printf changed", "unchanged": b" = changed", "restored": b"test ! -e"}[phase]
            assert any(b"after-snapshot" in cmd and state in cmd for cmd in sent)
    device_marker = f"{arch} desktop {phase} owner device restricted"
    probes = [cmd.args[0] for cmd in console.send.call_args_list if b"blasto-vm-host" in cmd.args[0]]
    if passed and phase in ("installed", "restored"):
        assert len(probes) == 1 and b"id -u" in probes[0] and b"sudo" not in probes[0]
        assert device_marker in capture.getvalue()
        assert welcome.call_count == 1 and welcome.call_args.args[1] == phase
    else:
        assert not probes and device_marker not in capture.getvalue()
        welcome.assert_not_called()
    return int(passed)


def manual(arch, root, case, *, nested=False):
    mode = "nested" if nested else "desktop"
    (root / "scripts").mkdir()
    (root / "tests").mkdir()
    entry = root / "tests/connected-core"
    shutil.copy(Path(__file__).with_name("connected-core"), entry)
    (root / "tests/live_kvm.py").write_text(
        'import sys, os\nprint("stage", *sys.argv[1:])\n'
        'stop = {"1": "preflight", "3": "' + mode + '"}.get(os.environ["CASE"])\n'
        'sys.exit(int(stop == sys.argv[-1]))\n')
    builder = root / "scripts/build-iso"
    builder.write_text("""#!/bin/bash
set -eu
echo "stage build $*"
test "$2" = desktop
mkdir -p "out/desktop-$1"
cd "out/desktop-$1"
file="blasto-desktop-$1.iso"
echo original >"$file"
sha256sum "$file" >"$file.sha256"
if [[ "$CASE" == 2 ]]; then echo altered >"$file"; fi
""")
    builder.chmod(0o700)
    if case == 4:
        (root / "out" / f"desktop-{arch}").mkdir(parents=True)
    env = dict(os.environ, GITHUB_REF="refs/heads/topic" if case == 5 else "refs/heads/main",
               BLASTO_KVM_RUNNER="github-hosted", GITHUB_EVENT_NAME="push" if case == 6 else "workflow_dispatch",
               CASE=str(case))
    result = subprocess.run([entry, arch, mode + "-kvm"], cwd=root, env=env, stdin=subprocess.DEVNULL,
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
    stages = [line for line in result.stdout.splitlines() if line.startswith("stage ")]
    expected = [f"stage --hosted {arch} preflight", f"stage build {arch} desktop", f"stage --hosted {arch} {mode}"]
    assert stages == expected[:[3, 1, 2, 3, 1, 0, 0][case]]
    return int(result.returncode == 0)


def owner_device(arch, case):
    other = "amd64" if arch == "arm64" else "arm64"
    cpu = live_kvm.CPUS[arch]
    host = other if case == 4 else arch
    guest = other if case == 5 else arch
    state = ["access", "restricted", "missing", "unknown", "access", "access",
             "unexpected", "missing extra", "missing", "access"][case]
    first = f"Host {host} | Guest {guest} | qemu-system-{cpu} missing | /dev/kvm {state}"
    console, capture = Mock(), StringIO()
    console.wait.side_effect = lambda pattern: re.search(pattern, b"BLASTO_OWNER_DEVICE " + first.encode() + b"\r\n")
    phase = "recover" if case == 8 else "restored"
    target = "other" if case == 9 else arch
    with redirect_stdout(capture):
        try:
            live_kvm.guest_device(console, target, phase, b" || echo FAILED")
            passed = True
        except (RuntimeError, ValueError) as exc:
            assert "unexpected" not in str(exc) and "extra" not in str(exc)
            passed = False
    assert console.send.call_count == (0 if case >= 8 else 1)
    if passed:
        assert capture.getvalue() == f"{arch} desktop restored owner device {state}\n"
    else:
        assert not capture.getvalue()
    return int(passed)


def configuration(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if case <= 16:
            return core.launch(arch, root, 56 if case == 16 else case, desktop=True)
        return refused(arch, root, case - 17)


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if case <= 12:
            return core.trial(arch, root, case, desktop=True)
        if case <= 22:
            return monitor(arch, root, core.PHASES[(case - 13) // 2], (case - 13) % 2)
        if case <= 25:
            return monitor(arch, root, "installed", case - 21)
        if case <= 30:
            return kvm_fixture.hosted(arch, [16, 17, 3, 7, 15][case - 26], desktop=True)
        if case <= 37:
            return manual(arch, root, case - 31)
        return owner_device(arch, case - 38)
