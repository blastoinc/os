"""Measure live VM reports with synthetic sysfs trees, no block devices and no root access."""
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest

RESULTS = ("", "[preview]", "[cpu]", "[firmware]", "[physical]", "[platform]", "[media]", "[absent]",
           "[multiple]", "[occupied]", "[readonly]", "[removable]", "[unknown]", "[sector]", "[small]", "[large]")


def measure(arch, policy, case):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        sysfs, live = base / "sys", base / "live"
        private = "PRIVATE_IDENTIFIER"
        display = "vmwgfx"
        machines = {1: "parallels", 2: "vmware", 3: "microsoft", 4: "oracle", 5: "kvm", 8: "none",
                    9: private, 36: "qemu\n" + private, 55: "none"}
        media = {10: "iso9660 /dev/sda ro", 11: "iso9660 /dev/sr0 rw", 12: "", 35: "ext4 /dev/sr0 ro",
                 38: f"iso9660 /dev/sr0{private} ro"}
        mount = media.get(case, f"iso9660 /dev/sr0 ro,relatime,{private}") + " 11:0"
        if case >= 40:
            mount = {50: "iso9660 /dev/sda1 ro 8:1", 51: "iso9660 /dev/sda rw 8:0",
                     52: "ext4 /dev/sda ro 8:0"}.get(case, "iso9660 /dev/sda ro,relatime 8:0")
        queries = {
            ("/usr/bin/dpkg", "--print-architecture"): private if case == 6 else arch,
            ("/usr/bin/systemd-detect-virt", "--vm"): machines.get(case, "qemu"),
            ("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media"): mount,
        }

        def observe(*args):
            return queries.pop(args)

        def attach(path, driver):
            path.mkdir(parents=True, exist_ok=True)
            name = sysfs / "bus/drivers" / driver
            name.mkdir(parents=True, exist_ok=True)
            (path / "driver").symlink_to(name)
            (path / "serial").write_text(private)

        if case != 7:
            (sysfs / "firmware/efi").mkdir(parents=True)
        if case in (24, 25):
            start = live / "base/usr/bin/startlxqt"
            start.parent.mkdir(parents=True)
            start.touch()
        for category, name, kind in (("drm", "card0", display), ("net", private, "hv_netvsc")):
            path = sysfs / "class" / category
            path.mkdir(parents=True)
            if category == "net" and case == 32:
                continue
            (path / name).mkdir()
            device = sysfs / "devices" / category / private
            attach(device, private if case == 28 else kind)
            (path / name / "device").symlink_to(device)
        block = sysfs / "block"
        if case != 33:
            block.mkdir()
            (block / "loop0").mkdir()
            (block / "sr0").mkdir()
        bus = {2: "nvme", 3: "hv_storvsc", 4: "ahci", 28: private, 37: "virtio_scsi"}.get(case, "virtio_blk")
        if case >= 40 and case != 54:
            adapter = sysfs / "devices/usb/host"
            if case != 47:
                attach(adapter, {41: "uas", 48: "ahci"}.get(case, "usb-storage"))
            medium = adapter / "block/sda"
            medium.mkdir(parents=True, exist_ok=True)
            (block / "sda").symlink_to(medium)
            if case != 53:
                (medium / "dev").write_text("8:16" if case == 49 else "8:0")
            (medium / "ro").write_text("0" if case == 46 else "1")
            (medium / "removable").write_text("0" if case == 45 else "1")
            if case == 43:
                (block / "sdb").mkdir()
        if case not in (13, 33, 42):
            device = sysfs / "devices/storage" / private
            disk = device / "block/drive"
            (disk / "queue").mkdir(parents=True)
            if case != 29:
                attach(device, bus)
            (block / {2: "nvme0n1", 3: "sda"}.get(case, "vda")).symlink_to(disk)
            if case == 14:
                (block / "sda").mkdir()
            if case in (15, 44):
                (disk / "vda1").mkdir()
                (disk / "vda1/partition").write_text("1")
            (disk / "ro").write_text({16: "1", 31: "2"}.get(case, "0"))
            (disk / "removable").write_text("1" if case == 17 else "0")
            size = {23: 4095, 24: 8191, 25: 8192, 26: 131072, 27: 131073}.get(case, 4096)
            if case != 18:
                blocks = {19: private, 20: "0", 21: "8388609", 39: "9" * 30}.get(case, str(2048 * size))
                (disk / "size").write_text(blocks)
            if case != 30:
                (disk / "queue/logical_block_size").write_text({22: "4096", 34: "0"}.get(case, "512"))
        text = guest.report(sysfs, live, observe, policy)
        assert not queries and private not in text and "/dev/" not in text and str(base) not in text
        lines = text.splitlines()
        assert len(lines) == 7 and "unverified" in lines[-1]
        if case in (40, 41, 42, 43, 44, 55):
            assert lines[1] == "Boot | uefi | usb"
        if case in (0, 2, 3, 4, 37, 40, 41):
            assert f" | {bus} | 4096 MiB | 512 byte sectors" in lines[2]
        if case in (28, 29):
            assert " | unknown | " in lines[2]
        assert lines[3] == "Graphics | " + ("unknown" if case == 28 else display)
        assert lines[4] == "Network | " + {28: "unknown", 32: "none"}.get(case, "hv_netvsc")
        if case in (23, 24):
            assert ("4096 MiB" if case == 23 else "8192 MiB") in lines[5]
        return RESULTS.index(lines[5].split()[0])
