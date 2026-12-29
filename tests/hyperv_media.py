"""Build a disposable UEFI optical-drive test with the Blasto OS Debian kernel.

The Linux job transfers an empty layout and our own test script. Only the
Windows job needs Debian packages. No guest image or installer is uploaded.
"""
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import argparse
import lzma
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
VERSION = "6.12.122+deb13-amd64"
KERNEL = f"linux-image-{VERSION}_6.12.122-1_amd64.deb"
KERNEL_SHA = "0a8bcdd2e6177a15a3226a1e0e51b9b2d1d7b8f7a4c803fbcf934534f94350f1"
GRUB = "grub-efi-amd64-signed_1+2.12+9+deb13u4_amd64.deb"
BUSY = "busybox-static_1.37.0-6+b9_amd64.deb"
# Use the same SCSI and ISO drivers as live/modules.py. QEMU uses AHCI.
DRIVERS = {
    "drivers/scsi/scsi_common": 17591, "drivers/scsi/scsi_mod": 692934,
    "drivers/cdrom/cdrom": 161591, "drivers/scsi/sr_mod": 75766, "fs/isofs/isofs": 106934,
    "drivers/hv/hv_vmbus": 408822, "drivers/scsi/scsi_transport_fc": 238360,
    "drivers/scsi/hv_storvsc": 84694, "drivers/ata/libata": 988966,
    "drivers/ata/libahci": 152127, "drivers/ata/ahci": 149486,
}
SLOTS = {"kernel": 12199872, "grub": 2328000, "busybox": 2024544,
         **{p.split("/")[-1]: n for p, n in DRIVERS.items()}}
MAX_SIZE = 40 * 1024**2
TOKEN = b"BLASTO_DVD_PROBE_CHALLENGE_HERE!"
CONFIG = b"""serial --unit=0 --speed=115200
terminal_output console serial
if search --no-floppy --label --set=root BLASTO_GUEST_DVD; then
    echo BLASTO_DVD_GRUB
    linux /blasto/vmlinuz console=tty0 console=ttyS0,115200 quiet panic=30
    initrd /blasto/initrd
    boot
fi
echo BLASTO_DVD_ERROR
"""


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def packages():
    rows = (ROOT / "evidence/drivers/wireless-inputs.csv").read_text().splitlines()
    require(f"{KERNEL},amd64,{KERNEL_SHA}" in rows, "Expected the recorded Debian kernel")

    def pin(path, name):
        lines = (ROOT / path).read_text().splitlines()
        (digest, rel), = [s.split("  ") for s in lines if s.endswith("/" + name)]
        require(re.fullmatch(r"[0-9a-f]{64}", digest) and rel.startswith("pool/main/"), "Debian pin")
        return "debian/" + rel, digest

    return [
        (f"debian-security/pool/updates/main/l/linux-signed-amd64/{KERNEL}", KERNEL_SHA, 108794644,
         {f"./boot/vmlinuz-{VERSION}": "kernel",
          **{f"./usr/lib/modules/{VERSION}/kernel/{p}.ko.xz": p.split("/")[-1] for p in DRIVERS}}),
        (*pin("tests/secure-boot.sha256", GRUB), 1363612,
         {"./usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed": "grub"}),
        (*pin("live/boot.sha256", BUSY), 955316, {"./usr/bin/busybox": "busybox"}),
    ]


def fetch(path, size):
    url = "https://deb.debian.org/" + path
    with urllib.request.urlopen(url, timeout=90) as r:
        require(r.geturl() == url and r.status == 200, "Expected Debian archive")
        return r.read(size + 1)


def payload(raw, digest, size, members):
    # Inspect only these digest-pinned files. Never extract paths or execute scripts.
    require(len(raw) == size and sha256(raw).hexdigest() == digest, "Debian checksum")
    archive = BytesIO(raw)
    require(archive.read(8) == b"!<arch>\n", "Debian format")
    for expected in (b"debian-binary", b"control.tar.xz", b"data.tar.xz"):
        header = archive.read(60)
        require(header[:16].rstrip() == expected and header[58:] == b"\x60\n", "Debian member")
        length = int(header[48:58])
        require(0 < length <= size - archive.tell(), "Debian length")
        if expected != b"data.tar.xz":
            archive.seek(length + length % 2, 1)
    result = {}
    with tarfile.open(fileobj=archive, mode="r|xz") as tar:
        for item in tar:
            if item.name not in members:
                continue
            key = members[item.name]
            require(item.isreg() and key not in result, "Expected a regular file once")
            data = tar.extractfile(item).read()
            if item.name.endswith(".xz"):
                data = lzma.decompress(data)
            require(len(data) == SLOTS[key], "Unexpected file size")
            result[key] = data
    require(set(result) == set(members.values()), "Missing Debian files")
    return result


def placeholder(key):
    header = ("blasto-image-slot/" + key + "\n").encode("ascii")
    return header.ljust(SLOTS[key], b"\0")


def command(*args, cwd=None, data=None):
    return subprocess.run(args, cwd=cwd, input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=45, check=True).stdout


