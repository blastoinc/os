"""Exercise the optional offline, accelerated Core workload without using a host KVM device."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import core_pressure as pressure
from core_pressure_fixture import NEW, ORIGINAL, RUN, reading
import kvm_fixture
import live_kvm

TESTS = Path(__file__).resolve().parent
VM = RUN["VM"]


def manual(root, arch, case, *, pages=False):
    scripts, tests = root / "scripts", root / "tests"
    scripts.mkdir()
    tests.mkdir()
    entry = tests / "connected-core"
    shutil.copy(TESTS / entry.name, entry)
    build = scripts / "build-iso"
    build.write_text("""#!/bin/bash
set -eu
echo "build $*"
[[ $CASE != 2 ]]
mkdir -p "out/$1"
cd "out/$1"
file="blasto-core-$1.iso"
echo original >"$file"
sha256sum "$file" >"$file.sha256"
if [[ $CASE == 3 ]]; then echo changed >"$file"; fi
""")
    build.chmod(0o755)
    stub = """import os, sys
from pathlib import Path
print(Path(sys.argv[0]).name, *sys.argv[1:])
case = int(os.environ["CASE"])
if sys.argv[-1] in ("pressure", "--kvm", "pages", "--page-sizes"):
    if case == 5:
        next(Path("out").rglob("*.iso")).write_bytes(b"changed")
    sys.exit(int(case == 4))
sys.exit(int(case == 1))
"""
    for name in ("live_kvm.py", "measure-core-pressure.py"):
        (tests / name).write_text(stub)
    if case == 8:
        (root / "out" / arch).mkdir(parents=True)
    env = dict(os.environ, GITHUB_EVENT_NAME="push" if case == 6 else "workflow_dispatch",
               GITHUB_REF="refs/heads/other" if case == 7 else "refs/heads/main", CASE=str(case),
               BLASTO_KVM_RUNNER="github-hosted" if case != 9 else "")
    result = subprocess.run([entry, arch, "pages-kvm" if pages else "pressure-kvm"], cwd=root, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=10, text=True)
    preflight = f"live_kvm.py --hosted {arch} preflight" if case != 9 else f"live_kvm.py {arch}"
    phase = "pages" if pages else "pressure"
    start = (f"live_kvm.py --hosted {arch} {phase}" if case != 9 else
             f"measure-core-pressure.py {arch} --kvm" + (" --page-sizes" if pages else ""))
    ok = f"blasto-core-{arch}.iso: OK"
    lines = result.stdout.splitlines()
    clean = [line for line in lines if not line.endswith(": FAILED")]
    count = [5, 1, 2, 2, 4, 4, 0, 0, 1, 5][case]
    assert clean == [preflight, f"build {arch} core", ok, start, ok][:count], (case, clean)
    return int(result.returncode == 0)


def guest(arch, case):
    # Execute only the initial virtualization checks with synthetic answers.
    inputs = [
        ("kvm", "core blasto default kvm"), ("qemu", "core blasto never kvm"),
        ("none", "core blasto default kvm"), ("kvm", "desktop blasto default kvm"),
        ("kvm", "core debian default kvm"), ("kvm", "core blasto other kvm"),
        ("kvm", "core blasto never"), ("qemu", "core blasto never"),
        ("qemu", "core blasto 512 1"), ("qemu", "desktop blasto 1024 2"),
        ("kvm", "installed kvm"), ("kvm", "restored kvm"), ("qemu", "restored kvm"),
        ("none", "installed kvm"), ("kvm", "power-loss kvm"), ("kvm", "installed"),
        ("qemu", "installed"), ("kvm", "installed kvm"), ("kvm", "restored kvm"),
    ]
    vm, arguments = inputs[case]
    if case < 10:
        script = (TESTS / "installed-sample").read_text().split("source_os=", 1)[0]
        arguments = arch + " " + arguments
        if case < 8:
            script += (TESTS / "core-pressure-guest").read_text().split("[[ $(findmnt", 1)[0]
    else:
        script = (TESTS / "installed-update").read_text().split("[[ $(findmnt", 1)[0]
    assert "sudo -n true" not in script and "python3" not in script and "mount " not in script
    commands = """
