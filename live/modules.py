"""Read only the storage and boot media modules needed by the live initramfs."""
from pathlib import Path
import lzma
import subprocess
import sys

root, version, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
out.mkdir()
base = f"/usr/lib/modules/{version}"


def extract(commands):
    result = subprocess.run(["debugfs", "-f", "-", str(root)], text=True,
                            input="\n".join(commands) + "\n", capture_output=True, check=True)
    if "not found" in result.stderr:
        raise RuntimeError(result.stderr)


def name(path):
    return Path(path).name.split(".ko")[0].replace("-", "_")


extract([f"dump {base}/modules.{ext} {out}/{ext}" for ext in ["dep", "builtin"]])
builtins = {name(line) for line in (out / "builtin").read_text().splitlines()}
deps, files = {}, {}
for line in (out / "dep").read_text().splitlines():
    path, children = line.split(":")
    files[name(path)] = path
    deps[name(path)] = [name(child) for child in children.split()]

ordered = {}


def visit(module):
    if module in ordered or module in builtins:
        return
    for child in deps[module]:
        visit(child)
    ordered[module] = files[module]


# ext4 and jbd2 request crypto-crc32c via modules.softdep, outside modules.dep.
for entry in ("loop squashfs overlay isofs crc32c_generic ext4 virtio_pci virtio_blk virtio_scsi "
              "scsi_mod sr_mod sd_mod ahci nvme hv_vmbus hv_storvsc "
              "xhci_pci usbhid hid_generic usb_storage uas").split():
    visit(entry)
# Fusion MPT SAS and the older 53C895A need separate drivers before the
# root filesystem can supply any additional Debian kernel modules.
for entry in ("vmw_pvscsi", "mptspi", "mpt3sas", "ata_piix", "ehci_pci", "ohci_pci", "mptsas", "sym53c8xx"):
    if entry in files:
        visit(entry)

extract([f"dump {base}/{path} {out}/{module}.xz" for module, path in ordered.items()])
with (out / "load").open("w") as load:
    for module in ordered:
        source = out / (module + ".xz")
        target = out / (module + ".ko")
        target.write_bytes(lzma.decompress(source.read_bytes()))
        source.unlink()
        print(module, file=load)
for key in ("dep", "builtin"):
    (out / key).unlink()
