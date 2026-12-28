"""Check the live advice on synthetic PCI and block devices. No host disks are used."""
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest


def controller(sysfs, case):
    if case == 4:
        return
    bus = sysfs / "bus/pci"
    listing = bus / "devices"
    listing.mkdir(parents=True)
    if case == 5:
        return
    address = "private" if case == 15 else "0000:00:03.0"
    path = listing / address
    if case == 21:
        path.symlink_to(path)
        return
    parent = sysfs / ("outside" if case == 12 else "devices/pci0000:00")
    node = parent / ("0000:00:04.0" if case == 14 else address)
    if case == 13:
        node = path
    else:
        path.symlink_to(node)
    if case == 22:
        return
    node.mkdir(parents=True)
    if case != 39:
        other = sysfs / "bus/usb"
        other.mkdir()
        (node / "subsystem").symlink_to(other if case == 8 else bus)
    (node / "serial").write_text("private")
    for name, value in (("vendor", "0x15ad"), ("device", "0x07c0")):
        if name == "device" and case == 18:
            continue
        field = node / name
        if (name, case) in (("vendor", 16), ("device", 17)):
            field.symlink_to(sysfs / "private")
        if name == "vendor":
            value = {6: "0x1af4", 19: "0x15ad\nprivate", 20: "15ad"}.get(case, value)
        elif case == 7:
            value = "0x0405"
        field.write_text(value + "\n")
    if case in (9, 10, 11):
        target = bus / ("other" if case == 10 else "vmw_pvscsi")
        if case != 11:
            target.mkdir()
        (node / "driver").symlink_to(target)
    if case == 38:
        (node / "driver").write_text("private")
    if case == 37:
        second = parent / "0000:00:01.0"
        second.mkdir()
        (listing / second.name).symlink_to(second)
        (second / "subsystem").symlink_to(bus)
        (second / "vendor").write_text("0x1234\n")


def disks(sysfs, case):
    mount = "iso9660 /dev/sr0 ro 11:0"
    if case == 23:
        return mount
    block = sysfs / "block"
    block.mkdir()
    (block / "sr0").mkdir()
    if case in (40, 41):
        mount = "iso9660 /dev/sda ro 8:0"
        host = sysfs / "devices/usb/host"
        medium = host / "block/sda"
        medium.mkdir(parents=True)
        (block / "sda").symlink_to(medium)
        driver = sysfs / "bus/drivers/usb-storage"
        driver.mkdir(parents=True)
        (host / "driver").symlink_to(driver)
        (medium / "dev").write_text("8:0")
        for name in ("ro", "removable"):
            (medium / name).write_text("1")
    if case in (24, 25, 26, 27, 28, 41):
        disk = block / "vda"
        (disk / "queue").mkdir(parents=True)
        (disk / "queue/logical_block_size").write_text("512")
        (disk / "size").write_text("50331648")
        (disk / "ro").write_text("1" if case == 26 else "0")
        (disk / "removable").write_text("0")
        if case == 25:
            (disk / "vda1").mkdir()
            (disk / "vda1/partition").write_text("1")
        if case == 27:
            (block / "vdb").mkdir()
    return "" if case == 32 else mount


def measure(arch, policy, case):
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        sysfs, live = root / "sys", root / "live"
        if case != 31:
            (sysfs / "firmware/efi").mkdir(parents=True)
        if case == 2:
            session = live / "base/usr/bin/startlxqt"
            session.parent.mkdir(parents=True)
            session.touch()
        controller(sysfs, case)
        machine = {0: "vmware", 2: "vmware", 3: "kvm", 28: "vmware", 30: "none",
                   33: "parallels", 34: "microsoft", 35: "oracle", 36: "private"}.get(case, "qemu")
        queries = {
            ("/usr/bin/dpkg", "--print-architecture"): arch,
            ("/usr/bin/systemd-detect-virt", "--vm"): machine,
            ("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media"):
                disks(sysfs, case)
        }
        kind = "windows" if case == 29 else "blank"
        result = guest.collect(sysfs, live, lambda *args: queries.pop(args), policy, kind=kind)
        title, message = result.summary()
        assert not queries and result.action in result.text().splitlines()
        assert result.action.endswith("] " + message)
        assert "private" not in str((result.text(), result.rows(), title, message))
        if result.action.startswith("[absent]"):
            assert title == "No virtual disk found" and result.disk == guest.Storage("absent")
            if "PVSCSI" in message:
                assert "no driver attached" in message and "NVMe in a new VM" in message
                return 2
            assert message == "No virtual disk detected. Check the controller and disk attachment."
            return 1
        codes = ("unknown", "preview", "occupied", "readonly", "multiple", "model",
                 "physical", "firmware", "media", "platform")
        assert "PVSCSI" not in result.text()
        return 3 + codes.index(result.action.split(" ", 1)[0][1:-1])
