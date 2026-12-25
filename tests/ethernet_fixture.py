"""Measure the Ethernet probe with test media and synthetic serial evidence."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import ethernet_probe as ethernet


def launch(arch, case, root):
    media, work = root / "media", root / "work"
    media.mkdir()
    work.mkdir()
    iso = media / f"blasto-core-{arch}.iso"
    iso.write_bytes(b"test medium")
    checksum = hashlib.sha256(iso.read_bytes()).hexdigest()
    name = "other.iso" if case == 3 else iso.name
    iso.with_suffix(".iso.sha256").write_text(f"{checksum}  {name}\n")
    if case == 2:
        iso.write_bytes(b"replacement")
    if case == 6:
        iso.symlink_to(iso.rename(root / "original"))
    code, variables = (("OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd") if arch == "amd64"
                       else ("AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"))
    (root / variables).parent.mkdir()
    (root / variables).write_bytes(b"vars")
    if case != 4:
        (root / code).write_bytes(b"code")
    if case == 5:
        (work / "vars.fd").write_bytes(b"keep")
    try:
        args = ethernet.command("unknown" if case == 1 else arch, media, work, root, 7)
    except (ValueError, FileNotFoundError, FileExistsError):
        if case == 5:
            assert (work / "vars.fd").read_bytes() == b"keep"
        return 0
    assert "-nodefaults" in args and "-nic" not in args
    assert "-net" not in args and "-readconfig" not in args
    assert not any("fwd" in arg for arg in args)
    drives = [args[n+1] for n, opt in enumerate(args) if opt == "-drive"]
    assert len(drives) == 3 and len([s for s in drives if s.startswith("if=pflash,")]) == 2
    assert any("id=cd,format=raw,readonly=on,media=cdrom," in s for s in drives)
    networks = [args[n+1] for n, opt in enumerate(args) if opt == "-netdev"]
    adapters = [item for item in args if ",netdev=" in item]
    assert len(networks) == len(adapters) == 5
    for n, device in enumerate(("virtio-net-pci", "e1000", "e1000e", "vmxnet3", "rtl8139"), 1):
        assert f"user,id=lan{n},restrict=on,ipv6=off,net=10.79.{n}.0/24,dhcpstart=10.79.{n}.15" in networks
        assert f"{device},netdev=lan{n},romfile=,mac=52:54:00:79:00:0{n}" in adapters
    return 1


def measure(arch, case):
    if case < 7:
        with TemporaryDirectory() as temp:
            return launch(arch, case, Path(temp).resolve())
    pairs = ("virtio-net-pci virtio_net", "e1000 e1000", "e1000e e1000e", "vmxnet3 vmxnet3", "rtl8139 8139cp")
    rows = [f"BLASTO_ETHERNET {pair} dhcp".encode() for pair in pairs]
    changes = {
        8: (4, b"BLASTO_ETHERNET rtl8139 8139too dhcp"),
        11: (3, b"BLASTO_ETHERNET unknown vmxnet3 dhcp"),
        12: (3, b"BLASTO_ETHERNET vmxnet3 e1000 dhcp"),
        13: (0, b"BLASTO_ETHERNET virtio-net-pci virtio_blk dhcp"),
        14: (2, b"BLASTO_ETHERNET e1000e e1000e disconnected"),
        15: (0, b"BLASTO_ETHERNET"),
        16: (0, rows[0] + b" extra"),
        17: (1, rows[1].replace(b"ETHERNET", b"ETHERNET_OTHER")),
        18: (3, rows[3] + b"\xff"),
    }
    if case in changes:
        pos, row = changes[case]
        rows[pos] = row
    elif case == 9:
        rows.pop()
    elif case == 10:
        rows.append(rows[0])
    elif case == 19:
        rows.clear()
    elif case == 20:
        rows = [b"booting"] + rows + [b"shutdown"]
    try:
        result = ethernet.validate(rows)
    except ValueError:
        return 0
    assert len(result) == 5
    return 2
