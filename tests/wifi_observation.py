"""Read the current Wi-Fi state on a test machine. No scan, connection or changes."""
import os
from pathlib import Path
import re
import subprocess
import sys

# Only print bus and binding pairs checked in evidence/drivers/wireless-bindings.csv.
# Never copy an arbitrary driver name, interface name or kernel path to the report.
BINDINGS = {
    "pci": {"ath10k_pci", "ath11k_pci", "ath12k_pci", "brcmfmac", "iwlwifi",
            "mt7921e", "mt7925e", "rtw_8822be", "rtw89_8852ae", "rtw89_8852be", "rtw89_8852ce"},
    "sdio": {"brcmfmac"},
    "usb": {"ath9k_htc", "brcmfmac", "mt7921u"},
}
MODULES = {"ath12k_pci": "ath12k", "rtw_8822be": "rtw88_8822be"}
NM = "org.freedesktop.NetworkManager"
BASE = "/org/freedesktop/NetworkManager"
UNKNOWN = ("unknown", "unknown")
STATES = {10: "unmanaged", 20: "unavailable", 30: "disconnected", 40: "preparing", 50: "configuring",
          60: "authentication", 70: "addressing", 80: "checking", 90: "secondaries",
          110: "disconnecting", 120: "failed"}


def environment():
    try:
        proc = subprocess.run(["/usr/bin/systemd-detect-virt"], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=5, env={"LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if proc.returncode == 1 and proc.stdout == b"none\n":
        return "none-detected"
    if proc.returncode == 0 and re.fullmatch(rb"[a-z0-9-]+\n", proc.stdout) and proc.stdout != b"none\n":
        return "vm-or-container"
    return "unknown"


def read(node):
    with node.open("rb") as handle:
        return handle.read(64).rstrip(b"\n")


def binding(root, phy):
    try:
        devices = root / "devices"
        path = (phy / "device").resolve(strict=True)
        if not path.is_relative_to(devices):
            return UNKNOWN
        driver = (path / "driver").resolve(strict=True)
        module = (driver / "module").resolve(strict=True)
        if module == root / "module/mac80211_hwsim":
            return ("simulated", "mac80211_hwsim")
        bus = (path / "subsystem").resolve(strict=True)
        if (bus.parent == root / "bus" and driver.parent == bus / "drivers" and
                driver.name in BINDINGS.get(bus.name, ()) and
                module == root / "module" / MODULES.get(driver.name, driver.name) and
                (driver / path.name).resolve(strict=True) == path):
            return bus.name, driver.name
    except (OSError, RuntimeError):
        pass
    return UNKNOWN


def radio(phy):
    try:
        entries = [p for p in phy.iterdir() if re.fullmatch(r"rfkill[0-9]+", p.name)]
        if len(entries) != 1 or entries[0].is_symlink():
            return "unknown"
        switch = entries[0]
        if read(switch / "type") != b"wlan":
            return "unknown"
        pair = read(switch / "hard"), read(switch / "soft")
        return {(b"1", b"0"): "hardware-blocked", (b"0", b"1"): "software-blocked",
                (b"1", b"1"): "both-blocked", (b"0", b"0"): "open"}.get(pair, "unknown")
    except OSError:
        return "unknown"


def carrier(path):
    try:
        return {b"1": "yes", b"0": "no"}.get(read(path / "carrier"), "unknown")
    except OSError:
        return "unknown"


def status(name, get):
    """Only query the current device. Keep personal and network details out."""
    kind = get("DeviceType")
    if type(kind) is not int or kind != 2 or get("Interface") != name:
        return UNKNOWN
    state = get("State")
    missing = get("FirmwareMissing")
    if type(state) is not int or type(missing) is not bool:
        return UNKNOWN
    label = STATES.get(state, "unknown")
    if state == 100:
        mode = get("Mode")
        if type(mode) is int:
            label = {1: "ad-hoc", 2: "station", 3: "access-point", 4: "mesh"}.get(mode, "active")
    if get("State") != state or get("Interface") != name or get("FirmwareMissing") is not missing:
        return UNKNOWN
    return label, "yes" if missing else "no"


def manager(name):
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        return UNKNOWN
    try:
        # A read-only query must not activate NetworkManager on Core.
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        bus = Gio.DBusConnection.new_for_address_sync("unix:path=/run/dbus/system_bus_socket", flags, None, None)

        def call(service, path, interface, method, signature, args):
            return bus.call_sync(service, path, interface, method, GLib.Variant(signature, args), None,
                                 Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()[0]

        owner = call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                     "GetNameOwner", "(s)", (NM,))
        path = call(owner, BASE, NM, "GetDeviceByIpIface", "(s)", (name,))
        if not re.fullmatch(BASE + r"/Devices/[1-9][0-9]*", path):
            return UNKNOWN

        def get(key):
            interface = ".Device.Wireless" if key == "Mode" else ".Device"
            return call(owner, path, "org.freedesktop.DBus.Properties", "Get", "(ss)", (NM + interface, key))

        return status(name, get)
    except (GLib.Error, OSError, TypeError, ValueError, IndexError):
        return UNKNOWN


def interfaces(root):
    net = root / "class/net"
    if not (net / "lo").is_dir():
        raise ValueError
    result = {}
    for path in net.iterdir():
        phy = path / "phy80211"
        try:
            phy.lstat()
        except FileNotFoundError:
            continue
        if not phy.is_symlink():
            raise ValueError
        node = path.resolve(strict=True)
        target = phy.resolve(strict=True)
        if (not node.is_relative_to(root / "devices") or not target.is_relative_to(root / "devices")
                or not target.is_dir() or (root / "class/ieee80211" / target.name).resolve(strict=True) != target):
            raise ValueError
        index = read(path / "ifindex")
        if not re.fullmatch(rb"[1-9][0-9]{0,9}", index):
            raise ValueError
        result[path] = node, target, index
    if len(result) > 16:
        raise ValueError
    return result


def report(root, machine, context, lookup):
    before = interfaces(root)
    data = []
    for path, (_, phy, _) in before.items():
        bus, driver = binding(root, phy)
        switch, link = radio(phy), carrier(path)
        state, missing = lookup(path.name)
        if (switch, link, bus, driver) != (radio(phy), carrier(path), *binding(root, phy)):
            raise ValueError
        data.append(f"bus={bus} driver={driver} radio={switch} carrier={link} "
                    f"manager={state} firmware-warning={missing}")
    if interfaces(root) != before:
        raise ValueError
    cpu = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, "unknown")
    return "\n".join([f"Wi-Fi observation | cpu={cpu} virtualization={context} interfaces={len(data)}",
                      *sorted(data)])


def main(args):
    if args or os.getuid() == 0 or os.geteuid() != os.getuid():
        print("Run python3 -IB wifi_observation.py as a regular user without arguments.", file=sys.stderr)
        return 2
    try:
        print(report(Path("/sys"), os.uname().machine, environment(), manager))
    except (ValueError, RuntimeError, OSError):
        print("Wi-Fi state is unavailable or changed. Wait for a stable connection state and retry.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
