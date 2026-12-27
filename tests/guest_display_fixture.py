"""Read the driver in an isolated guest device tree and check the disk decision independently."""
from os.path import relpath
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest

DISPLAYS = ("unknown", "virtio_gpu", "vmwgfx", "virtio_gpu, vmwgfx")


def display_tree(sysfs, case):
    """Model a PCI transport with a child GPU, independently of the test host."""
    root = sysfs / "devices" if case != 13 else sysfs.parent / "other"
    parent = root / "pci/slot"
    parent.mkdir(parents=True)

    def bind(node, bus, driver):
        dest = sysfs / "bus" / bus / "drivers" / driver
        dest.mkdir(parents=True, exist_ok=True)
        (node / "driver").symlink_to(relpath(dest, node) if case == 23 else dest)

    def card(name, device):
        entry = sysfs / "class/drm" / name
        entry.mkdir(parents=True)
        (entry / "device").symlink_to(relpath(device, entry) if case == 23 else device)

    card("card10" if case == 1 else "card0", parent)
    if case == 15:
        bind(parent, "pci", "vmwgfx")
    elif case != 14:
        bind(parent, "other" if case == 17 else "pci", "other" if case == 11 else "virtio-pci")
    if case == 16:
        other = root / "pci/extra"
        other.mkdir()
        bind(other, "pci", "vmwgfx")
        card("card1", other)
    if case == 14:
        output = root / "firmware"
        fb = sysfs / "class/graphics/fb0"
        output.mkdir()
        bind(output, "platform", "efi-framebuffer")
        fb.mkdir(parents=True)
        (fb / "device").symlink_to(output)
    if case == 2:
        return
    if case in (12, 22):
        parent = root / "pci/neighbor"
        parent.mkdir()
        bind(parent, "pci", "virtio-pci")
        if case == 22:
            network = sysfs / "class/net/test"
            network.mkdir()
            (network / "device").symlink_to(parent)
    if case == 21:
        parent = parent / "bridge"
    node = parent / {1: "virtio18", 8: "virtio0-other", 20: "virtio\u0661"}.get(case, "virtio0")
    if case == 5:
        (parent / "virtio0").symlink_to(root / "elsewhere")
        node = root / "elsewhere"
    node.mkdir(parents=True)
    if case == 3:
        (sysfs / "bus/virtio/drivers/virtio_gpu").mkdir(parents=True)
    elif case == 9:
        (node / "driver").symlink_to(sysfs / "bus/virtio/drivers/virtio_gpu")
    elif case == 18:
        (node / "driver").symlink_to("driver")
    elif case == 19:
        (node / "driver").mkdir()
    else:
        bind(node, "other" if case == 10 else "virtio", "virtio_net" if case == 4 else "virtio_gpu")
    if case in (6, 7):
        extra = parent / "virtio1"
        extra.mkdir()
        if case == 6:
            bind(extra, "virtio", "virtio_gpu")


def measure(arch, policy, case):
    with TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        sysfs, live = base / "sys", base / "live"
        for path in ("firmware/efi", "class/net", "block/sr0"):
            (sysfs / path).mkdir(parents=True)
        display_tree(sysfs, case)
        queries = {
            ("/usr/bin/dpkg", "--print-architecture"): arch,
            ("/usr/bin/systemd-detect-virt", "--vm"): "qemu",
            ("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media"): "iso9660 /dev/sr0 ro 11:0",
        }

        text = guest.report(sysfs, live, lambda *cmd: queries.pop(cmd), policy)
        lines = text.splitlines()
        assert not queries and len(lines) == 7 and lines[5].startswith("[absent] ")
        assert str(base) not in text and "virtio-pci" not in text
        assert lines[4] == ("Network | unknown" if case == 22 else "Network | none")
        assert lines[3].startswith("Graphics | ")
        return DISPLAYS.index(lines[3].removeprefix("Graphics | "))
