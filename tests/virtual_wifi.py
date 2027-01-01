"""Run inside a fresh offline Desktop test VM. No host or physical radio."""
from contextlib import contextmanager, nullcontext
import json
import os
import sys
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


def security_options(sae):
    if sae:
        # NetworkManager assigns 3 to its "required" PMF setting.
        # Restrict the pairwise list too. The AP derives its group cipher from it.
        return ("wifi-sec.key-mgmt", "sae", "wifi-sec.pmf", "3",
                "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp")
    return ("wifi-sec.key-mgmt", "wpa-psk")


def verify_sae(status, ssid, address):
    # wpa_cli status describes the actual association. Require the AP to
    # mandate protected management frames. Do not print the status or profile.
    expected = {"key_mgmt": "SAE", "pmf": "2", "wpa_state": "COMPLETED", "ssid": ssid,
                "mgmt_group_cipher": "BIP", "bssid": address.lower(),
                "pairwise_cipher": "CCMP", "group_cipher": "CCMP"}
    observed = {}
    for line in status.splitlines():
        key, separator, value = line.partition("=")
        if key in expected:
            require(separator and key not in observed, "Ambiguous Wi-Fi status")
            observed[key] = value.lower() if key == "bssid" else value
    require(observed == expected, "Expected WPA3 Personal with required management frame protection")


def verify_peer(active, ssid, address, props, *, sae=False):
    require(active and re.fullmatch(r"[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}", address) and
            props.get("HwAddress", "").upper() == address.upper() and
            bytes(props.get("Ssid", [])).decode("ascii", "replace") == ssid and props.get("Mode") == 2,
            "The active access point must be the other test radio")
    # NetworkManager uses 0x400 for SAE, 0x100 for PSK and 0x088 for pairwise and group CCMP.
    flags = props.get("RsnFlags", 0)
    if sae:
        require(flags == 0x488 and props.get("WpaFlags") == 0,
                "Expected only SAE with CCMP and no WPA fallback")
    else:
        require(flags & 0x108 == 0x108, "Missing WPA2 test capabilities")


def wireless_properties(station, *, lease=False):
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    nm = "org.freedesktop.NetworkManager"

    def call(path, interface, method, params):
        return bus.call_sync(nm, path, interface, method, params, None,
                             Gio.DBusCallFlags.NONE, 10000, None).unpack()[0]

    device = call("/org/freedesktop/NetworkManager", nm, "GetDeviceByIpIface",
                  GLib.Variant("(s)", (station,)))
    interface = "org.freedesktop.DBus.Properties"
    if lease:
        config = call(device, interface, "Get", GLib.Variant("(ss)", (nm + ".Device", "Dhcp4Config")))
        require(config != "/", "Missing NetworkManager DHCP configuration")
        return call(config, interface, "Get", GLib.Variant("(ss)", (nm + ".DHCP4Config", "Options")))
    peer = call(device, interface, "Get",
                GLib.Variant("(ss)", (nm + ".Device.Wireless", "ActiveAccessPoint")))
    require(peer != "/", "No active access point")
    return call(peer, interface, "GetAll", GLib.Variant("(s)", (nm + ".AccessPoint",)))


# This file lives under /run only for the two simulated connections.
SERVER_RULE = """[Match]
Name={ap}

[Link]
ActivationPolicy=manual
RequiredForOnline=no

[Network]
Address=192.0.2.1/30
LinkLocalAddressing=no
DHCPServer=yes
IPv6AcceptRA=no
ConfigureWithoutCarrier=yes
KeepConfiguration=yes

[DHCPServer]
PoolOffset=2
PoolSize=1
EmitDNS=no
EmitRouter=no
EmitNTP=no
DefaultLeaseTimeSec=600
MaxLeaseTimeSec=600
"""

# Pass fixed Python code as an argument to the guest interpreter. Check
# both devices again in the privileged process. Never replace a rule.
WRITE_RULE = """
import os
from pathlib import Path
import re
import sys

action, ap, client = sys.argv[1:]
if os.getuid() != 0 or action not in ("add", "delete") or client == ap:
    sys.exit(1)
for device in (ap, client):
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,14}", device):
        sys.exit(1)
    module = Path("/sys/class/net", device, "phy80211/device/driver/module")
    if module.resolve(strict=True) != Path("/sys/module/mac80211_hwsim"):
        sys.exit(1)
folder = Path("/run/systemd/network")
if folder.resolve() != folder:
    sys.exit(1)
folder.mkdir(parents=True, mode=0o755, exist_ok=True)
if folder.stat().st_uid != 0 or folder.stat().st_mode & 0o022:
    sys.exit(1)
rule = folder / "00-blasto-wifi-lease.network"
text = RULE.format(ap=ap)
if action == "add":
    with rule.open("x") as stream:
        stream.write(text)
else:
    if rule.resolve() != rule or not rule.is_file() or rule.stat().st_uid != 0 or rule.read_text() != text:
        sys.exit(1)
    rule.unlink()
"""


def rule(names, action):
    switches(names)
    script = "RULE = " + repr(SERVER_RULE) + "\n" + WRITE_RULE
    command("sudo", "-n", "/usr/bin/python3", "-IB", "-c", script, action, *names)


