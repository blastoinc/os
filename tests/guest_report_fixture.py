"""Measure live VM reports with synthetic sysfs trees, no block devices and no root access."""
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest
import target

RESULTS = ("", "[preview]", "[cpu]", "[firmware]", "[physical]", "[platform]", "[media]", "[absent]",
           "[multiple]", "[occupied]", "[readonly]", "[removable]", "[unknown]", "[sector]", "[small]", "[large]", "[model]")


def measure_model(arch, policy, case):
    # These are synthetic labels. Actual vendor VMs still require testing.
    observations = (
        (0, "parallels", "Virtual HDD", None, None),
        (0, "parallels", " Parallels Virtual HDD  ", None, None),
        (0, "parallels", "PRIVATE_IDENTIFIER", None, None),
        (0, "parallels", "Virtual HDD extra", None, None),
        (0, "parallels", "virtual hdd", None, None),
        (2, "vmware", "VMware Virtual S", "VMware, ", None),
        (2, "vmware", "VMware Virtual PRIVATE_IDENTIFIER", "VMware", None),
        (2, "vmware", "VMware Virtual NVMe Disk", None, None),
        (2, "vmware", "VMware Virtual S", "PRIVATE_IDENTIFIER", None),
        (2, "vmware", "Virtual HDD", "VMware", None),
        (3, "microsoft", "Virtual Disk", "Msft", None),
        (3, "microsoft", " Virtual Disk ", "Msft    ", None),
        (3, "microsoft", "Virtual Disk", "Other", None),
        (3, "microsoft", "Virtual Disk 1", "Msft", None),
        (4, "oracle", "VBOX HARDDISK", None, None),
        (4, "oracle", "VBOX HARDDISK PRIVATE_IDENTIFIER", None, None),
        (0, "unknown", "Virtual HDD", None, None),
        (0, "none", "Virtual Disk", "Msft", None),
        (0, "qemu", None, None, None),
        (0, "kvm", None, None, None),
        (14, "oracle", None, None, None),
        (15, "parallels", None, None, None),
        (16, "vmware", None, None, None),
        (17, "microsoft", None, None, None),
        (22, "parallels", None, None, None),
        (24, "parallels", None, None, None),
        (27, "vmware", None, None, None),
        (2, "vmware", "VMware Virtual\nPRIVATE_IDENTIFIER", "VMware", None),
        (2, "vmware", "VMware Virtual \u00b5", "VMware", None),
        (0, "parallels", "", None, None),
        (2, "vmware", "VMware Virtual " + "x" * 250, "VMware", None),
        (1, "parallels", "Virtual HDD", None, "link"),
        (1, "parallels", "Virtual HDD", None, "outside"),
        (25, "parallels", "Virtual HDD", None, None),
        (10, "oracle", "VBOX HARDDISK", None, None),
        (2, "vmware", "VMware Virtual\u001b[2J", "VMware", None),
    )
    scenario, machine, model, vendor, special = observations[case]
    return measure(arch, policy, scenario, identity=(machine, model, vendor, special))


def measure_scsi(arch, policy, case):
    # Pair a named transport with the existing synthetic disk state.
    observations = (
        (0, "sym53c8xx"), (0, "mptsas"), (2, "mptsas"), (16, "sym53c8xx"),
        (15, "mptsas"), (2, "sym53c8xx"), (16, "mptsas"), (15, "sym53c8xx"),
        (17, "sym53c8xx"), (17, "mptsas"), (0, "PRIVATE_IDENTIFIER"),
    )
    scenario, driver = observations[case]
    return measure(arch, policy, scenario, scsi=driver)