def layout(work):
    """Create a small portable template with xorriso, FAT and an uncompressed initramfs."""
    root = work / "early"
    iso = work / "iso"
    efi = work / "efi.img"
    for d in ("bin", "dev", "proc", "sys", "modules", "dvd"):
        (root / d).mkdir(parents=True)
    for d in ("blasto", "boot/grub"):
        (iso / d).mkdir(parents=True)
    (root / "init").write_bytes(Path(__file__).with_name("hyperv-init").read_bytes())
    (root / "init").chmod(0o755)
    (root / "bin/busybox").write_bytes(placeholder("busybox"))
    (root / "bin/busybox").chmod(0o755)
    (root / "bin/sh").symlink_to("busybox")
    for p in DRIVERS:
        key = p.split("/")[-1]
        (root / "modules" / (key + ".ko")).write_bytes(placeholder(key))
    files = [p.relative_to(root).as_posix() for p in root.rglob("*")]
    cpio = command("cpio", "--null", "-o", "-H", "newc", "--owner=0:0", "--reproducible",
                   cwd=root, data=("\0".join(sorted(files)) + "\0").encode("ascii"))
    (iso / "blasto/initrd").write_bytes(cpio)
    (iso / "blasto/vmlinuz").write_bytes(placeholder("kernel"))
    (iso / "blasto/trial").write_bytes(TOKEN)
    (iso / "boot/grub/grub.cfg").write_bytes(CONFIG)
    (work / "loader").write_bytes(placeholder("grub"))
    command("mkfs.vfat", "-C", efi, "16384")
    command("mmd", "-i", efi, "::EFI", "::EFI/BOOT")
    command("mcopy", "-i", efi, work / "loader", "::EFI/BOOT/BOOTX64.EFI")
    command("xorriso", "-as", "mkisofs", "-quiet", "-V", "BLASTO_GUEST_DVD", "-R",
            "-append_partition", "2", "0xef", efi, "-appended_part_as_gpt",
            "-e", "--interval:appended_partition_2:all::", "-no-emul-boot",
            "-o", work / "layout.iso", iso)
    return (work / "layout.iso").read_bytes()


def encode(template):
    require(len(template) < MAX_SIZE and template.count(TOKEN) == 1, "DVD layout")
    for k in SLOTS:
        require(template.count(placeholder(k)) == 1, "Missing or duplicate slot")
    data = b64encode(lzma.compress(template, preset=3)).decode("ascii")
    require(len(data) <= 24000, "Oversize template")
    return data, sha256(template).hexdigest()


def decode(data, digest):
    require(0 < len(data) <= 24000, "Template size")
    loader = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024**2)
    iso = loader.decompress(b64decode(data, validate=True), max_length=MAX_SIZE)
    require(loader.eof and not loader.unused_data and len(iso) < MAX_SIZE, "Template stream")
    require(sha256(iso).hexdigest() == digest, "Template checksum")
    return iso


def assemble(template, token, reader=fetch):
    require(re.fullmatch("[a-f0-9]{32}", token) and len(TOKEN) == 32 and template.count(TOKEN) == 1,
            "Expected one fresh challenge")
    parts = {}
    for path, digest, size, members in packages():
        parts.update(payload(reader(path, size), digest, size, members))
    require(set(parts) == set(SLOTS), "Incomplete guest")
    result = bytearray(template)
    for key, blob in parts.items():
        field = placeholder(key)
        start = template.find(field)
        require(start >= 0 and template.count(field) == 1, "Layout mismatch")
        result[start:start+len(blob)] = blob
    offset = template.index(TOKEN)
    result[offset:offset+32] = token.encode("ascii")
    require(len(result) == len(template), "Changed DVD size")
    return result


def verify(raw, token):
    """Require an ordered, single-boot report with the value read from this DVD."""
    require(len(raw) <= 128 * 1024 and re.fullmatch("[a-f0-9]{32}", token), "Invalid guest evidence")
    status = []
    for line in raw.splitlines():
        if line.startswith((b"BLASTO_DVD ", b"BLASTO_DVD_AMD64_UEFI")):
            status.append(line)
    stops = ("proc sysfs arch model vendor mount writable path bus scsi driver marker length invalid unmount").split()
    for name in stops + list(SLOTS):
        if b"BLASTO_DVD " + name.encode("ascii") in status:
            raise ValueError("Guest stopped at " + name)
    require(status == [b"BLASTO_DVD_AMD64_UEFI", b"BLASTO_DVD hyperv " + token.encode("ascii")],
            "Missing or mismatched Hyper-V DVD response")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("layout")
    build = sub.add_parser("build")
    build.add_argument("path", type=Path)
    build.add_argument("token")
    check = sub.add_parser("verify")
    check.add_argument("token")
    args = parser.parse_args()
    if args.mode == "layout":
        with tempfile.TemporaryDirectory() as temp:
            data, sha = encode(layout(Path(temp)))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as out:
            out.write(f"layout={data}\nsha={sha}\n")
    elif args.mode == "verify":
        verify(sys.stdin.buffer.read(128 * 1024 + 1), args.token)
        print("Verified UEFI amd64, hv_storvsc and the read-only ISO challenge.")
    else:
        image = assemble(decode(os.environ["DVD_LAYOUT"], os.environ["DVD_SHA"]), args.token)
        with args.path.open("xb") as f:
            f.write(image)
        print(sha256(image).hexdigest())


if __name__ == "__main__":
    main()
