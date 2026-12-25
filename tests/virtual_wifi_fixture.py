"""Exercise the guest's checks without loading a driver, starting a radio or opening D-Bus."""
from pathlib import Path

import virtual_wifi as wifi


def measure(arch, scenario):
    try:
        if scenario < 8:
            wifi.check_guest("root" if scenario == 7 else "blasto", "kvm" if scenario == 1 else "qemu",
                             "overlay /" if scenario == 2 else "btrfs /@root",
                             "other" if scenario == 3 else "BLASTO-TARGET",
                             {"lo", "eth0"} if scenario == 4 else {"lo"}, scenario == 5, scenario == 6)
        elif scenario < 13:
            first = Path("/sys/class/ieee80211/phy0")
            second = first if scenario == 9 else first.with_name("phy1")
            radios = {"wlan0": (first, wifi.SIM)}
            if scenario != 11:
                radios["wlan1"] = (second, Path("/other") if scenario == 10 else wifi.SIM)
            if scenario == 12:
                radios["wlan2"] = (first.with_name("phy2"), wifi.SIM)
            return int(wifi.radios(radios) == ["wlan0", "wlan1"])
        else:
            address = "invalid" if scenario == 21 else "02:00:00:00:00:AA"
            props = {"HwAddress": "02:00:00:00:00:FF" if scenario == 15 else address.lower(),
                     "Ssid": list(b"other" if scenario == 16 else b"test"),
                     "Mode": 1 if scenario == 17 else 2,
                     "RsnFlags": {18: 0, 19: 0x100, 20: 8}.get(scenario, 0x18c)}
            wifi.verify_peer(scenario != 14, "test", address, {} if scenario == 22 else props)
    except RuntimeError:
        return 0
    return 1
