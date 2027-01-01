"""Network devices for the disposable installer tests only."""
import base64
import gzip
from pathlib import Path


def devices(mode, phase, *, owner, apps, fresh, transaction, profile="core"):
    """Install, recovery and package tests stay offline, including in an opt-in run."""
    offline = ["-nic", "none"]
    if mode == "offline":
        return offline
    if (mode not in ("isolated", "internet", "mirror", "virtual-wifi", "wifi-lease", "wifi-sae", "adapters")
            or not owner or apps or not fresh or transaction):
        raise ValueError("Network tests require a fresh owner install without package or product tests.")
    if mode == "adapters":
        import installed_ethernet
        if profile not in ("desktop", "core"):
            raise ValueError("Use Core or Desktop for the Ethernet trial")
        return installed_ethernet.devices(phase)
    if mode in ("virtual-wifi", "wifi-lease", "wifi-sae"):
        if profile != "desktop" or phase not in ("install", "installed", "recover", "restored"):
            raise ValueError("Simulated Wi-Fi requires a new Desktop VM.")
        return offline
    if phase in ("install", "recover"):
        return offline
    if phase not in ("installed", "restored"):
        raise ValueError("Unexpected network test phase.")
    # A new NIC address after recovery must still receive a fresh DHCP lease.
    suffix = "01" if phase == "installed" else "02"
    network = "user,id=n1,ipv6=off"
    if mode in ("isolated", "mirror"):
        network += ",restrict=on"
    return ["-netdev", network, "-device",
            f"virtio-net-pci,netdev=n1,romfile=,mac=52:54:00:ba:57:{suffix}"]


def check(console, mode, phase, failure):
    if mode == "adapters":
        import installed_ethernet
        return installed_ethernet.check(console, phase, failure)
    if (mode not in ("isolated", "internet", "mirror", "virtual-wifi", "wifi-lease", "wifi-sae") or
            phase not in ("installed", "restored")):
        raise ValueError("Invalid network check")
    if mode in ("virtual-wifi", "wifi-lease", "wifi-sae"):
        option = {"wifi-lease": b" --lease", "wifi-sae": b" --sae"}.get(mode, b"")
        body = Path(__file__).with_name("virtual_wifi.py").read_bytes()
        payload = base64.encodebytes(gzip.compress(body, mtime=0))
        console.send(b"set -o pipefail; base64 -d <<'BLASTOWIFI' | gzip -d | python3 -I -" + option +
                     failure + b"\n" + payload + b"BLASTOWIFI")
        stages = ["RADIOS", "DISABLED", "ENABLED", "AP"]
        if mode in ("wifi-lease", "wifi-sae"):
            stages.append("SERVER")
            for connection in ("CONNECTED", "RECONNECTED"):
                if mode == "wifi-sae":
                    stages.append("SAE")
                stages += ["LEASE", connection, "RELEASED"]
            stages.append("RULE_REMOVED")
        else:
            stages += ["CONNECTED", "RECONNECTED"]
        for stage in stages + ["CLEAN"]:
            console.wait(b"BLASTO_WIFI_" + stage.encode())
            print(f"{phase} virtual Wi-Fi {stage.lower()}", flush=True)
        return
    link = "isolated" if mode == "mirror" else mode
    body = Path(__file__).with_name("installed-network").read_bytes()
    payload = base64.encodebytes(gzip.compress(body, mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTONET' | gzip -d | bash -s -- " +
                 link.encode() + b" " + phase.encode() + failure + b"\n" + payload + b"BLASTONET")
    console.wait(b"BLASTO_NET_ADAPTER")
    console.wait(b"BLASTO_NET_DHCP")
    console.wait(b"BLASTO_NET_GATEWAY" if mode == "internet" else rb"BLASTO_NET_(?:GATEWAY|NO_DEFAULT)")
    if mode == "internet":
        for result in (b"DNS", b"HTTPS", b"SOURCES", b"SIMULATION"):
            console.wait(b"BLASTO_NET_" + result)
            print(f"{phase} guest passed {result.decode('ascii')}", flush=True)
    console.wait(b"BLASTO_NET_PASSED")

    if mode == "mirror":
        body = Path(__file__).with_name("installed-mirror").read_bytes()
        payload = base64.encodebytes(gzip.compress(body, mtime=0))
        console.send(b"set -o pipefail; base64 -d <<'BLASTOAPT' | gzip -d | bash -s -- " +
                     phase.encode() + failure + b"\n" + payload + b"BLASTOAPT")
        if phase == "installed":
            console.wait(b"BLASTO_MIRROR_INDEXES")
            console.wait(b"BLASTO_MIRROR_SIMULATED")
        console.wait(b"BLASTO_MIRROR_" + phase.upper().encode())
