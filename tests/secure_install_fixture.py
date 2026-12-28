"""Exercise the enrolled trial with synthetic transcripts, firmware files and captured commands."""
import base64
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import common_guest
import secure_install as trial
import secure_live

VM = runpy.run_path(str(trial.ROOT / "tests/install-vm.py"))


def evidence(arch, case, session=None):
    selector = {28: 3, 29: 4, 30: 0, 31: 0, 32: 0, 33: 0, 34: 1, 35: 1, 36: 4, 37: 4, 38: 5, 39: 0}
    version = selector.get(case, case if case < 7 else 6)
    profile = "desktop" if version in (1, 3, 5) else "core"
    phase = ("install", "install", "installed", "unchanged", "recover", "recover", "restored")[version]
    if session is not None:
        profile = "core" if session == 7 else "desktop"
        phase = {0: "installed", 5: "unchanged", 6: "installed", 10: "unchanged"}.get(session, "restored")
    mode = "live" if phase in ("install", "recover") else "disk"
    marker = f"BLASTO_FIRMWARE_OK {mode} {arch}"
    lines = ["Kernel is locked down from EFI Secure Boot", "secureboot: Secure boot enabled",
             "BLASTO_CONSOLE_READY", marker]
    if mode == "live":
        lines.append("BLASTO_GUEST_REPORT_OK")
    if phase == "install":
        preview = "BLASTO_PREVIEW_OK " + "a" * 64
        lines.extend([preview, "BLASTO_CANCEL_OK", preview])
        if case == 31:
            lines[-1] = lines[-1][:-1] + "b"
        if case == 32:
            lines[-2:] = reversed(lines[-2:])
        if case == 33:
            lines.pop()
        if profile == "desktop":
            lines.extend(["BLASTO_GUI_SHOW complete", "BLASTO_GUI_CHECKPOINT"])
        else:
            lines.append("start the VM from its virtual disk")
    elif phase == "recover":
        lines.extend(["Cancelled. No changes made.", "eject the ISO and verify the restored system"])
        if profile == "desktop":
            lines.append("BLASTO_DESKTOP_RECOVERY_OK")
    else:
        lines.extend(["BLASTO_ADMIN_OK", "BLASTO_DPKG_OK", "BLASTO_INSTALLED_OK", "BLASTO_STORAGE_OK nvme"])
        if profile == "desktop":
            lines.append("BLASTO_PANEL_OK")
            # Capture the actual success waits for this phase without starting a guest.
            console = Mock()
            with redirect_stdout(StringIO()):
                common_guest.welcome(console, phase, b" || false")
            lines.extend(c.args[0].decode("ascii") for c in console.wait.call_args_list)
    if session in (2, 3, 9):
        lines.pop()
        if session == 3:
            lines.pop()
        if session == 9:
            lines.append("BLASTO_COMMON_OK_EXTRA")
    if session in (4, 5, 6, 7):
        lines.append("BLASTO_COMMON_OK")
    if session == 8:
        lines.remove("BLASTO_PANEL_OK")
    if session == 10:
        lines.append("BLASTO_PANEL_OK")
    if session == 11:
        lines.append(lines.pop(lines.index("BLASTO_PANEL_OK")))

    remove = {11: marker, 19: lines[0], 20: lines[1], 21: lines[2], 22: "BLASTO_ADMIN_OK",
              23: "BLASTO_DPKG_OK", 24: "BLASTO_INSTALLED_OK", 25: "BLASTO_STORAGE_OK nvme",
              28: "BLASTO_COMMON_OK", 29: "BLASTO_GUEST_REPORT_OK", 30: "BLASTO_CANCEL_OK",
              34: "BLASTO_GUI_SHOW complete", 35: "BLASTO_GUI_CHECKPOINT",
              36: "eject the ISO and verify the restored system", 37: "Cancelled. No changes made.",
              38: "BLASTO_DESKTOP_RECOVERY_OK"}
    append = {12: marker, 14: "Access Denied", 15: "bad shim signature", 16: "prohibited by secure boot policy",
              17: "BLASTO_TEST_FAILED", 18: "Kernel panic", 25: "BLASTO_STORAGE_OK virtio",
              26: "BLASTO_STORAGE_OK virtio", 27: "BLASTO_LIVE_OVERLAY", 39: "BLASTO_INSTALLED_OK"}
    if case in remove:
        lines.remove(remove[case])
    if case in append:
        lines.append(append[case])
    if case == 13:
        lines[3] = marker.replace("disk", "live")
    if case == 7:
        arch = "arm64" if arch == "amd64" else "amd64"
    data = ("\r\n".join(lines) + "\r\n").encode()
    return trial.observed(data, "other" if case == 8 else arch, "other" if case == 9 else profile,
                          "other" if case == 10 else phase)


