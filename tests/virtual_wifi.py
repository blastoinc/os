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
    paths = [p for p in NET.iterdir() if (p / "phy80211").is_dir()]
    ap, station = radios({p.name: ((p / "phy80211").resolve(strict=True),
                                  (p / "phy80211/device/driver/module").resolve(strict=True)) for p in paths})
    report = command("blasto-hw").splitlines()
    require(len(report) == 2 and all(row.startswith("[untested]") for row in report),
            "Expected two untested interfaces")
    print("BLASTO_WIFI_RADIOS", flush=True)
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
