"""Boot a diskless Core ISO with five Ethernet adapters on separate restricted DHCP networks."""
import argparse
import fcntl
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from boot import boot
from controller_probe import ROOT, SHARE, optical, require

DRIVERS = {
    "virtio-net-pci": {"virtio_net"},
    "e1000": {"e1000"},
    "e1000e": {"e1000e"},
    "vmxnet3": {"vmxnet3"},
    "rtl8139": {"8139cp", "8139too"},
}


def command(arch, media, work, share, qmp):
    args = optical(arch, media, work, share, qmp)
    # No host forwarding, guest forwarding, shared subnet, bridge or tunnel.
    for index, card in enumerate(DRIVERS, 1):
        subnet = f"10.79.{index}."
        net = f"user,id=lan{index},restrict=on,ipv6=off,net={subnet}0/24,dhcpstart={subnet}15"
        device = f"{card},netdev=lan{index},romfile=,mac=52:54:00:79:00:0{index}"
        args += ["-netdev", net, "-device", device]
    return args


def validate(lines):
    observed = {}
    for line in lines:
        if not line.startswith(b"BLASTO_ETHERNET"):
            continue
        fields = line.decode("ascii").split()
        require(len(fields) == 4 and fields[0] == "BLASTO_ETHERNET", "Unexpected adapter report")
        _, name, driver, status = fields
        require(name in DRIVERS and name not in observed, "Unknown or duplicate network adapter")
        require(driver in DRIVERS[name] and status == "dhcp", "Missing driver, link or lease")
        observed[name] = driver
    require(observed.keys() == DRIVERS.keys(), "Incomplete Ethernet result")
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    require(os.geteuid() != 0, "Use an ordinary build account")
    media = ROOT / "out" / args.arch
    require(media.is_dir() and media.resolve() == media, "Use the local Core ISO")
    modules = SHARE.parent / "lib/x86_64-linux-gnu/qemu"
    if "QEMU_SHARE" in os.environ and modules.is_dir():
        os.environ.setdefault("QEMU_MODULE_DIR", str(modules))
    with (media / "vm.lock").open("a") as lock, TemporaryDirectory(dir=ROOT / "out") as temp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        report, _ = boot(args.arch, "live", args.timeout, ethernet=True,
                         probe=lambda fd: command(args.arch, media, Path(temp), SHARE, fd))
        for card, driver in validate(report.read_bytes().splitlines()).items():
            print(f"{args.arch} {card} via {driver} obtained isolated DHCP")


if __name__ == "__main__":
    main()