id() { echo blasto; }
systemd-detect-virt() { echo "$VM"; }
ls() { echo "$NET"; }
dpkg() { echo "$ARCH"; }
findmnt() { [[ "$*" == '-nro FSTYPE -M /boot/efi' ]] && echo vfat; }
sudo() { [[ "$*" == '-n blockdev --getsize64 /dev/vda' ]] && echo "$DISK"; }
"""
    env = dict(VM=vm, ARCH=arch, NET="eth0 lo" if case == 17 else "lo",
               DISK="4000000000" if case == 18 else "4294967296", PATH="/nonexistent")
    result = subprocess.run(["/bin/bash", "-s", "--", *arguments.split()], env=env,
                            input=commands + script + "\necho checked\n", capture_output=True, text=True, timeout=5)
    return int(result.returncode == 0 and result.stdout == "checked\n")


def restore(root, arch, case):
    (root / "checkpoint").write_bytes(ORIGINAL)
    (root / "update-checkpoint").write_bytes(b"bad" if case == 2 else NEW)
    changes = [{}, {}, {}, dict(kvm=False), dict(phase="install"), dict(phase="installed"),
               dict(phase="unchanged"), dict(network="internet"), dict(password=None), dict(fresh=False),
               dict(profile="desktop", desktop_kvm=True, kvm=False), dict(controller="nvme"), dict(apt=True),
               dict(engine=True), dict(usb=True), dict(kernel=True), dict(common_apps=True), dict(gui=True)]
    args = dict(arch=arch, profile="core", folder=root, phase="restored" if case == 1 else "recover",
                timeout=30, password=b"owner", kvm=True, pressure_restore=True)
    console, proc = Mock(), Mock()
    proc.wait.return_value = 0
    console.wait.return_value.group.return_value = b"RESTORE test " + NEW
    method = VM["run"]
    launch, stop = Mock(return_value=proc), Mock()
    with patch.dict(method.__globals__, launch=launch, poweroff=stop, Serial=Mock(return_value=console)), \
            redirect_stdout(StringIO()):
        try:
            method(**(args | changes[case]))
        except ValueError:
            if case != 2:
                launch.assert_not_called()
            stop.assert_not_called()
            return 0
    assert launch.call_args.kwargs["kvm"] and launch.call_args.kwargs["network"] == ["-nic", "none"]
    assert stop.call_args.kwargs == {"require_kvm": True}
    sent = b"\n".join(call.args[0] for call in console.send.call_args_list)
    if case == 0:
        assert sent.count(b"blasto-install --restore " + NEW) == 2 and ORIGINAL not in sent
    else:
        assert b"bash -s -- restored kvm " in sent and b"after-snapshot" in sent
        assert any(call.args == (b"BLASTO_APT_RESTORED",) for call in console.wait.call_args_list)
    return 1


def monitor(root, arch, case):
    """Drive the sample's real monitor handshake using a private socket pair."""
    kvm = case != 3
    (root / "checkpoint").write_bytes(ORIGINAL)
    proc, console = Mock(), Mock()
    proc.wait.return_value = 0
    replies = [{"QMP": {}}, {"return": {}}]
    if kvm:
        replies.append({"return": {"present": case != 1, "enabled": case != 2}})
    if case in (0, 3):
        replies.append({"return": {}})

    def launch(cpu, profile, folder, live, channel, **flags):
        assert (cpu, profile, folder, live) == (arch, "core", root, False)
        assert flags == dict(network=["-nic", "none"], kvm=kvm)
        peers.append(channel.dup())
        channel.sendall(b"".join(json.dumps(item).encode() + b"\n" for item in replies))
        channel.shutdown(socket.SHUT_WR)
        return proc

    peers = []
    with patch.dict(VM, launch=launch, Serial=Mock(return_value=console)), redirect_stdout(StringIO()), \
            patch.object(RUN["installed_metrics"], "read"), patch.object(pressure, "parse", return_value=({}, NEW)):
        try:
            RUN["sample"](root, arch, b"test", "default", 1000, kvm=kvm)
            passed = 1
        except RuntimeError as exc:
            assert "active KVM" in str(exc)
            passed = 0
    peer, = peers
    with peer, peer.makefile("rb") as stream:
        peer.settimeout(2)
        actual = [json.loads(line)["execute"] for line in stream]
    assert actual == ["qmp_capabilities"] + (["query-kvm"] if kvm else []) + (["system_powerdown"] if passed else [])
    assert (root / "update-checkpoint").exists() == bool(passed)
    command = console.send.call_args.args[0].split(b" || ", 1)[0]
    assert command.endswith(f"bash -s -- {arch} core blasto default".encode() + (b" kvm" if kvm else b""))
    return passed


