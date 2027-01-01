"""Identify a live writable USB copy behind one QEMU full-speed hub."""
import inspect


def path_record(sysfs):
    """Run the same path walk in the guest and against test fixtures."""
    import re

    def require(value):
        if not value:
            raise ValueError("Unexpected USB hub path")

    def field(node, name):
        return (node / name).read_text(encoding="ascii").strip()

    def bound(node, bus, name):
        link = (node / "driver").resolve(strict=True)
        require(link == sysfs / "bus" / bus / "drivers" / name)
        return link.name

    drive = (sysfs / "block/sda").resolve(strict=True)
    require(drive.name == "sda" and drive.is_relative_to(sysfs / "devices"))
    interface, = (node for node in drive.parents if (node / "bInterfaceClass").is_file())
    device = interface.parent
    hub = device.parent
    root = hub.parent
    controller = root.parent
    require(re.fullmatch(r"usb[1-9][0-9]*", root.name))
    require(hub.name == root.name[3:] + "-1" and field(hub, "devpath") == "1")
    route = field(device, "devpath")
    require(device.name == hub.name + ".2" and route == "1.2")
    require(interface.name == device.name + ":1.0")
    require(field(interface, "bInterfaceClass") == "08" and field(hub, "bDeviceClass") == "09")
    speed = field(device, "speed")
    require(field(hub, "speed") == speed == "12")
    storage = bound(interface, "usb", "usb-storage")
    bridge = bound(hub / (hub.name + ":1.0"), "usb", "hub")
    host = bound(controller, "pci", "xhci_hcd")
    require(tuple(field(controller, key) for key in ("vendor", "device", "class")) ==
            ("0x1b36", "0x000d", "0x0c0330"))
    return " ".join(("BLASTO_HUB_PATH", host, bridge, route, storage, speed))


def probe():
    code = ("from pathlib import Path\n" + inspect.getsource(path_record) +
            "\nprint()\nprint(path_record(Path('/sys')))\n")
    return (b"set -e\ntest \"$(findmnt -nro SOURCE -M /run/live/media)\" = /dev/sda\n"
            b"python3 -IS - <<'BLASTOHUB'\n" + code.encode("ascii") + b"BLASTOHUB\n")
