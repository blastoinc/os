"""Run inside a fresh offline Desktop test VM. No host or physical radio."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

SYS = Path("/sys/class")
SIM = Path("/sys/module/mac80211_hwsim")
NET = SYS / "net"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def command(*args):
    # Do not echo service replies, identifiers or the one-session test key.
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=120, env=dict(os.environ, LC_ALL="C"))
    except (subprocess.TimeoutExpired, OSError):
        raise RuntimeError("Test utility unavailable or timed out") from None
    require(result.returncode == 0, "Guest command failed at " + args[0])
    return result.stdout.strip()


def check_guest(user, vm, root, disk, names, phys, loaded):
    require(user == "blasto" and vm == "qemu" and root == "btrfs /@root" and disk == "BLASTO-TARGET",
            "Use only the installed QEMU test disk")
    require(names == {"lo"} and not phys and not loaded, "Start without network devices or radios")


def radios(interfaces):
    require(len(interfaces) == 2 and len({phy for phy, _ in interfaces.values()}) == 2,
            "Expected two distinct radios")
    require(all(driver == SIM for _, driver in interfaces.values()), "Expected only simulated radios")
    return sorted(interfaces)


def simulated_interfaces():
    paths = [p for p in NET.iterdir() if (p / "phy80211").is_dir()]
    interfaces = {p.name: ((p / "phy80211").resolve(strict=True),
                           (p / "phy80211/device/driver/module").resolve(strict=True)) for p in paths}
    names = radios(interfaces)
    # A PHY can exist without an interface or an rfkill entry.
    phys = [p.resolve(strict=True) for p in (SYS / "ieee80211").iterdir()]
    require(len(phys) == 2 and set(phys) == {phy for phy, _ in interfaces.values()},
            "Unexpected wireless radio")
    return names


def switches(names):
    # NetworkManager toggles all Wi-Fi devices. Refuse any other radio or switch.
    require(simulated_interfaces() == names, "The simulated radio pair changed")
    pair = []
    for name in names:
        phy = (NET / name / "phy80211").resolve(strict=True)
        entries = list(phy.glob("rfkill*"))
        require(len(entries) == 1 and entries[0].resolve(strict=True).parent == phy,
                "Expected one local switch per radio")
        switch = entries[0].resolve(strict=True)
        require((switch / "type").read_text().strip() == "wlan", "Expected a wireless switch")
        pair.append(switch)
    visible = {p.resolve(strict=True) for p in (SYS / "rfkill").glob("rfkill*")}
    require(len(visible) == 2 and visible == set(pair), "Unexpected radio switch")
    return pair


def power_matches(enabled, state, flags, report):
    expected = ("0", "0" if enabled else "1")
    prefix = "[untested] " if enabled else "[disabled] "
    return (state == ("enabled" if enabled else "disabled") and flags == [expected, expected]
            and len(report) == 2 and all(line.startswith(prefix) for line in report))


def await_power(names, enabled):
    for _ in range(30):
        flags = [tuple((p / name).read_text().strip() for name in ("hard", "soft"))
                 for p in switches(names)]
        state = command("nmcli", "radio", "wifi")
        report = command("blasto-hw").splitlines()
        if power_matches(enabled, state, flags, report):
            return
        time.sleep(1)
    raise RuntimeError("NetworkManager, kernel switches and adviser did not agree")


def cycle_power(names):
    await_power(names, True)
    # Only restore power once we have attempted to switch it off.
    switches(names)
    try:
        command("sudo", "-n", "nmcli", "radio", "wifi", "off")
        await_power(names, False)
        print("BLASTO_WIFI_DISABLED", flush=True)
    finally:
        switches(names)
        command("sudo", "-n", "nmcli", "radio", "wifi", "on")
    await_power(names, True)
    print("BLASTO_WIFI_ENABLED", flush=True)


def verify_peer(active, ssid, address, props):
    require(active and re.fullmatch(r"[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}", address) and
            props.get("HwAddress", "").upper() == address.upper() and
            bytes(props.get("Ssid", [])).decode("ascii", "replace") == ssid and props.get("Mode") == 2,
            "The active access point must be the other test radio")
    # NetworkManager's RSN flags for pairwise CCMP and key management with PSK.
    require(props.get("RsnFlags", 0) & 0x108 == 0x108, "Missing WPA2 test capabilities")


def active_peer(station):
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    nm = "org.freedesktop.NetworkManager"

    def call(path, interface, method, params):
        return bus.call_sync(nm, path, interface, method, params, None,
                             Gio.DBusCallFlags.NONE, 10000, None).unpack()[0]

    device = call("/org/freedesktop/NetworkManager", nm, "GetDeviceByIpIface",
                  GLib.Variant("(s)", (station,)))
    interface = "org.freedesktop.DBus.Properties"
    peer = call(device, interface, "Get",
                GLib.Variant("(ss)", (nm + ".Device.Wireless", "ActiveAccessPoint")))
    require(peer != "/", "No active access point")
    return call(peer, interface, "GetAll", GLib.Variant("(s)", (nm + ".AccessPoint",)))


def exercise():
    check_guest(command("id", "-un"), command("systemd-detect-virt", "--vm"),
                command("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/"),
                command("lsblk", "-dno", "SERIAL", "/dev/vda"), {p.name for p in NET.iterdir()},
                list((SYS / "ieee80211").glob("*")), SIM.exists())
    require(command("blasto-hw").startswith("[absent]"), "Unexpected Wi-Fi baseline")
    command("sudo", "-n", "modprobe", "mac80211_hwsim", "radios=2")
    command("sudo", "-n", "udevadm", "settle")
    names = simulated_interfaces()
    ap, station = names
    print("BLASTO_WIFI_RADIOS", flush=True)
    cycle_power(names)
    ssid = "blasto-" + secrets.token_hex(6)
    key = secrets.token_hex(16)

    def manage(*args):
        return command("sudo", "-n", "nmcli", "--wait", "90", "connection", *args)

    for _ in range(60):
        if all(command("nmcli", "-g", "GENERAL.STATE", "device", "show", dev).startswith("30 ")
               for dev in (ap, station)):
            break
        time.sleep(1)
    else:
        raise RuntimeError("NetworkManager did not prepare both virtual radios")

    for dev, mode, suffix in ((ap, "ap", "1"), (station, "infrastructure", "2")):
        manage("add", "save", "no", "type", "wifi", "ifname", dev, "con-name", ssid + suffix, "ssid", ssid,
               "autoconnect", "no", "wifi.mode", mode, "wifi.band", "bg", "wifi.channel", "1",
               "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn", "wifi-sec.psk", key,
               "ipv4.method", "manual", "ipv4.addresses", "192.0.2." + suffix + "/30",
               "ipv4.never-default", "yes", "ipv6.method", "disabled")
    manage("up", "id", ssid + "1")
    print("BLASTO_WIFI_AP", flush=True)
    for marker in ("CONNECTED", "RECONNECTED"):
        manage("up", "id", ssid + "2")
        active = command("nmcli", "-g", "GENERAL.STATE", "device", "show", station).startswith("100 ")
        verify_peer(active, ssid, (NET / ap / "address").read_text().strip(), active_peer(station))
        require(not command("ip", "-4", "route", "show", "default") and
                not command("ip", "-6", "route", "show", "default"), "Unexpected default route")
        print("BLASTO_WIFI_" + marker, flush=True)
        manage("down", "id", ssid + "2")
    manage("down", "id", ssid + "1")
    manage("delete", "id", ssid + "2", "id", ssid + "1")
    command("sudo", "-n", "modprobe", "-r", "mac80211_hwsim")
    require(command("blasto-hw").startswith("[absent]") and set(NET.iterdir()) == {NET / "lo"},
            "Incomplete test cleanup")
    print("BLASTO_WIFI_CLEAN", flush=True)


if __name__ == "__main__":
    exercise()
