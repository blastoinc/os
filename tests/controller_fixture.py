"""Measure the actual command builder without starting a VM for every case."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import controller_probe as probe


def report(arch, case):
    lines = [b"BLASTO_CONTROLLER " + name.encode() for name in probe.DEVICES]
    if case in (19, 20):
        arch = "arm64" if case == 19 else "amd64"
        lines[-1] = b"BLASTO_CONTROLLER_UNSUPPORTED PVSCSI"
    elif case == 21:
        lines[2] = b"BLASTO_CONTROLLER_UNSUPPORTED NVME"
    elif case == 22:
        lines.pop()
    elif case == 23:
        lines.append(lines[0])
    elif case == 24:
        lines[1] = b"BLASTO_CONTROLLER"
    elif case == 25:
        lines[1] = b"BLASTO_CONTROLLER UNKNOWN"
    elif case == 26:
        lines[1] = b"BLASTO_CONTROLLER_UNKNOWN SCSI"
    elif case in (27, 28, 29, 30, 31, 32):
        name = b"LSI" if case % 2 else b"SAS"
        line = b"BLASTO_CONTROLLER " + name
        if case <= 28:
            lines.remove(line)
        elif case <= 30:
            lines[lines.index(line)] = b"BLASTO_CONTROLLER_UNSUPPORTED " + name
        else:
            lines.append(line)
    try:
        missing = probe.validate(arch, lines)
    except ValueError:
        return 1
    return 2 if missing else 0


def measure(arch, case):
    if case >= 18:
        return report(arch, case)
    with TemporaryDirectory() as temp:
        root = Path(temp)
        media = root / ("media,one" if case == 13 else "media")
        work = root / "files"
        media.mkdir()
        work.mkdir()
        code, template = (("OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd") if arch == "amd64" else
                          ("AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"))
        (root / code).parent.mkdir()
        if case != 11:
            (root / code).write_bytes(b"code")
        if case != 12:
            (root / template).write_bytes(b"template")
        iso = media / f"blasto-core-{arch}.iso"
        iso.write_bytes(b"" if case == 16 else b"fixture")
        checks = iso.with_suffix(".iso.sha256")
        checksum = hashlib.sha256(iso.read_bytes()).hexdigest()
        checks.write_text(f"{checksum}  {iso.name}\n")
        if case == 1:
            iso.unlink()
        if case == 2:
            iso.write_bytes(b"changed")
        if case == 3:
            checks.write_text(f"{checksum}  other.iso\n")
        if case == 17:
            checks.write_text(checks.read_text()*2)
        if case in (4, 5):
            source = iso if case == 4 else checks
            source.symlink_to(source.rename(root / "original"))
        variables = work / "vars.fd"
        if case == 9:
            variables.write_bytes(b"prior")
        if case == 14:
            first = work / "VIRTIO.raw"
            first.write_bytes(b"prior")
            try:
                probe.fixtures(work)
            except FileExistsError:
                assert first.read_bytes() == b"prior"
                return 1
            return 0
        if case == 15:
            probe.fixtures(work)
            for name in probe.DEVICES:
                value = subprocess.check_output(["blkid", "-p", "-o", "value", "-s", "LABEL", work / (name+".raw")],
                                                timeout=30, text=True)
                assert value.strip() == "BST-" + name
        else:
            for name in probe.DEVICES:
                with (work / (name + ".raw")).open("xb") as file:
                    file.truncate(probe.SIZE)
        disk = work / "NVME.raw"
        if case == 6:
            disk.unlink()
        if case == 7:
            disk.symlink_to(disk.rename(root / "other.raw"))
        if case == 8:
            with disk.open("ab") as stream:
                stream.write(b"extra")
        try:
            args = probe.command("bad" if case == 10 else arch, media, work, root, 7)
        except (ValueError, FileNotFoundError, FileExistsError):
            if case == 9:
                assert variables.read_bytes() == b"prior"
            return 1
        assert args[0] == ("qemu-system-x86_64" if arch == "amd64" else "qemu-system-aarch64")
        assert args.count("-nic") == 1 and args[args.index("-nic")+1] == "none" and "-netdev" not in args
        drives = [args[i+1] for i, word in enumerate(args) if word == "-drive"]
        assert len(drives) == 10 and variables.read_bytes() == b"template"
        assert drives[0] == f"if=pflash,format=raw,readonly=on,file={root/code}"
        assert drives[1] == f"if=pflash,format=raw,file={variables}"
        assert drives[2] == "if=none,id=cd,format=raw,readonly=on,media=cdrom,file=" + str(iso).replace(",", ",,")
        assert args.count("lsi53c895a,id=lsi") == 1
        assert args.count("mptsas1068,id=sas,sas_address=0x5000000000000001") == 1
        models = ("virtio-blk-pci", "scsi-hd,bus=vscsi.0", "nvme", "ide-hd", "scsi-hd,bus=lsi.0",
                  "scsi-hd,bus=sas.0,channel=0,scsi-id=1,lun=0,wwn=0x5000000000000101", "scsi-hd,bus=pv.0")
        for name, model in zip(("VIRTIO", "SCSI", "NVME", "SATA", "LSI", "SAS", "PVSCSI"), models, strict=True):
            assert f"if=none,id={name},format=raw,snapshot=on,file={work}/{name}.raw" in drives
            assert sum(a.startswith(model + ",") and a.endswith("serial=BST-" + name) for a in args) == 1
        return 0