def launch(root, arch, case):
    desktop = case == 41
    work = root / ("bad,path" if case == 50 else "work")
    work.mkdir()
    share = root / "share"
    code, variables = [share / leaf for leaf in secure_live.FIRMWARE[arch]]
    code.parent.mkdir(parents=True)
    if case != 51:
        code.write_bytes(b"efi")
    if case != 52:
        variables.write_bytes(b"enrolled")
    flags = dict(network=["-nic", "none"], controller="nvme", desktop_disk=desktop, enrolled=True)
    flags.update({42: {"network": ["-nic", "user"]}, 43: {"usb": True}, 44: {"windows": True},
                  45: {"controller": "scsi"}, 46: {"kvm": True}, 47: {"restore_disk": root / "disk"},
                  48: {"product_server": object()}, 49: {"tool_digest": "a" * 64}}.get(case, {}))
    start = VM["launch"]
    with patch.dict(start.__globals__, SHARE=share), patch.object(subprocess, "Popen") as proc:
        start(arch, "desktop" if desktop else "core", work, not desktop, Mock(), **flags)
    args = proc.call_args.args[0]
    drives = [v for k, v in zip(args, args[1:]) if k == "-drive"]
    expected = [f"if=pflash,format=raw,readonly=on,file={code}",
                f"if=pflash,format=raw,file={work / 'vars.fd'}",
                f"if=none,id=target,format=qcow2,file={work / 'test.qcow2'}"]
    if not desktop:
        expected.append(f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={work / 'trial.iso'}")
    machine = "q35,smm=on" if arch == "amd64" else "virt"
    return (drives == expected and (work / "vars.fd").read_bytes() == b"enrolled"
            and args[1:3] == ["-machine", machine] and args.count("-nic") == 1 and args[args.index("-nic") + 1] == "none"
            and "-netdev" not in args and "-nodefaults" in args
            and ("driver=cfi.pflash01,property=secure,value=on" in args) == (arch == "amd64")
            and "nvme,addr=0x4,drive=target,serial=BST-TARGET-NVME,bootindex=2" in args)


def probe(arch, live):
    console = Mock()
    trial.probe(console, b" || false", arch, live)
    args = [arch, "live" if live else "disk"]
    args.extend(value for pair in trial.debian_efi.PROGRAMS[arch] for value in pair)
    first, second, *rest = console.send.call_args.args[0].splitlines()
    script = base64.b64decode(b"".join(rest[:-1]), validate=True)
    subprocess.run(["bash", "-n"], input=script, check=True)
    console.wait.assert_called_once_with(f"BLASTO_FIRMWARE_OK {args[1]} {arch}".encode())
    return (first == b"set -o pipefail" and rest[-1] == b"EFITEST" and
            second == b"base64 -d <<'EFITEST' | bash -s -- " + " ".join(args).encode() + b" || false"
            and script == (trial.ROOT / "tests/secure-disk-check").read_bytes()
            and all(word in script for word in (b"SecureBoot", b"SetupMode", b"[integrity]", b"/dev/nvme0n1p1",
                                                b"/dev/sr0", b"sudo -n sha256sum")))


def options(root, arch, case):
    phase = "recover" if case == 60 else "install"
    flags = dict(password=b"example", enrolled=True, controller="nvme", gui=phase == "install",
                 cancel_setup=phase == "install", desktop_iso=phase == "recover")
    flags.update({55: {"password": None}, 56: {"network": "online"}, 57: {"gui": False},
                  58: {"cancel_setup": False}, 59: {"kernel": True}, 60: {"desktop_iso": False},
                  61: {"phase": "repair"}, 62: {"fresh": False}, 63: {"apps": True}}[case])
    run = VM["run"]
    # Reaching launch on an invalid combination must fail the test.
    with patch.dict(run.__globals__, launch=Mock(side_effect=AssertionError("invalid launch"))):
        run(arch, "desktop", root, flags.pop("phase", phase), 60, **flags)
    return True


def session_evidence(arch, case):
    return int(evidence(arch, 6, session=case))


def measure(arch, case):
    if case < 40:
        return int(evidence(arch, case))
    if case in (53, 54):
        return int(probe(arch, case == 53))
    with TemporaryDirectory() as tmp:
        try:
            return int((launch if case < 53 else options)(Path(tmp), arch, case))
        except (ValueError, OSError):
            return 0