def measure(arch, policy, case, identity=None, *, scsi=None):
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
        if 40 <= case <= 55:
            mount = {50: "iso9660 /dev/sda1 ro 8:1", 51: "iso9660 /dev/sda rw 8:0",
                     52: "ext4 /dev/sda ro 8:0"}.get(case, "iso9660 /dev/sda ro,relatime 8:0")
        if identity:
            machines[case] = identity[0]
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
            if category == "drm" and case == 57:
                continue
            path.mkdir(parents=True)
            if category == "drm" and case >= 56 and case != 62:
                continue
            if category == "net" and case == 32:
                continue
            (path / name).mkdir()
            device = sysfs / "devices" / category / private
            attach(device, private if case == 28 else kind)
            (path / name / "device").symlink_to(device)
        if case >= 56:
            path = sysfs / "class/graphics"
            path.mkdir(parents=True)
            if case != 59:
                fb = path / ("fb1" if case == 61 else "fb0")
                fb.mkdir()
                device = sysfs / "devices/graphics" / private
                if case == 63:
                    device = base / "outside"
                attach(device, private if case == 58 else "efi-framebuffer")
                (fb / "device").symlink_to(device)
                if case == 60:
                    (path / "fb1").mkdir()
        block = sysfs / "block"
        if case != 33:
            block.mkdir()
            (block / "loop0").mkdir()
            (block / "sr0").mkdir()
        bus = scsi or {2: "nvme", 3: "hv_storvsc", 4: "ahci", 28: private, 37: "virtio_scsi"}.get(case, "virtio_blk")
        if 40 <= case <= 55 and case != 54:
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
            if scsi:
                attach(device, bus)
                device = device / "host2/target2:0:1/2:0:1:0"
            disk = device / "block/drive"
            (disk / "queue").mkdir(parents=True)
            if case != 29:
                attach(device, "sd" if scsi else bus)
            if identity:
                machine, model, vendor, special = identity
                attrs = device if special != "outside" else base / "other"
                attrs.mkdir(exist_ok=True)
                (disk / "device").symlink_to(attrs)
                for name, value in (("model", model), ("vendor", vendor)):
                    if value is not None:
                        field = attrs / name
                        if name == "model" and special == "link":
                            field.symlink_to(base / "named")
                        field.write_text(value + "\n", encoding="utf-8")
            label = "sda" if scsi else {2: "nvme0n1", 3: "sda"}.get(case, "vda")
            (block / label).symlink_to(disk)
            if case == 14:
                (block / "sda").mkdir()
            if case in (15, 44):
                part = disk / (label + "1")
                part.mkdir()
                (part / "partition").write_text("1")
            (disk / "ro").write_text({16: "1", 31: "2"}.get(case, "0"))
            (disk / "removable").write_text("1" if case == 17 else "0")
            size = {23: 4095, 24: 8191, 25: 8192, 26: 131072, 27: 131073}.get(case, 4096)
            if case != 18:
                blocks = {19: private, 20: "0", 21: "8388609", 39: "9" * 30}.get(case, str(2048 * size))
                (disk / "size").write_text(blocks)
            if case != 30:
                (disk / "queue/logical_block_size").write_text({22: "4096", 34: "0"}.get(case, "512"))
        if scsi:
            snapshot = guest.collect(sysfs, live, observe, policy)
            text = snapshot.text()
            label = "Driver unknown" if bus == private else bus
            fields = dict(snapshot.rows())
            assert label in fields["Disk"] and "4 GiB" in fields["Disk"] and "512-byte sectors" in fields["Disk"]
            assert private not in str(fields) and str(base) not in str(fields)
        else:
            text = guest.report(sysfs, live, observe, policy)
        assert not queries and private not in text and "/dev/" not in text and str(base) not in text
        lines = text.splitlines()
        assert len(lines) == 7 and "unverified" in lines[-1]
        if case in (40, 41, 42, 43, 44, 55):
            assert lines[1] == "Boot | uefi | usb"
        if scsi:
            assert target.storage_driver(disk, sysfs / "devices") == "unknown"
            if bus == private:
                bus = "unknown"
        if case in (0, 2, 3, 4, 37, 40, 41) or scsi:
            assert f" | {bus} | 4096 MiB | 512 byte sectors" in lines[2]
        if case in (28, 29):
            assert " | unknown | " in lines[2]
        expected = {28: "unknown", 56: "efi-framebuffer", 57: "efi-framebuffer", 58: "unknown",
                    59: "none", 60: "unknown", 61: "unknown", 63: "unknown"}
        assert lines[3] == "Graphics | " + expected.get(case, display)
        assert lines[4] == "Network | " + {28: "unknown", 32: "none"}.get(case, "hv_netvsc")
        if lines[5].startswith("[physical]"):
            assert "blasto-hw" in lines[5] and "Physical disk installation is unavailable" in lines[5]
        if case in (23, 24):
            assert ("4096 MiB" if case == 23 else "8192 MiB") in lines[5]
        if identity and lines[5].startswith(("[model]", "[preview]")):
            vm, model, vendor, special = identity
            fields = (model or "", vendor or "")
            if (vm in {"parallels", "vmware", "microsoft", "oracle"} and not special and
                    all(len(s) < 256 and s.isascii() and s.isprintable() for s in fields)):
                accepted = target.supported(vm, "sda", fields[0].strip(), fields[1].strip(), private)
                assert accepted == lines[5].startswith("[preview]")
        if "[model]" in lines[5]:
            label = {"microsoft": "Hyper-V", "vmware": "VMware", "parallels": "Parallels", "oracle": "VirtualBox"}
            assert label[machines[case]] in lines[5] and "model unconfirmed" in lines[2]
        assert "\x1b" not in text and "µ" not in text
        return RESULTS.index(lines[5].split()[0])
