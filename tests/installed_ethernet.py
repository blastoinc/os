"""Check five replaced Ethernet adapters on isolated installed guests before and after restore."""
import base64
import gzip
import os
from pathlib import Path
import subprocess
import sys
import time


# Shared by the launcher and its injected test. This file is not part of the image.
CARDS = ("virtio-net-pci", "e1000", "e1000e", "vmxnet3", "rtl8139")


def plan(phase):
    if phase not in ("installed", "restored"):
        raise ValueError("Inspect adapters only on a disk boot")
    lane = 80 if phase == "installed" else 81
    return [(card, f"52:54:00:{lane}:00:0{n}", f"10.{lane}.{n}.") for n, card in enumerate(CARDS, 1)]


def devices(phase):
    if phase in ("install", "recover"):
        return ["-nic", "none"]
    args = []
    for index, (card, mac, subnet) in enumerate(plan(phase)):
        name = f"link{index}"
        # Keep the boot disk at its own fixed PCI address (0x4).
        args += ["-netdev", f"user,id={name},restrict=on,ipv6=off,net={subnet}0/24,dhcpstart={subnet}15",
                 "-device", f"{card},netdev={name},addr=0x{16 + index:x},romfile=,mac={mac}"]
    return args


def check(console, phase, failure):
    import ethernet_probe
    plan(phase)
    payload = base64.encodebytes(gzip.compress(Path(__file__).read_bytes(), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTOLAN' | gzip -d | python3 -I - " +
                 phase.encode() + failure + b"\n" + payload + b"BLASTOLAN")
    record = console.wait(rb"BLASTO_LAN_([^\r\n]*)\r*\n")[1].split()
    if len(record) != len(CARDS) + 2 or record[0] != phase.encode() or record[-1] != b"OK":
        raise ValueError("Unexpected network test phase or result")
    lines = [b"BLASTO_ETHERNET " + card.encode() + b" " + driver + b" dhcp"
             for card, driver in zip(CARDS, record[1:-1], strict=True)]
    observed = ethernet_probe.validate(lines)
    for card, driver in observed.items():
        print(f"{phase} isolated DHCP on {card} via {driver}", flush=True)


def read(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=10, stderr=subprocess.DEVNULL).strip()


def ready(expected, entries, routes):
    """Return driver names in device order only after all five leases are simultaneously present."""
    if routes or len(entries) != len(expected):
        return None
    result = []
    for _, mac, subnet in expected:
        if mac not in entries:
            return None
        driver, carrier, leases = entries[mac]
        if carrier != "1" or len(leases) != 1:
            return None
        fields = leases[0].split()
        if (not driver or fields[2:4] != ["inet", subnet + "15/24"] or "dynamic" not in fields[4:]
                or ("scope", "global") not in zip(fields[4:], fields[5:])
                or {"tentative", "dadfailed", "deprecated"} & set(fields)):
            return None
        result.append(driver)
    return result


def observe():
    entries = {}
    for nic in Path("/sys/class/net").iterdir():
        if nic.name == "lo":
            continue
        mac = (nic / "address").read_text().strip()
        if mac in entries:
            return {}
        driver = (nic / "device/driver").resolve(strict=True).name
        leases = read("ip", "-4", "-o", "address", "show", "dev", nic.name, "scope", "global")
        entries[mac] = driver, (nic / "carrier").read_text().strip(), leases.splitlines()
    return entries


def guest(phase):
    expected = plan(phase)
    if (os.geteuid() == 0 or read("id", "-un") != "blasto" or read("systemd-detect-virt", "--vm") != "qemu"
            or read("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/") != "btrfs /@root"
            or read("lsblk", "-dno", "SERIAL", "/dev/vda") != "BLASTO-TARGET"
            or Path("/usr/sbin/sshd").exists()):
        raise RuntimeError("Use an installed, disposable QEMU guest")
    until = time.monotonic() + 150
    while time.monotonic() < until:
        try:
            seen = ready(expected, observe(), read("ip", "-4", "route", "show", "default"))
        except (OSError, subprocess.SubprocessError):
            # Wait for devices to bind and for carrier state to become readable.
            seen = None
        if seen is not None:
            print("BLASTO_LAN_" + phase, *seen, "OK", flush=True)
            return
        time.sleep(1)
    raise RuntimeError("Expected five linked adapters with fresh isolated DHCP leases and no default route")


if __name__ == "__main__":
    guest(*sys.argv[1:])
