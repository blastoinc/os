"""Network devices for the disposable installer tests only."""
import base64
import gzip
from pathlib import Path


def devices(mode, phase, *, owner, apps, fresh, transaction):
    """Install, recovery and package tests stay offline, including in an opt-in run."""
    offline = ["-nic", "none"]
    if mode == "offline":
        return offline
    if mode not in ("isolated", "internet") or not owner or apps or not fresh or transaction:
        raise ValueError("Network tests require a fresh owner install without package or product tests.")
    if phase in ("install", "recover"):
        return offline
    if phase not in ("installed", "restored"):
        raise ValueError("Unexpected network test phase.")
    # A new NIC address after recovery must still receive a fresh DHCP lease.
    suffix = "01" if phase == "installed" else "02"
    network = "user,id=n1,ipv6=off"
    if mode == "isolated":
        network += ",restrict=on"
    return ["-netdev", network, "-device",
            f"virtio-net-pci,netdev=n1,romfile=,mac=52:54:00:ba:57:{suffix}"]


def check(console, mode, phase, failure):
    if mode not in ("isolated", "internet") or phase not in ("installed", "restored"):
        raise ValueError("Invalid network check")
    body = Path(__file__).with_name("installed-network").read_bytes()
    payload = base64.encodebytes(gzip.compress(body, mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTONET' | gzip -d | bash -s -- " +
                 mode.encode() + b" " + phase.encode() + failure + b"\n" + payload + b"BLASTONET")
    console.wait(b"BLASTO_NET_ADAPTER")
    console.wait(b"BLASTO_NET_DHCP")
    console.wait(b"BLASTO_NET_GATEWAY" if mode == "internet" else rb"BLASTO_NET_(?:GATEWAY|NO_DEFAULT)")
    if mode == "internet":
        for result in (b"DNS", b"HTTPS", b"SOURCES", b"SIMULATION"):
            console.wait(b"BLASTO_NET_" + result)
    console.wait(b"BLASTO_NET_PASSED")