def trial(root, arch, run, case):
    """Exercise real QCOW2 overlays. No guest, VM or host device is involved."""
    out = root / "out"
    media = out / arch
    media.mkdir(parents=True)
    iso = media / f"blasto-core-{arch}.iso"
    iso.write_bytes(b"disc")
    digest = sha256(iso.read_bytes()).hexdigest()
    iso.with_suffix(".iso.sha256").write_text(f"{digest}  {iso.name}\n")
    kvm = case != 6
    target = out / f"core-workload-{'kvm-' if kvm else ''}{arch}.csv"
    if case == 2:
        target.write_bytes(b"keep")
    stages, settings = [], []
    metrics = {mode: reading(arch, run, i) for mode, i in (("never", 3), ("default", 4))}

    def boot(cpu, profile, folder, phase, timeout, **options):
        assert (cpu, profile, timeout) == (arch, "core", 1800)
        assert options["password"] and options["network"] == "offline" and options["kvm"] == kvm
        stages.append(phase)
        if phase == "install":
            (folder / "vars.fd").write_bytes(b"vars")
            (folder / "checkpoint").write_bytes(ORIGINAL)
        else:
            assert options["pressure_restore"] == kvm and options["apt"] == (not kvm)
            assert (folder / "update-checkpoint").read_bytes() == NEW
            if case == 4 and len(stages) == 21:
                raise RuntimeError("Final login stopped")

    def sample(folder, cpu, password, mode, timeout, **options):
        assert (cpu, timeout, options) == (arch, 1800, dict(kvm=kvm, pages=False))
        assert password and (folder / "vars.fd").read_bytes() == b"vars"
        assert (folder / "checkpoint").read_bytes() == ORIGINAL
        assert (folder / "test.qcow2").is_file()
        (folder / "update-checkpoint").write_bytes(NEW)
        settings.append(mode)
        if case == 3:
            iso.write_bytes(b"altered")
        if case == 5:
            original = folder.parent / "vars.fd"
            original.chmod(0o600)
            original.write_bytes(b"changed")
        return metrics[mode]

    method = RUN["compare"]
    with patch.dict(method.__globals__, ROOT=root, sample=sample), patch.dict(VM, run=boot), \
            patch.object(live_kvm, "preflight", side_effect=ValueError if case == 1 else None) as guard, \
            redirect_stdout(StringIO()) as output:
        try:
            method(arch, 1800, kvm=kvm)
            passed = True
        except (ValueError, RuntimeError, FileExistsError):
            passed = False
    if kvm:
        guard.assert_called_once_with(arch)
    else:
        guard.assert_not_called()
    assert not list(out.glob("pressure-*"))
    public = [line[8:] for line in output.getvalue().splitlines() if line.startswith("KVM_CSV ")]
    if not passed:
        assert not public and (target.read_bytes() == b"keep" if case == 2 else not target.exists())
        assert len(stages) == {1: 0, 2: 0, 3: 1, 4: 21, 5: 1}[case]
        return 0
    assert stages == ["install"] + ["recover", "restored"] * 10
    assert settings == [mode for _, mode in pressure.plan(arch)]
    rows = target.read_text().splitlines()
    assert len(rows) == 11 and public == (rows if kvm else [])
    assert all(row.endswith(digest) for row in rows[1:]) and NEW.decode() not in output.getvalue()
    return 1


def pages_kvm(arch, case):
    if case < 10:
        with TemporaryDirectory() as tmp:
            return manual(Path(tmp).resolve(), arch, case, pages=True)
    checks = (16, 17, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15)
    return kvm_fixture.hosted(arch, checks[case - 10], pages=True)


def exercise(arch, run, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if case < 10:
            return manual(root, arch, case)
        if case < 29:
            return guest(arch, case - 10)
        if case < 47:
            return restore(root, arch, case - 29)
        if case < 53:
            return kvm_fixture.hosted(arch, (16, 17, 3, 6, 7, 15)[case - 47], pressure=True)
        if case < 57:
            return monitor(root, arch, case - 53)
        return trial(root, arch, run, case - 57)
