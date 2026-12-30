"""Exercise the native launcher and monitor without a host KVM device or real VM."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
from unittest.mock import patch

import boot
import live_kvm


def preflight(arch, case):
    kind = {4: stat.S_IFREG, 5: stat.S_IFLNK}.get(case, stat.S_IFCHR)
    info = SimpleNamespace(st_mode=kind, st_rdev=os.makedev(10, 232))
    other = "arm64" if arch == "amd64" else "amd64"
    uname = SimpleNamespace(machine=live_kvm.CPUS[other if case == 1 else arch])
    with patch("os.uname", return_value=uname), patch("os.geteuid", return_value=0 if case == 2 else 1000), \
            patch.object(Path, "lstat", autospec=True, return_value=info,
                         side_effect=FileNotFoundError if case == 3 else None) as metadata, \
            patch.object(Path, "samefile", autospec=True, return_value=case != 6,
                         side_effect=PermissionError if case == 7 else None) as identity, \
            patch("os.access", return_value=case != 8) as permission:
        try:
            live_kvm.preflight("unknown" if case == 9 else arch)
        except (OSError, ValueError):
            return 0
        metadata.assert_called_once_with(Path("/dev/kvm"))
        identity.assert_called_once_with(Path("/sys/class/misc/kvm"), Path("/sys/dev/char/10:232"))
        permission.assert_called_once_with(Path("/dev/kvm"), os.R_OK | os.W_OK)
        return 1


def response(value, require=True):
    # A socket pair tests the actual command and reply processing, including events.
    server, client = socket.socketpair()
    with server, client:
        server.settimeout(1)
        replies = [{"QMP": {}}, {"return": {}}]
        if require:
            replies.extend([{"event": "RESUME"}, value])
        replies.append({"return": {}})
        server.sendall(b"".join(json.dumps(item).encode() + b"\n" for item in replies))
        server.shutdown(socket.SHUT_WR)
        try:
            boot.poweroff(client, require_kvm=require)
            passed = True
        except RuntimeError:
            passed = False
        commands = [json.loads(line) for line in server.makefile("rb")]
        expected = ["qmp_capabilities"]
        if require:
            expected.append("query-kvm")
        if passed:
            expected.append("system_powerdown")
        assert commands == [{"execute": op} for op in expected]
        return int(passed)


def launch(arch, case):
    profile = {1: "desktop", 5: "docker", 6: "recovery"}.get(case, "core")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scripts").mkdir()
        (root / "tests").mkdir()
        shutil.copy(boot.ROOT / "scripts/vm", root / "scripts/vm")
        guard = root / "tests/live_kvm.py"
        guard.write_text("from pathlib import Path\nimport sys\n"
                         "Path('checked').write_text(' '.join(sys.argv[1:]))\n"
                         f"sys.exit({int(case == 2)})\n")
        binary, firmware, bus = {
            "amd64": ("qemu-system-x86_64", "OVMF/OVMF_VARS_4M.fd", "ide-cd,drive=cd,bus=ide.0"),
            "arm64": ("qemu-system-aarch64", "AAVMF/AAVMF_VARS.fd", "scsi-cd,drive=cd"),
        }[arch]
        emulator = root / binary
        emulator.write_text('#!/bin/bash\nprintf "%s\\0" "$@"\n')
        emulator.chmod(0o755)
        template = root / firmware
        template.parent.mkdir()
        template.write_bytes(b"fresh")
        sub = arch if profile == "core" else f"{profile}-{arch}"
        iso = Path("out", sub, f"blasto-{profile}-{arch}.iso")
        folder = (root / iso).parent
        folder.mkdir(parents=True)
        variables = folder / "live-vars.fd"
        variables.write_bytes(b"preserve on refusal")
        if case == 4:
            (root / iso).symlink_to(emulator)
        elif case != 3:
            (root / iso).write_bytes(b"disc")
        env = {"QEMU_SHARE": tmp, "PATH": f"{tmp}:{os.environ['PATH']}",
               "BLASTO_PROFILE": profile, "BLASTO_DISPLAY": "none"}
        mode = "live" if case == 7 else "live-kvm"
        result = subprocess.run(["scripts/vm", arch, mode], cwd=tmp, env=env,
                                capture_output=True, timeout=10)
        checked = root / "checked"
        if case in (0, 1, 2):
            assert checked.read_text() == arch
        if result.returncode:
            assert not result.stdout and variables.read_bytes() == b"preserve on refusal"
            return 0
        args = result.stdout.decode().split("\0")[:-1]

        def options(name):
            return [args[i+1] for i, key in enumerate(args) if key == name]

        assert variables.read_bytes() == b"fresh"
        assert options("-smp") == ["2"] and "-nodefaults" in args
        assert not any(a in args for a in ("-netdev", "-nic", "-net", "-hda", "-blockdev"))
        assert bus in options("-device") and not any(a.startswith("/dev/") for a in args)
        drives = options("-drive")
        assert len(drives) == 3 and all(a.startswith("if=pflash,") for a in drives[:2])
        assert drives[2] == f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={iso}"
        if case == 7:
            assert not checked.exists() and options("-cpu") == ["max"] and options("-accel") == ["tcg,thread=single"]
            return 2
        assert options("-cpu") == ["host"] and options("-accel") == ["kvm"]
        return 1


def manual(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scripts").mkdir()
        (root / "tests").mkdir()
        entry = root / "tests/connected-core"
        shutil.copy(boot.ROOT / "tests/connected-core", entry)
        (root / "tests/live_kvm.py").write_text(
            'import sys\nprint("check", *sys.argv[1:])\nsys.exit(' + str(int(case == 1)) + ')\n')
        build = root / "scripts/build-iso"
        build.write_text("""#!/bin/bash
