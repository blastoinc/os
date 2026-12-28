"""Measure removable-media behavior with tiny files and captured QMP replies."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot
import usb_copy as live

MARKS = (b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY", b"BLASTO_USB_COPY_REFUSED",
         b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE", b"BLASTO_SESSION_READY",
         b"BLASTO_OFFLINE_OK")


def serial(case):
    rows = list(MARKS)
    if case == 1:
        rows[0] = b"BLASTO_MEDIA /dev/sda1"
    if case == 2:
        rows[2] = b"BLASTO_USB_READY"
    if case == 3:
        rows.insert(1, rows[0])
    if case == 4:
        rows[2], rows[3] = rows[3], rows[2]
    if case == 5:
        rows.insert(3, b"BLASTO_CHECK_FAILED")
    if case == 6:
        rows.insert(0, b"BLASTO_LIVE_FAILED media")
    if case == 7:
        rows[-1] += b" extra"
    if case == 8:
        rows.insert(3, b"Ordinary boot output")
    if 9 <= case <= 13:
        del rows[case - 9]
    if case == 14:
        rows.pop()
    if case == 15:
        rows = []
    profile = "desktop" if 38 <= case <= 42 else "core"
    if case == 45:
        profile = "recovery"
    if case in (42, 44):
        rows.remove(b"BLASTO_SESSION_READY")
    if case in (38, 40, 41, 42, 43):
        rows.insert(5, b"BLASTO_VM_CHECK_WINDOW")
    if case == 40:
        rows.insert(5, b"BLASTO_VM_CHECK_WINDOW")
    if case == 41:
        rows[5], rows[6] = rows[6], rows[5]
    return live.observed(b"\r\n".join(rows), profile)


def blockstats(case):
    stats = {"rd_bytes": 2048, "rd_operations": 1, "wr_operations": 0, "wr_bytes": 0,
             "failed_wr_operations": 0, "invalid_wr_operations": 0, "unmap_operations": 0,
             "unmap_bytes": 0, "failed_unmap_operations": 0, "invalid_unmap_operations": 0}
    item = {"device": "stick", "stats": stats}
    replies = [{"device": "pflash", "stats": {"wr_operations": 77}}, item]
    if 17 <= case <= 26:
        key = list(stats)[case - 17]
        stats[key] = 0 if key.startswith("rd_") else 1
    if case == 27:
        del stats["unmap_bytes"]
    if case == 28:
        stats["wr_operations"] = False
    if case == 29:
        stats["rd_bytes"] = True
    if case == 30:
        item["device"] = "other"
    if case == 31:
        replies.append(item)
    if case == 32:
        item["stats"] = None
    if case == 33:
        replies = {"device": "stick"}
    if case == 34:
        replies.append(False)
    if case == 35:
        stats["wr_bytes"] = -1
    live.check_io(replies)
    return True


def files(arch, case, work):
    profile = "desktop" if case in (1, 13) else "core"
    iso = work / f"blasto-{profile}-{arch}.iso"
    media = b"a" * 2048
    if case == 2:
        media = b""
    if case == 3:
        media = b"b" * 2049
    if case == 4:
        media = b"c" * live.CAPACITY
    iso.write_bytes(media)
    checks = iso.with_suffix(".iso.sha256")
    if case != 5:
        if media:
            checks.write_text(f"{live.digest(iso)}  {iso.name}\n")
        else:
            checks.write_text("empty\n")
    if case in (6, 7):
        original = iso if case == 6 else checks
        saved = work / "saved"
        original.rename(saved)
        original.symlink_to(saved)
    if case == 8:
        checks.write_text(checks.read_text().replace(iso.name, "another.iso"))
    if case == 9:
        iso.write_bytes(b"z" * 2048)
    if case == 10:
        checks.write_bytes(checks.read_bytes() * 2)
    if case == 11:
        profile = "docker"
    source, fingerprint = live.source(work, profile, arch)
    stick = work / "stick.raw"
    if case == 12:
        stick.write_bytes(b"prior")
    if case == 34:
        source.write_bytes(b"y" * len(media))
    original = live.prepare(source, fingerprint, stick)
    assert stick.read_bytes() == media + bytes(live.CAPACITY - len(media))
    if case == 13:
        live.verify(source, fingerprint, stick, original)
    if case in (14, 15):
        with stick.open("r+b") as copy:
            copy.seek(32 if case == 14 else live.CAPACITY - 1)
            copy.write(b"X")
    if case == 16:
        with stick.open("r+b") as copy:
            copy.truncate(live.CAPACITY - 1)
    if case == 17:
        iso.write_bytes(b"x" * len(media))
    live.verify(source, fingerprint, stick, original)
    return True


def launcher(arch, case, work):
    firmware = (("OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd", "q35", "qemu-system-x86_64")
                if arch == "amd64" else
                ("AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd", "virt", "qemu-system-aarch64"))
    code, template, machine, executable = firmware
    for src in (code, template):
        (work / src).parent.mkdir(exist_ok=True)
        (work / src).write_bytes(src.encode())
    profile = "desktop" if case == 19 else "core"
    target = work / ("other.raw" if case == 20 else "stick.raw")
    target.write_bytes(bytes(live.CAPACITY - int(case == 21)))
    if case == 22:
        target.rename(work / "elsewhere")
        target.symlink_to(work / "elsewhere")
    if case == 23:
        (work / "vars.fd").write_text("preserve")
    if case == 24:
        profile = "recovery"
    args = live.command(arch, profile, target, work, 2 if case == 25 else 5, share=work)
    assert args[0] == executable and args[args.index("-machine") + 1] == machine
    assert "-nodefaults" in args and "-netdev" not in args and "-nic" not in args
    assert (work / "vars.fd").read_bytes() == template.encode()
    drives = [b for a, b in zip(args, args[1:]) if a == "-drive"]
    assert len(drives) == 3 and sum("if=pflash" in x for x in drives) == 2
    assert drives[2] == "if=none,id=stick,format=raw,readonly=off,file=" + str(target).replace(",", ",,")
    assert "usb-storage,drive=stick,bus=controller.0,removable=on,bootindex=1" in args
    assert ("virtio-gpu-pci" in args) == (profile == "desktop")
    return True


class Monitor:
    def __init__(self, reply):
        self.reply = reply
        self.commands = []

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        pass

    def settimeout(self, value):
        pass

    def makefile(self, mode):
        return io.BytesIO(b'{"QMP":{}}\n{"return":{}}\n{"event":"STOP"}\n' +
                          json.dumps({"return": self.reply}).encode() + b'\n{"return":{}}\n')

    def sendall(self, value):
        self.commands.append(json.loads(value)["execute"])


def handshake(case):
    stats = {"rd_bytes": 4096, "rd_operations": 3, "wr_operations": int(case == 37),
             "wr_bytes": 0, "failed_wr_operations": 0, "invalid_wr_operations": 0,
             "unmap_operations": 0, "unmap_bytes": 0, "failed_unmap_operations": 0,
             "invalid_unmap_operations": 0}
    sock = Monitor([{"device": "stick", "stats": stats}])
    boot.poweroff(sock, check_stick=True)
    assert sock.commands == ["qmp_capabilities", "query-blockstats", "system_powerdown"]
    return True


def proof(case):
    try:
        if case < 16 or case >= 38:
            return int(serial(case))
        if case < 36:
            return int(blockstats(case))
        return int(handshake(case))
    except ValueError:
        return 0


def measure(arch, case):
    try:
        if case < 26 or case == 34:
            with TemporaryDirectory(prefix="copy,") as d, patch.object(live, "CAPACITY", 8192):
                work = Path(d).resolve()
                if 18 <= case < 26:
                    return int(launcher(arch, case, work))
                return int(files(arch, case, work))
        if case in (26, 27):
            script = boot.checks(arch, "core", 0, "none", "live", usb=case == 27, flash=case == 26)
            media = b"usb-copy" if case == 26 else b"usb"
            return int(b" media=" + media + b" accelerator=tcg " in script)
        extra = ({"usb": True}, {"kvm": True}, {"ethernet": True}, {"sample": 1},
                 {"kernel": "previous"}, {"probe": lambda _: []})[case - 28]
        # Never start a guest from a spec, even on a launcher regression.
        with TemporaryDirectory() as temp, patch.object(boot, "ROOT", Path(temp)):
            with patch.object(boot.subprocess, "Popen", side_effect=AssertionError("Expected refusal")):
                boot.boot(arch, "live", 1, flash=lambda _: [], **extra)
    except (ValueError, OSError):
        return 0
    raise AssertionError("Expected refusal before launching QEMU")
