"""Exercise Linux storage discovery on isolated QEMU hardware models."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from boot import boot

ROOT = Path(__file__).resolve().parents[1]
SHARE = Path(os.environ.get("QEMU_SHARE", "/usr/share"))
DEVICES = ("VIRTIO", "SCSI", "NVME", "SATA", "LSI", "SAS", "PVSCSI")
SIZE = 24 * 1024 * 1024


def require(value, error):
    if not value:
        raise ValueError(error)


def digest(file):
    require(not file.is_symlink() and file.is_file() and file.stat().st_size > 0, "Missing test input")
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fixtures(work):
    for name in DEVICES:
        path = work / (name + ".raw")
        with path.open("xb") as disk:
            disk.truncate(SIZE)
        subprocess.run(["mkfs.ext4", "-q", "-L", "BST-" + name, path], check=True,
                       timeout=30, stdin=subprocess.DEVNULL)


def inventory(work):
    return {name: digest(work / (name + ".raw")) for name in DEVICES}


def safe_path(path):
    # Paths form part of QEMU key-value options.
    require(path.resolve() == path and path.is_file(), "Use a local regular file")
    return str(path).replace(",", ",,")


def optical(arch, media, work, share, qmp):
    require(arch in ("amd64", "arm64"), "Unexpected architecture")
    iso = media / f"blasto-core-{arch}.iso"
    checks = iso.with_suffix(".iso.sha256")
    require(checks.is_file() and not checks.is_symlink() and
            checks.read_text() == f"{digest(iso)}  {iso.name}\n", "Missing or changed Core ISO")
    if arch == "amd64":
        machine, port = "q35", "ide-cd,drive=cd,bus=ide.0"
        emulator, accel = "qemu-system-x86_64", "tcg,thread=single"
        code, template = "OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd"
    else:
        machine, port = "virt", "scsi-cd,drive=cd,bus=optical.0"
        emulator, accel = "qemu-system-aarch64", "tcg"
        code, template = "AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"
    variables = work / "vars.fd"
    with variables.open("xb") as dest, (share / template).open("rb") as src:
        shutil.copyfileobj(src, dest)
    args = [emulator, "-machine", machine, "-cpu", "max", "-accel", accel, "-smp", "2", "-m", "1536",
            "-L", str(share / "qemu"), "-no-reboot", "-nodefaults", "-display", "none",
            "-serial", "stdio", "-monitor", "none", "-chardev", f"socket,id=control,fd={qmp}",
            "-mon", "chardev=control,mode=control",
            "-drive", f"if=pflash,format=raw,readonly=on,file={safe_path((share / code).resolve())}",
            "-drive", f"if=pflash,format=raw,file={safe_path(variables)}",
            "-drive", f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={safe_path(iso)}"]
    if arch == "arm64":
        args += ["-device", "virtio-scsi-pci,id=optical"]
    return args + ["-device", port + ",bootindex=1"]


def command(arch, media, work, share, qmp):
    args = optical(arch, media, work, share, qmp) + ["-nic", "none"]
    if arch == "arm64":
        args += ["-device", "ich9-ahci,id=ahci"]
    sata = "ide.1" if arch == "amd64" else "ahci.0"
    args += ["-device", "virtio-scsi-pci,id=vscsi",
             "-device", "lsi53c895a,id=lsi",
             "-device", "mptsas1068,id=sas,sas_address=0x5000000000000001",
             "-device", "pvscsi,id=pv"]
    devices = {"VIRTIO": "virtio-blk-pci", "SCSI": "scsi-hd,bus=vscsi.0", "NVME": "nvme",
               "SATA": "ide-hd,bus=" + sata, "LSI": "scsi-hd,bus=lsi.0",
               # Use a distinct nonzero WWN so the emulated SAS adapter can address its disk.
               "SAS": "scsi-hd,bus=sas.0,channel=0,scsi-id=1,lun=0,wwn=0x5000000000000101",
               "PVSCSI": "scsi-hd,bus=pv.0"}
    for name in DEVICES:
        path = work / (name + ".raw")
        require(path.stat().st_size == SIZE, "Unexpected test disk size")
        args += ["-drive", f"if=none,id={name},format=raw,snapshot=on,file={safe_path(path)}",
                 "-device", f"{devices[name]},drive={name},serial=BST-{name}"]
    return args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    require(os.geteuid() != 0, "Use an unprivileged build account")
    media = ROOT / "out" / args.arch
    require(media.is_dir() and media.resolve() == media, "Build the Core ISO first")
    modules = SHARE.parent / "lib/x86_64-linux-gnu/qemu"
    if "QEMU_SHARE" in os.environ and modules.is_dir():
        os.environ.setdefault("QEMU_MODULE_DIR", str(modules))
    with (media / "vm.lock").open("a") as lock, TemporaryDirectory(dir=ROOT / "out") as temp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        work = Path(temp)
        fixtures(work)
        before = inventory(work)
        report, _ = boot(args.arch, "live", args.timeout, probe=lambda fd: command(
            args.arch, media, work, SHARE, fd))
        missing = validate(args.arch, report.read_bytes().splitlines())
        require(inventory(work) == before, "A test filesystem changed")
        print(f"Verified {len(DEVICES) - len(missing)} drivers and all {len(DEVICES)} unchanged images on {args.arch}")
        if missing:
            print("Unsupported controller on this kernel", ", ".join(missing))


def validate(arch, lines):
    require(arch in ("amd64", "arm64"), "Unexpected architecture")
    seen = set()
    missing = []
    for line in lines:
        if not line.startswith(b"BLASTO_CONTROLLER"):
            continue
        fields = line.split()
        require(len(fields) == 2, "Invalid controller report")
        state, name = fields[0], fields[1].decode("ascii")
        require(name in DEVICES and name not in seen, "Unknown or repeated controller")
        if state == b"BLASTO_CONTROLLER_UNSUPPORTED":
            require(arch == "arm64" and name == "PVSCSI", "Required driver unavailable")
            missing.append(name)
        else:
            require(state == b"BLASTO_CONTROLLER", "Invalid controller result")
        seen.add(name)
    require(seen == set(DEVICES), "Incomplete controller report")
    return missing


if __name__ == "__main__":
    main()