set -eu
echo "build $*"
if [[ "$CASE" == 2 ]]; then exit 1; fi
mkdir -p "out/$1"
cd "out/$1"
file="blasto-core-$1.iso"
echo original >"$file"
sha256sum "$file" >"$file.sha256"
if [[ "$CASE" == 3 ]]; then echo altered >"$file"; fi
""")
        build.chmod(0o755)
        (root / "tests/boot.py").write_text(
            'import os, sys\nfrom pathlib import Path\nprint("boot", *sys.argv[1:])\n'
            'if os.environ["CASE"] == "5": Path("out/' + arch + '/blasto-core-' + arch +
            '.iso").write_bytes(b"altered")\nsys.exit(' + str(int(case == 4)) + ')\n')
        (root / "tests/install-vm.py").write_text('print("connected")\n')
        (root / "tests/install_kvm.py").write_text('import sys\nprint("install", *sys.argv[1:])\n')
        if case == 8:
            (root / "out" / arch).mkdir(parents=True)
        env = dict(os.environ, GITHUB_EVENT_NAME="push" if case == 6 else "workflow_dispatch",
                   GITHUB_REF="refs/heads/other" if case == 7 else "refs/heads/main", CASE=str(case))
        env.pop("BLASTO_KVM_RUNNER", None)
        if case >= 9:
            env["BLASTO_KVM_RUNNER"] = "github-hosted"
            (root / "tests/live_kvm.py").write_text(
                'import sys\nprint("check", *sys.argv[1:])\n'
                'from pathlib import Path\n'
                'if sys.argv[-1] == "install" and ' + str(case == 12) + ':\n'
                '    Path("out/' + arch + '/blasto-core-' + arch + '.iso").write_bytes(b"other")\n'
                'sys.exit(int(sys.argv[-1] == ' + repr({10: "boot", 11: "install"}.get(case)) + '))\n')
        result = subprocess.run([entry, arch, "kvm"], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=10, text=True)
        lines = result.stdout.splitlines()
        assert not any("connected" in line or "guest DNS" in line for line in lines)
        calls = [line for line in lines if line.startswith(("check ", "build ", "boot ", "install "))]
        if case >= 9:
            expected = [f"check --hosted {arch} preflight", f"build {arch} core", f"check --hosted {arch} boot"]
            if case != 10:
                expected.append(f"check --hosted {arch} install")
            assert calls == expected
            assert lines.count(f"blasto-core-{arch}.iso: OK") == {9: 3, 10: 1, 11: 2, 12: 2}[case]
            return int(result.returncode == 0)
        count = [4, 1, 2, 2, 3, 3, 0, 0, 1][case]
        assert calls == [f"check {arch}", f"build {arch} core",
                         f"boot {arch} --profile core --live-kvm", f"install {arch}"][:count]
        if result.returncode == 0:
            assert lines.count(f"blasto-core-{arch}.iso: OK") == 3
            return 1
        return 0


def hosted(arch, case, *, desktop=False, nested=False, pressure=False, pages=False):
    env = dict(BLASTO_KVM_RUNNER="github-hosted", GITHUB_ACTIONS="true", RUNNER_OS="Linux",
               GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch")
    for i, (key, value) in enumerate((("BLASTO_KVM_RUNNER", "self-hosted"), ("GITHUB_ACTIONS", "false"),
                                     ("RUNNER_OS", "Windows"), ("GITHUB_REF", "refs/heads/test"),
                                     ("GITHUB_EVENT_NAME", "pull_request")), 3):
        if case == i:
            env[key] = value
    phase = {2: "boot", 8: "build", 16: "install", 17: "install"}.get(case, "preflight")
    if desktop:
        phase = "nested" if nested else "desktop"
    if pressure or pages:
        phase = "pages" if pages else "pressure"
    info = SimpleNamespace(st_uid=1 if case == 11 else 0, st_gid=108 if case == 12 else 107,
                           st_mode=stat.S_IFCHR | (0o640 if case == 13 else 0o660))
    with patch.object(live_kvm, "host_device", return_value=(Path("/dev/kvm"), info),
                      side_effect=ValueError if case == 15 else None), \
            patch("os.access", return_value=case in (0, 16)), \
            patch("os.getuid", return_value=1002 if case == 14 else 1001), patch("os.geteuid", return_value=1001), \
            patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=0 if case == 10 else 107),
                  side_effect=KeyError if case == 9 else None) as group:
        try:
            command = live_kvm.hosted_command(arch, phase, env)
        except ValueError:
            return 0
        prefix = []
        if case in (0, 16):
            group.assert_not_called()
        else:
            group.assert_called_once_with("kvm")
            prefix = ["/usr/bin/sudo", "-n", "--", "/usr/bin/setpriv",
                      "--reuid=1001", "--regid=107", "--clear-groups",
                      "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
                      "--no-new-privs", "--reset-env", "--"]
        scripts = boot.ROOT / "tests"
        launch = ([str(scripts / "boot.py"), arch, "--profile", "core", "--live-kvm"] if case == 2
                  else [str(scripts / "live_kvm.py"), arch])
        if case in (16, 17):
            launch = [str(scripts / "install_kvm.py"), arch]
            if desktop:
                launch.append("--nested" if nested else "--desktop")
        if pressure or pages:
            launch = [str(scripts / "measure-core-pressure.py"), arch, "--kvm"]
            if pages:
                launch.append("--page-sizes")
        assert command == prefix + ["/usr/bin/python3", "-IS"] + launch
        return 1


def timeout(arch, scenario):
    """Drive the live selector with synthetic bytes and a deterministic timeout."""
    repeat, case = divmod(scenario, 21)
    # The private suffix must appear only in the local log.
    raw = (
        b"", b"\xff", b"BdsDxe", b"GRUB", b"EFI stub: Booting Linux",
        b"Booting Linux on physical CPU", b"Linux version 6", b"BLASTO_LIVE_OVERLAY",
        b"BLASTO_CONSOLE_READY", b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE",
        b"BLASTO_SESSION_READY", b"BLASTO_SESSION_READY\r\nBdsDxe",
        b"x" * 65531 + b"BLASTO_CONSOLE_READY", b"BLASTO_OFFLINE_OK",
        b"BLASTO_OFFLINE_OK", b"BLASTO_CHECK_FAILED", b"BLASTO_CHECK_FAILED",
        b"BLASTO_SESSION_READ", b"Linux version 6",
        b"BLASTO_LIVE_OVERLAY\nBLASTO_SESSION_READY\nBLASTO_OFFLINE_OK",
    )[case]
    if raw:
        raw += b"\r\nprivate test input"
    kvm = case != 19
    launch = "live-kvm" if kvm else "live"
    labels = (
        "no serial output", "no recognized boot marker", "last marker was UEFI firmware",
        "last marker was GRUB", "last marker was EFI stub", "last marker was Linux kernel",
        "last marker was live overlay", "last marker was console ready", "last marker was guest report",
        "last marker was clean base", "last marker was session ready",
        "waiting for the QEMU monitor", "waiting for VM exit",
        "waiting for the QEMU monitor after guest check failure", "waiting for VM exit after guest check failure",
    )
    with TemporaryDirectory() as tmp, TemporaryFile() as serial:
        root = Path(tmp)
        serial.write(raw)
        serial.seek(0)
        path = root / "out" / arch / (launch + ("-repeat" if repeat else "") + ".log")
        with patch.object(boot, "ROOT", root), patch.object(boot, "checks", return_value=b"probe"), \
                patch.object(boot.subprocess, "Popen") as launch_vm, patch.object(boot, "poweroff") as stop, \
                patch.object(boot.selectors, "DefaultSelector") as select, redirect_stdout(StringIO()) as output:
            proc = launch_vm.return_value
            proc.stdout = serial
            proc.poll.return_value = None
            selector = select.return_value.__enter__.return_value
            selector.select.side_effect = lambda _: case == 20 or serial.tell() < len(raw)
            if case in (14, 16):
                stop.side_effect = TimeoutError("private monitor input")
            if case == 20:
                proc.wait.side_effect = [subprocess.TimeoutExpired("private process input", 10), 0]
            try:
                boot.boot(arch, "live", 30, kvm=kvm, repeat=bool(repeat))
            except TimeoutError as error:
                note = str(error)
            else:
                raise AssertionError("A timeout cannot pass a boot")
            proc.terminate.assert_called_once_with()
            proc.wait.assert_called_with(timeout=10)
            assert proc.wait.call_count == (2 if case == 20 else 1)
            assert stop.call_count == int(14 <= case <= 17 or case == 20)
            assert path.read_bytes() == raw
            assert "private" not in note.removesuffix(str(path)) and "verified active KVM" not in output.getvalue()
            if note == f"Timed out, see {path}":
                return 0
            for value, label in enumerate(labels, 1):
                if note == f"KVM live boot {repeat + 1} of 2 timed out ({label}).":
                    return value
            raise AssertionError("Unexpected live timeout message")


def measure(arch, case):
    if case >= 62:
        return manual(arch, case - 62 + 9)
    if case >= 46:
        return hosted(arch, case - 46)
    if case >= 37:
        return manual(arch, case - 37)
    if case < 10:
        return preflight(arch, case)
    if case < 18:
        return launch(arch, case - 10)
    if case < 28:
        replies = ({"present": True, "enabled": True}, {"present": True, "enabled": False},
                   {"present": False, "enabled": True}, {}, {"present": True}, None,
                   {"present": True, "enabled": 1}, {"present": "true", "enabled": True})
        if case == 26:
            return response({"error": {"class": "CommandNotFound"}})
        if case == 27:
            return 2 * response({}, require=False)
        return response({"return": replies[case - 18]})
    wrong = (dict(mode="offline"), dict(mode="provision"), dict(usb=True), dict(profile="docker"),
             dict(profile="recovery"), dict(probe=object()), dict(ethernet=True), dict(sample=1),
             dict(kernel="previous"))[case - 28]
    with patch.object(boot.subprocess, "Popen", side_effect=AssertionError("Unexpected launch")):
        try:
            boot.boot(arch, wrong.pop("mode", "live"), 2, kvm=True, **wrong)
        except ValueError:
            return 0
        raise AssertionError("Expected an invalid mode")
