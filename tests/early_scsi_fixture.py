"""Exercise actual module assembly, drive arguments and live boot evidence without a VM."""
import lzma
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import early_scsi as probe


def assemble(root, case):
    disk = root / "root.img"
    modules = root / "modules"
    builtin = ("loop squashfs overlay isofs crc32c_generic ext4 virtio_pci virtio_blk virtio_scsi "
               "scsi_mod sr_mod sd_mod ahci nvme hv_vmbus hv_storvsc xhci_pci usbhid hid_generic usb_storage uas")
    names = ["mptsas", "sym53c8xx"]
    if case in (1, 3):
        names.remove("sym53c8xx")
    if case in (2, 3):
        names.remove("mptsas")
    if case == 4:
        builtin += " mptsas"
    if case == 5:
        builtin += " sym53c8xx"
    dep = ["mptbase.ko.xz:", "scsi_transport_spi.ko.xz:"]
    if case == 6:
        dep.clear()
    for name in names:
        dep.append(f"{name}.ko.xz: mptbase.ko.xz scsi_transport_spi.ko.xz")
    if case == 7:
        dep.append("unused.ko.xz:")
    bodies = {name: name.encode() for name in ("mptsas", "mptbase", "sym53c8xx", "scsi_transport_spi")}

    def debugfs(args, *, input, **kwargs):
        assert args == ["debugfs", "-f", "-", str(disk)]
        for line in input.strip().splitlines():
            action, source, dest = line.split()
            assert action == "dump" and source.startswith("/usr/lib/modules/test/")
            target = Path(dest)
            assert target.parent == modules
            if target.name == "dep":
                target.write_text("\n".join(dep) + "\n")
            elif target.name == "builtin":
                target.write_text("".join(n + ".ko\n" for n in builtin.split()))
            else:
                key = target.stem
                assert Path(source).name == key + ".ko.xz"
                data = lzma.compress(bodies[key])
                target.write_bytes(data[:4] if case == 8 and key == "mptsas" else data)
        return SimpleNamespace(stderr="")

    args = ["live/modules.py", str(disk), "test", str(modules)]
    with patch("sys.argv", args), patch("subprocess.run", side_effect=debugfs):
        runpy.run_path(str(probe.ROOT / "live/modules.py"))
    wanted = [n for n in ("mptsas", "sym53c8xx") if n in names and n not in builtin.split()]
    order = (modules / "load").read_text().splitlines()
    if wanted:
        wanted[:0] = ["mptbase", "scsi_transport_spi"]
    return int(order == wanted and all((modules / (key + ".ko")).read_bytes() == bodies[key] for key in order)
               and {p.name for p in modules.iterdir()} == {"load", *(key + ".ko" for key in wanted)})


def launch(root, arch, case):
    iso = root / ("a,b.iso" if case == 12 else "core.iso")
    kernel, initrd = root / "vmlinuz", root / "initrd"
    for path in (iso, kernel, initrd):
        path.write_bytes(b"fixture")
    if case in (13, 14, 15):
        (iso, kernel, initrd)[case - 13].unlink()
    if case in (16, 17, 18):
        (iso, kernel, initrd)[case - 16].write_bytes(b"")
    if case in (19, 20, 21):
        original = (iso, kernel, initrd)[case - 19]
        target = root / "another"
        original.rename(target)
        original.symlink_to(target)
    model = {10: "scsi895a", 11: "unknown"}.get(case, "sas1068")
    args = probe.command("i386" if case == 22 else arch, model, iso, root, root)
    cpu, board, port = (("x86_64", "q35", "ttyS0") if arch == "amd64" else ("aarch64", "virt", "ttyAMA0"))
    assert args[0] == "qemu-system-" + cpu and args[args.index("-machine") + 1] == board
    assert args[args.index("-nic") + 1] == "none" and "-netdev" not in args
    assert args[args.index("-kernel") + 1] == str(kernel) and args[args.index("-initrd") + 1] == str(initrd)
    assert "console=" + port + ",115200" in args[args.index("-append") + 1]
    assert args.count("-drive") == 1 and args.count("-device") == 2
    assert args[-3] == "if=none,id=cd,format=raw,readonly=on,media=cdrom,file=" + str(iso).replace(",", ",,")
    assert args[-1].startswith("scsi-cd,bus=optical.0,drive=cd,bootindex=1")
    if model == "scsi895a":
        return int(args[-5] == "lsi53c895a,id=optical")
    return int(args[-5] == "mptsas1068,id=optical,sas_address=0x5000000000000001" and
               args[-1].endswith(",channel=0,scsi-id=1,lun=0,wwn=0x5000000000000101"))


def measure(arch, case):
    try:
        if case <= 22:
            with TemporaryDirectory() as work:
                root = Path(work).resolve()
                return assemble(root, case) if case < 9 else launch(root, arch, case)
        found = b"BLASTO_MEDIA /dev/sr0\r\n"
        ready = b"BLASTO_LIVE_OVERLAY\r\n"
        log = found + ready
        values = (log, log.replace(b"\r", b""), b"", ready, found, ready + found,
                  log.replace(b"/dev/sr0", b"/dev/sda"), log + ready, found + log, b"Kernel panic\n" + log,
                  b"BLASTO_LIVE_FAILED mount\n" + log, b"diagnostic " + log, log.replace(b"sr0", b"sr01"))
        probe.verify(values[case - 23])
    except KeyError:
        if case != 6:
            raise
        return 0
    except lzma.LZMAError:
        if case != 8:
            raise
        return 0
    except ValueError:
        return 0
    return 1
