"""Read-only reports from synthetic Windows targets, with native Blasto advice."""
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest


ADVICE = ("", "[windows]", "[reservation]", "[cpu]", "[firmware]", "[physical]", "[platform]", "[media]",
          "[absent]", "[multiple]", "[readonly]", "[removable]", "[unknown]", "[sector]", "[occupied]",
          "[preview]", "[small]")


def measure(cpu, policy, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        sysfs, live = root / "sys", root / "live"
        kind = root / "target-kind"
        if case != 28:
            value = {24: b"", 25: b"windows", 26: b"windows\n\n", 27: b"\xff\n",
                     29: b"Windows\n", 30: b"windows\r\n", 31: b"other\n"}.get(case)
            kind.write_bytes(value if value is not None else b"blank\n" if 20 <= case <= 23 else b"windows\n")
        machine = {1: "kvm", 2: "parallels", 3: "microsoft", 4: "vmware", 5: "oracle",
                   6: "none", 7: "PRIVATE", 15: "vmware", 19: "parallels"}.get(case, "qemu")
        if case != 9:
            (sysfs / "firmware/efi").mkdir(parents=True)
        desktop = case in (1, 2, 3, 5, 15, 16, 21, 23, 32, 34)
        if desktop:
            start = live / "base/usr/bin/startlxqt"
            start.parent.mkdir(parents=True)
            start.touch()
        block = sysfs / "block"
        block.mkdir(parents=True)
        if case != 11:
            disk = block / "sda"
            (disk / "queue").mkdir(parents=True)
            if case != 17:
                size = 4096 if case in (22, 23) else 262144
                (disk / "size").write_text({33: "1", 34: "0", 35: "PRIVATE"}.get(case, str(size * 2048)))
            (disk / "ro").write_text("1" if case in (13, 32) else "0")
            (disk / "removable").write_text("1" if case in (14, 32) else "0")
            sector = {15: "4096", 16: "4096", 18: "0"}.get(case, "512")
            (disk / "queue/logical_block_size").write_text(sector)
            if case not in (15, 19, 22, 23, 36):
                (disk / "sda1").mkdir()
                (disk / "sda1/partition").write_text("1")
            if case == 12:
                (block / "sdb").mkdir()

        def observe(command, *args):
            return {"/usr/bin/dpkg": "PRIVATE" if case == 8 else cpu,
                    "/usr/bin/systemd-detect-virt": machine,
                    "/usr/bin/findmnt": {10: "iso9660 /dev/sr0 rw 11:0", 37: "iso9660 /dev/PRIVATE ro 8:0",
                                         38: ""}.get(case, "iso9660 /dev/sr0 ro 11:0")}[command]

        try:
            mode = guest.media_kind(kind)
        except (ValueError, FileNotFoundError):
            return 0
        if case == 39:
            try:
                guest.report(sysfs, live, observe, policy, kind="PRIVATE")
            except ValueError:
                return 0
            raise AssertionError("Accepted an invalid setup route")
        report = guest.report(sysfs, live, observe, policy, kind=mode)
        lines = report.splitlines()
        profile = "desktop" if desktop else "core"
        assert len(lines) == 7 and lines[0].startswith(f"Blasto OS | {profile} | ")
        assert "PRIVATE" not in report and "/dev/" not in report and "sda" not in report
        if mode == "windows":
            assert "blank" not in report.lower() and "new virtual disk" not in report.lower()
            assert "Windows reservation and host compatibility remain unverified." in lines[6]
            if lines[5].startswith("[windows]"):
                assert "blasto-install --preview" in lines[5] and "Windows wizard" in lines[5]
        else:
            assert "Windows" not in report and "Disk contents" in lines[6]
        return ADVICE.index(lines[5].split()[0])