@contextmanager
def lease_server(names):
    # No Ethernet adapter, no other Wi-Fi device and no Internet route.
    # Start the server only after NetworkManager has created the local AP.
    unit = "systemd-networkd.service"
    query = ("systemctl", "show", "-p", "ActiveState", "--value")
    socket = "systemd-networkd.socket"
    state = [command(*query, item) for item in (unit, socket)]
    require(state in (["active", "active"], ["inactive", "inactive"], ["inactive", "active"]),
            "Unexpected initial state of the test DHCP service")
    rule(names, "add")
    try:
        if state[0] == "inactive":
            command("sudo", "-n", "systemctl", "start", unit)
        command("sudo", "-n", "networkctl", "reload")
        command("sudo", "-n", "networkctl", "reconfigure", names[0])
        for _ in range(25):
            status = command("networkctl", "status", names[0], "--no-pager")
            if "00-blasto-wifi-lease.network" in status and "192.0.2.1" in status:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Test server did not start")
        print("BLASTO_WIFI_SERVER", flush=True)
        yield
    finally:
        rule(names, "delete")
        if state[0] == "active":
            command("sudo", "-n", "networkctl", "reload")
        else:
            stop = (unit, socket) if state[1] == "inactive" else (unit,)
            command("sudo", "-n", "systemctl", "stop", *stop)
        require([command(*query, item) for item in (unit, socket)] == state,
                "Could not restore the initial service state")
    print("BLASTO_WIFI_RULE_REMOVED", flush=True)


def address_options(dynamic, suffix):
    if dynamic and suffix == "2":
        return ("ipv4.method", "auto", "ipv4.may-fail", "no", "ipv4.dhcp-timeout", "35")
    return ("ipv4.method", "manual", "ipv4.addresses", "192.0.2." + suffix + "/30")


def verify_lease(station, options, devices):
    # NetworkManager reports DHCP options over D-Bus. Also require a single
    # finite-lived address in the kernel, not just an active Wi-Fi profile.
    require(isinstance(options, dict) and options.get("dhcp_server_identifier") == "192.0.2.1" and
            options.get("dhcp_lease_time") == "600", "Expected a lease from the simulated access point")
    require(isinstance(devices, list) and len(devices) == 1 and isinstance(devices[0], dict) and
            devices[0].get("ifname") == station, "Expected the simulated client")
    rows = devices[0].get("addr_info")
    require(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict),
            "Expected one IPv4 address")
    row = rows[0]
    remaining = row.get("valid_life_time")
    require(row.get("family") == "inet" and row.get("scope") == "global" and
            row.get("local") == "192.0.2.2" and row.get("prefixlen") == 30 and
            row.get("dynamic") is True and type(remaining) is int and 1 <= remaining <= 600,
            "Unexpected address or lifetime on the simulated client")


def check_disconnected(station):
    for _ in range(20):
        if (command("nmcli", "-g", "GENERAL.STATE", "device", "show", station).startswith("30 ") and
                not command("ip", "-o", "-4", "address", "show", "dev", station)):
            return
        time.sleep(1)
    raise RuntimeError("Disconnect did not remove the simulated lease address")


def exercise(dynamic=False, *, sae=False):
    require(not sae or dynamic, "The WPA3 trial requires DHCP")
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
               *security_options(sae), "wifi-sec.proto", "rsn", "wifi-sec.psk", key,
               *address_options(dynamic, suffix),
               "ipv4.never-default", "yes", "ipv6.method", "disabled")
    manage("up", "id", ssid + "1")
    print("BLASTO_WIFI_AP", flush=True)
    with (lease_server(names) if dynamic else nullcontext()):
        for marker in ("CONNECTED", "RECONNECTED"):
            manage("up", "id", ssid + "2")
            active = command("nmcli", "-g", "GENERAL.STATE", "device", "show", station).startswith("100 ")
            address = (NET / ap / "address").read_text().strip()
            verify_peer(active, ssid, address, wireless_properties(station), sae=sae)
            if sae:
                switches(names)
                status = command("sudo", "-n", "/usr/sbin/wpa_cli", "-i", station, "status")
                verify_sae(status, ssid, address)
                print("BLASTO_WIFI_SAE", flush=True)
            require(not command("ip", "-4", "route", "show", "default") and
                    not command("ip", "-6", "route", "show", "default"), "Unexpected default route")
            if dynamic:
                switches(names)
                verify_lease(station, wireless_properties(station, lease=True),
                             json.loads(command("ip", "-j", "-4", "address", "show", "dev", station)))
                print("BLASTO_WIFI_LEASE", flush=True)
            print("BLASTO_WIFI_" + marker, flush=True)
            manage("down", "id", ssid + "2")
            if dynamic:
                check_disconnected(station)
                print("BLASTO_WIFI_RELEASED", flush=True)
    manage("down", "id", ssid + "1")
    manage("delete", "id", ssid + "2", "id", ssid + "1")
    command("sudo", "-n", "modprobe", "-r", "mac80211_hwsim")
    require(command("blasto-hw").startswith("[absent]") and set(NET.iterdir()) == {NET / "lo"},
            "Incomplete test cleanup")
    print("BLASTO_WIFI_CLEAN", flush=True)


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["--lease"], ["--sae"]), "Unexpected test option")
    exercise(dynamic=bool(sys.argv[1:]), sae=sys.argv[1:] == ["--sae"])
