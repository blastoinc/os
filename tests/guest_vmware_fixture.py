"""Match the live and privileged model checks against a private synthetic sysfs tree."""
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest
import target


CASES = (
    "direct", "padding", "second", "bridge", "intel", "qemu", "pvscsi", "wrong-class", "no-driver",
    "scsi-driver", "driver-elsewhere", "no-vendor", "no-device", "no-class", "link-id",
    "oversized-id", "vendor-text", "device-text", "subsystem", "pci-subsystem", "pci-address",
    "pci-link", "no-listing", "no-controller-link", "no-namespace-link", "different-controller",
    "no-class-link", "fabrics", "no-transport", "wrong-number", "not-direct", "alias", "outside",
    "model-suffix", "model-lower", "model-link", "model-too-long", "wrong-owner", "blank-field",
    "dangling-field", "vendor-loop", "conflicting-model", "conflicting-vendor", "missing-model",
    "physical", "other-vm", "unknown-vm", "readonly", "removable", "occupied", "sector", "small",
    "without-pci-tree", "empty-system-class", "broken-bus", "replaced-driver",
)
MODEL = "VMware Virtual NVMe Disk"
PRIVATE = "TEST_PRIVATE_DATA"


def namespace(root, case):
    devices = root / "devices"
    bus = root / "bus/pci"
    slot = "invalid" if case == "pci-address" else "0000:01:00.0"
    start = root / "outside" if case == "outside" else devices
    if case == "bridge":
        start = start / "pci0000:00/0000:00:1a.0"
    pci = start / slot
    index = "nvme2" if case == "second" else "nvme0"
    name = index + ("n17" if case == "second" else "n1")
    place = "non-nvme" if case == "without-pci-tree" else "nvme"
    controller = pci / place / ("nvme1" if case == "wrong-number" else index)
    folder = controller / "branch" if case == "not-direct" else controller
    disk = folder / ("nvme0n2" if case == "alias" else name)

    for d in (root / "firmware/efi", root / "block", root / "class/nvme", disk / "queue",
              bus / "drivers/nvme", bus / "devices", devices):
        d.mkdir(parents=True, exist_ok=True)
    (root / "block" / name).symlink_to(disk)
    if case != "no-namespace-link":
        (disk / "device").symlink_to(pci if case == "different-controller" else controller)
    if case != "no-class-link":
        (root / "class/nvme" / controller.name).symlink_to(controller)
    if case != "no-controller-link":
        (controller / "device").symlink_to(pci)
    if case != "empty-system-class":
        (controller / "subsystem").symlink_to(bus if case == "subsystem" else root / "class/nvme")
    (pci / "subsystem").symlink_to(root / "bus" if case == "pci-subsystem" else bus)
    listed = bus / "devices" / slot
    if case != "no-listing":
        listed.symlink_to({"pci-link": devices, "broken-bus": listed}.get(case, pci))
    if case != "no-driver":
        driver = {"scsi-driver": bus / "drivers/virtio_scsi",
                  "driver-elsewhere": root / "other/nvme"}.get(case, bus / "drivers/nvme")
        driver.mkdir(parents=True, exist_ok=True)
        (pci / "driver").symlink_to(driver)

    def field(path, value):
        path.write_text(value + "\n", encoding="ascii")

    if case != "no-vendor":
        field(pci / "vendor", {"intel": "0x8086", "qemu": "0x1b36", "oversized-id": "0x15ad" + " " * 256,
                               "vendor-text": "0x15ad\n" + PRIVATE}.get(case, "0x15ad"))
    if case != "no-device":
        if case == "link-id":
            (pci / "device").symlink_to(root / "copy-id")
        field(pci / "device", {"pvscsi": "0x07c0", "qemu": "0x0010",
                               "device-text": "0x07f0-extra"}.get(case, "0x07f0"))
    if case != "no-class":
        field(pci / "class", "0x010601" if case == "wrong-class" else "0x010802")
    if case != "no-transport":
        field(controller / "transport", "tcp" if case == "fabrics" else "pcie")
    if case == "model-link":
        (controller / "model").symlink_to(root / "copy-model")
    model = {"padding": MODEL + "  ", "model-suffix": MODEL + PRIVATE, "model-lower": MODEL.lower(),
             "model-too-long": MODEL + " " * 256}.get(case, MODEL)
    field(controller / "model", model)
    field(controller / "serial", PRIVATE)
    owner = controller / "vendor"
    if case in ("blank-field", "wrong-owner"):
        field(owner, "" if case == "blank-field" else "Other")
    if case in ("dangling-field", "vendor-loop"):
        owner.symlink_to(owner if case == "vendor-loop" else root / "missing")
    field(disk / "ro", str(int(case == "readonly")))
    field(disk / "removable", str(int(case == "removable")))
    field(disk / "size", str(2048 * (1024 if case == "small" else 4096)))
    field(disk / "queue/logical_block_size", "4096" if case == "sector" else "512")
    if case == "occupied":
        (disk / (name + "p1")).mkdir()
        field(disk / (name + "p1") / "partition", "1")
    return name, pci, model.strip()


def measure(arch, policy, index):
    case = CASES[index]
    machine = {"physical": "none", "other-vm": "parallels", "unknown-vm": "unknown"}.get(case, "vmware")

    def observe(cmd, *args):
        return {"dpkg": arch, "systemd-detect-virt": machine,
                "findmnt": "iso9660 /dev/sr0 ro 11:0"}[Path(cmd).name]

    with TemporaryDirectory() as folder:
        root = Path(folder) / "sys"
        name, pci, model = namespace(root, case)
        snapshot = guest.collect(root, Path(folder) / "live", observe, policy)
        text = snapshot.text()
        assert all(secret not in text for secret in (PRIVATE, MODEL, str(root), "0x15ad", "0x07f0"))
        if case == "replaced-driver":
            (pci / "driver").unlink()
        model = {"missing-model": "", "conflicting-model": "Other"}.get(case, model)
        vendor = "Other" if case in ("conflicting-vendor", "wrong-owner") else ""
        matched = target.supported(machine, name, model, vendor, PRIVATE, sysfs=root)
        result = (snapshot.action.split()[0], matched)
        return (("[model]", False), ("[preview]", True), ("[preview]", False),
                ("[physical]", False), ("[platform]", False), ("[readonly]", True),
                ("[removable]", True), ("[occupied]", True), ("[sector]", True),
                ("[small]", True)).index(result)
