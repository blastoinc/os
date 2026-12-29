"""Inspect driver files in a locally built standard ISO without booting or mounting it."""
import argparse
import gzip
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "release"))
import preview
from audit import read
from inventory import capture, records
from source import require

# Driver names in /sys/module normalize hyphens to underscores.
GROUPS = {
    "storage": "nvme ahci ata_piix uas usb_storage sd_mod sr_mod xhci_pci",
    "virtio": "virtio_pci virtio_blk virtio_scsi virtio_net virtio_gpu virtio_input",
    "hyperv": "hv_vmbus hv_storvsc hv_netvsc hyperv_keyboard hyperv_fb hyperv_drm",
    "vmware": "vmw_pvscsi vmxnet3 vmwgfx mptspi mpt3sas",
    "ethernet": "e1000 e1000e igb igc r8169 r8152",
    "wireless": "iwlwifi ath10k_pci ath11k_pci rtw88_pci rtw89_pci mt7921e brcmfmac btusb",
    "graphics": "i915 xe amdgpu nouveau bochs",
    "input": "usbhid hid_generic i2c_hid_acpi hid_multitouch",
    "sound": "snd_hda_intel snd_usb_audio",
}
DRIVERS = {name for group in GROUPS.values() for name in group.split()}


def kernel_version(packages, arch):
    names = [p.name.removeprefix("linux-image-") for p in packages
             if p.arch == arch and re.fullmatch(r"linux-image-[0-9][0-9a-zA-Z.+~-]+-" + arch, p.name)]
    require(len(names) == 1, "Expected one Debian kernel for the selected CPU")
    return names[0]


def index(builtins, dependencies, names=DRIVERS):
    result = {}
    for builtin, rows in ((True, builtins), (False, dependencies)):
        for row in rows.splitlines():
            path, sep, _ = row.partition(":")
            require(bool(sep) != builtin, "Unexpected kernel driver index")
            name = path.split("/")[-1].split(".ko", 1)[0].replace("-", "_")
            if name not in names:
                continue
            require(re.fullmatch(r"kernel/(?:[A-Za-z0-9_+.-]+/)*[A-Za-z0-9_+-]+\.ko(?:\.xz)?", path)
                    and not {".", ".."}.intersection(path.split("/")), "Unexpected driver path")
            require(name not in result, "Ambiguous driver index for " + name)
            result[name] = None if builtin else path
    return result


def live_modules(names, order):
    names = names.splitlines()
    require(order and len(order) == len(set(order)) and
            all(re.fullmatch(r"[A-Za-z0-9_]+", n) for n in order), "Invalid early module list")
    files = [p for p in names if p.startswith("modules/") and p.endswith(".ko")]
    require(sorted(files) == sorted("modules/" + n + ".ko" for n in order),
            "Early module files disagree with the load list")
    return set(order)


def classify(name, arch, kernel, entries, early, fetch, initial):
    if name not in entries:
        require(name not in early, "Unindexed early module " + name)
        return "absent"
    path = entries[name]
    if path is None:
        require(name not in early, "Built-in also listed as a loadable module")
        return "built-in"
    data = fetch(path)
    if path.endswith(".xz"):
        data = lzma.decompress(data)
    cpu = {"amd64": 62, "arm64": 183}[arch]
    require(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01" and
            int.from_bytes(data[16:18], "little") == 1 and int.from_bytes(data[18:20], "little") == cpu,
            "Unexpected module CPU or format for " + name)
    require(b"vermagic=" + kernel.encode("ascii") + b" " in data, "Mismatched module kernel for " + name)
    require(b"\0name=" + name.encode("ascii") + b"\0" in data, "Mismatched module name for " + name)
    if name in early:
        require(initial(f"modules/{name}.ko") == data, "Early module differs for " + name)
        return "early"
    return "module"


def check(arch, profile, *, installed=False):
    folder = ROOT / "out" / (arch if profile == "core" else f"desktop-{arch}")
    iso = folder / f"blasto-{profile}-{arch}.iso"
    sha = iso.with_suffix(".iso.sha256")
    require(os.geteuid() != 0 and folder.resolve() == folder and
            all(f.is_file() and not f.is_symlink() for f in (iso, sha)),
            "Use the local standard build and checksum as an ordinary user")
    digest = preview.digest(iso)
    require(sha.read_bytes() == f"{digest}  {iso.name}\n".encode("ascii"), "ISO checksum mismatch")
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        image = preview.extract(iso, arch, profile, work)
        (work / "status").write_bytes(read(image, "/var/lib/dpkg/status"))
        packages = records(work, arch)
        kernel = kernel_version(packages, arch)
        require(read(image, "/boot/vmlinuz-" + kernel) == (work / "media/vmlinuz").read_bytes(),
                "Boot kernel differs from the filesystem")
        initrd = gzip.decompress((work / "media/initrd").read_bytes())

        def initial(path):
            return capture("cpio", "-i", "--quiet", "--to-stdout", path, stdin=initrd)

        def fetch(path):
            return read(image, f"/usr/lib/modules/{kernel}/{path}")

        names = capture("cpio", "-it", "--quiet", stdin=initrd).decode()
        require(names.splitlines().count("modules/load") == 1, "Expected a unique module load list")
        early = live_modules(names, initial("modules/load").decode().splitlines())
        entries = index(fetch("modules.builtin").decode(), fetch("modules.dep").decode())
        drivers = {name: classify(name, arch, kernel, entries, early, fetch, initial) for name in sorted(DRIVERS)}
        report = {"arch": arch, "profile": profile, "iso_sha256": digest, "kernel": kernel, "drivers": drivers,
                  "firmware_packages": [p.name for p in packages if p.name.startswith("firmware-")],
                  "device_tests": "untested"}
        if installed:
            import installed_drivers
            report["installed_boot"] = installed_drivers.inspect(
                arch, kernel, read(image, "/boot/initrd.img-" + kernel), fetch)
        require(preview.digest(iso) == digest, "The ISO changed during inspection")
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("profile", choices=("core", "desktop"))
    parser.add_argument("--installed", action="store_true",
                        help="Also check storage drivers in the Debian initramfs copied to disk")
    options = parser.parse_args()
    try:
        print(json.dumps(check(options.arch, options.profile, installed=options.installed), sort_keys=True, indent=2))
    except (OSError, ValueError, EOFError, lzma.LZMAError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cannot inspect the kernel files. {exc}")
