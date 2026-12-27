"""Match a removable QEMU boot to the controller bound to the live USB drive."""

# Linux host controller driver, interface driver, negotiated Mbit/s and PCI identity.
CONTROLLERS = {
    "qemu-xhci": b"xhci_hcd usb-storage 5000 0x1b36 0x000d 0x0c0330",
    "nec-usb-xhci": b"xhci_hcd usb-storage 5000 0x1033 0x0194 0x0c0330",
    "usb-ehci": b"ehci-pci usb-storage 480 0x8086 0x24cd 0x0c0320",
}

# Run as the existing live guest user. Keep the observation independent of the requested model.
PROBE = b"""set -e
test "$(findmnt -nro SOURCE -M /run/live/media)" = /dev/sda
test "$(ls /sys/class/net)" = lo
python3 -IS - <<'BLASTO_BUS'
from pathlib import Path

drive = Path("/sys/block/sda").resolve(strict=True)
interface, = (p for p in drive.parents if (p / "bInterfaceClass").exists())
device = interface.parent
bus = device.parent
if not bus.name.startswith("usb") or not bus.name[3:].isdigit():
    raise ValueError("Expected one emulated USB drive on a root bus")
pci = bus.parent
def read(node):
    return node.read_text().strip()
def driver(node):
    return (node / "driver").resolve(strict=True).name
print()
print("BLASTO_USB_PATH", driver(pci), driver(interface), read(device / "speed"),
      read(pci / "vendor"), read(pci / "device"), read(pci / "class"))
BLASTO_BUS
"""


def select(controller):
    if controller not in CONTROLLERS:
        raise ValueError("Use qemu-xhci, nec-usb-xhci or usb-ehci")
    return controller


def observed(data, controller):
    expected = CONTROLLERS[select(controller)]
    records = [line for line in data.splitlines()
               if line.startswith((b"BLASTO_MEDIA ", b"BLASTO_USB_PATH", b"BLASTO_USB_READY"))]
    return records == [b"BLASTO_MEDIA /dev/sda", b"BLASTO_USB_PATH " + expected, b"BLASTO_USB_READY"]
