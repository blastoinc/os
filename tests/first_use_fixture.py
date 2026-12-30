"""Exercise actual first-use command selection, counters and guest reports without starting a VM."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import common_guest
from desktop_restore_fixture import VM, media
import first_use
import first_use_guest as guest

EXTRA = {
    2: "--owner --recover --storage nvme", 3: "--owner --gui --desktop-recovery",
    4: "--storage sata", 5: "--boot-only", 6: "--gui", 7: "--desktop-recovery", 8: "--usb-media",
    9: "--test-product-link vibe", 10: "--test-product vibe", 11: "--test-common-apps",
    12: "--install-docker", 13: "--test-debian-upgrade", 14: "--network-test internet",
    15: "--kernel-recover", 16: "--docker-recover", 17: "--apt-recover", 18: "--encrypt-home",
    19: "--fixture-apps", 20: "--fixture-outage", 21: "--network-test virtual-wifi", 22: "--efi-repair",
}


def plan(root, arch, case):
    edition = "desktop" if case in (1, 3, 9, 11, 13, 18, 19, 20, 21, 24, 27, 29) else "core"
    desktop = edition == "desktop"
    args = ["install-vm.py", arch, "--profile", edition, "--test-first-use", *EXTRA.get(case, "").split()]
    image, checksum = media(root, arch, edition, b"original")
    folder = root / "out" / f"installed-{edition}-{arch}"
    disk = folder / "test.qcow2"
    if case == 23:
        image.unlink()
    if case == 24:
        checksum.unlink()
    if case == 25:
        image.write_bytes(b"modified")
    if case == 26:
        folder.mkdir()
        disk.write_bytes(b"keep")

    phases = []
    credentials = []

    def observe(*argv, **kw):
        cpu, profile, path, phase = argv[:4]
        assert (cpu, profile, path) == (arch, edition, folder)
        assert kw["network"] == "offline" and kw["fresh"] and kw["controller"] == "nvme"
        assert kw["password"] and not kw.get("apps")
        credentials.append(kw["password"])
        assert kw.get("cancel_setup", False) == (phase == "install")
        if phase == "install":
            assert argv[5:] == (desktop, False)
        assert kw.get("desktop_iso", False) == (desktop and phase == "recover")
        phases.append(phase)
        if ((case in (27, 28) and phase == "unchanged") or (case in (29, 30) and phase == "restored")):
            media(root, arch, edition, b"replacement")

    main = VM["main"]
    with (patch.dict(main.__globals__, ROOT=root, run=observe), patch.object(sys, "argv", args),
          patch("subprocess.run") as command, redirect_stderr(io.StringIO())):
        try:
            main()
        except SystemExit as error:
            assert error.code == 2 and not phases and not command.called
            return 0
        except (ValueError, FileExistsError, RuntimeError):
            if case == 26:
                assert disk.read_bytes() == b"keep" and not phases and not command.called
            elif case in (27, 28):
                assert phases == ["install", "installed", "unchanged"]
            elif case in (29, 30):
                assert phases == ["install", "installed", "unchanged", "recover", "restored"]
            else:
                assert not phases and not command.called
            return 0
    assert phases == ["install", "installed", "unchanged", "recover", "restored"]
    assert len(set(credentials)) == 1
    size = "24G" if desktop else "4G"
    assert [c.args[0] for c in command.call_args_list] == [
        ["qemu-img", "create", "-f", "qcow2", disk, size], ["qemu-img", "check", disk]]
    return 2 if desktop else 1


def stats(case):
    counters = ["0"] * (15 if case == 31 else 17)
    counters[0:4] = ["12", "8", "32768", "100"]
    if case == 33:
        counters = counters[:14]
    if case == 34:
        counters[0] = "unknown"
    if case == 35:
        counters[1] = "-1"
    if 36 <= case <= 41:
        counters[(4, 5, 6, 11, 12, 13)[case - 36]] = "1"
    try:
        guest.check_stats(" ".join(counters))
    except ValueError:
        return 0
    return 1


def check_report(arch, case):
    desktop = case == 43
    edition, size = ("desktop", 24576) if desktop else ("core", 4096)
    report = (f"Blasto OS | {edition} | {arch} | VM qemu\nBoot | uefi | optical\n"
              f"Disk | no partitions seen | nvme | {size} MiB | 512 byte sectors\n"
              "Graphics | virtio_gpu\nNetwork | none\n[preview] Check the model.\nRead-only.")
    plan = (f"Blasto OS {edition.title()}  |  /dev/nvme0n1  |  QEMU  |  {size} MiB\n"
            "This writes a new GPT with a 128 MiB EFI partition.\nA disk containing any data will be refused.")
    if 44 <= case <= 50:
        before, after = [(arch, "other"), ("optical", "usb"), ("nvme", "virtio_blk"), ("4096", "4097"),
                         ("[preview]", "[occupied]"), ("Read-only.", "BST-TARGET-NVME"),
                         ("512 byte", "4096 byte")][case - 44]
        report = report.replace(before, after)
    if 51 <= case <= 53:
        before, after = [("nvme0n1", "nvme1n1"), ("4096", "24576"), ("128 MiB", "132 MiB")][case - 51]
        plan = plan.replace(before, after)
    if case in (54, 55):
        plan += "\n" + ("INSTALL ALONGSIDE WINDOWS" if case == 54 else "UNSIGNED DEVELOPMENT BUILD")
    if case in (61, 62, 63):
        before, after = [("OS Core", "OS Desktop"), ("QEMU", ""), ("nvme0n1", "nvme0n12")][case - 61]
        plan = plan.replace(before, after)
    try:
        digest = guest.fingerprint(report, plan, arch, edition)
    except ValueError:
        return 0
    assert re.fullmatch("[0-9a-f]{64}", digest)
    assert digest != guest.fingerprint(report + " Changed", plan, arch, edition)
    assert digest != guest.fingerprint(report, plan + " Changed", arch, edition)
    return 2 if desktop else 1


def serial(arch, case):
    console = Mock()
    if case == 60:
        common_guest.welcome(console, "unchanged", b"FAIL")
        line = console.send.call_args.args[0]
        assert console.send.call_count == 1 and b"--first-login" in line and b"--gui" not in line
        assert b"! xwininfo" in line and b"-root" in line and b"blasto-common-apps-seen" in line
        return 1
    desktop = case in (57, 59)
    replies = [b"BLASTO_PREVIEW_OK " + b"0" * 64 + b"\r\n", b"BLASTO_CANCEL_OK",
               b"BLASTO_PREVIEW_OK " + (b"1" if case in (58, 59) else b"0") * 64 + b"\n"]

    def read(pattern):
        match = re.search(pattern, replies.pop(0))
        assert match
        return match

    console.wait.side_effect = read
    try:
        first_use.cancel(console, arch, "desktop" if desktop else "core", b" || failure")
        result = 2 if desktop else 1
    except RuntimeError:
        result = 0
    assert not replies
    before, middle, after = [call.args[0] for call in console.send.call_args_list]
    assert before == after
    for line, action in ((before, False), (middle, True)):
        _, command, data = line.split(b"\n", 2)
        assert command.endswith(b" || failure") and data.endswith(b"\nFIRSTUSE")
        assert (b" --cancel" in command) == action
        gui = action and desktop
        assert (b"--controller=nvme" in command) == gui
        script = "install-gui-guest.py" if gui else "first_use_guest.py"
        assert gzip.decompress(base64.b64decode(data.removesuffix(b"FIRSTUSE"))) == Path(__file__).with_name(script).read_bytes()
    return result


def measure(arch, case):
    with redirect_stdout(io.StringIO()):
        if case < 31:
            with TemporaryDirectory() as tmp:
                return plan(Path(tmp).resolve(), arch, case)
        if case < 42:
            return stats(case)
        if case < 56 or case >= 61:
            return check_report(arch, case)
        return serial(arch, case)
