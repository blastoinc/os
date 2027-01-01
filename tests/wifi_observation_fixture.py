"""Build radio entries under a temporary sysfs root and simulate read-only D-Bus calls."""
from contextlib import redirect_stderr, redirect_stdout
import csv
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import wifi_observation as obs

TABLE = Path(__file__).resolve().parents[1] / "evidence/drivers/wireless-bindings.csv"
SECRET = "private0"


def fake_manager(name, n):
    fields = {"Interface": name, "DeviceType": 2, "State": 100, "Mode": 2, "FirmwareMissing": False}
    changes = {
        31: {"State": 30}, 32: {"State": 10}, 33: {"State": 20}, 34: {"State": 120},
        35: {"State": 60}, 36: {"Mode": 3}, 37: {"Mode": 1}, 38: {"Mode": 4},
        39: {"Mode": 88}, 40: {"State": 20, "FirmwareMissing": True}, 41: {"FirmwareMissing": 1},
        42: {"Interface": "other"}, 43: {"DeviceType": 1}, 44: {"State": "100"},
        45: {"State": 988}, 46: {"Mode": True},
    }
    fields.update(changes.get(n, {}))
    visited = []
    service = ":1.32"
    device = obs.BASE + "/Devices/8"

    def call(owner, path, interface, method, params, reply, flags, timeout, cancel):
        assert flags == 1 and timeout == 2000 and reply is None and cancel is None
        kind, args = params
        visited.append(method)
        if method == "GetNameOwner":
            assert owner == interface == "org.freedesktop.DBus" and path == "/org/freedesktop/DBus"
            assert kind == "(s)" and args == (obs.NM,)
            if n == 47:
                raise OSError(SECRET)
            return SimpleNamespace(unpack=lambda: (service,))
        assert owner == service
        if method == "GetDeviceByIpIface":
            assert path == obs.BASE and interface == obs.NM and kind == "(s)" and args == (name,)
            return SimpleNamespace(unpack=lambda: ("/" + SECRET if n == 48 else device,))
        assert method == "Get" and path == device and interface == "org.freedesktop.DBus.Properties"
        iface, key = args
        assert kind == "(ss)" and iface == obs.NM + (".Device.Wireless" if key == "Mode" else ".Device")
        result = fields[key]
        if n == 49 and key == "State":
            fields[key] = 30
        if n == 50 and key == "FirmwareMissing":
            fields[key] = True
        return SimpleNamespace(unpack=lambda: (result,))

    def connect(address, flags, auth, cancel):
        assert address == "unix:path=/run/dbus/system_bus_socket" and flags == 6 and auth is cancel is None
        return SimpleNamespace(call_sync=call)

    gio = SimpleNamespace(DBusConnection=SimpleNamespace(new_for_address_sync=connect),
                          DBusConnectionFlags=SimpleNamespace(AUTHENTICATION_CLIENT=2, MESSAGE_BUS_CONNECTION=4),
                          DBusCallFlags=SimpleNamespace(NO_AUTO_START=1))
    fake = SimpleNamespace(Gio=gio, GLib=SimpleNamespace(Variant=lambda *x: x, Error=OSError))
    with patch.dict(sys.modules, {"gi.repository": None if n == 51 else fake}):
        result = obs.manager(name)
    assert bool(visited) == (n != 51)
    return result


def device(root, number, bus, binding, n):
    node = root / "devices" / ("adapter" + str(number))
    wifi = node / "net" / (SECRET + str(number))
    phy = node / "ieee80211" / ("phy" + str(number))
    path = root / "bus" / bus
    driver = path / "drivers" / binding
    module = root / "module" / ("mac80211_hwsim" if n == 16 else obs.MODULES.get(binding, binding))
    for folder in (phy, wifi, driver, module):
        folder.mkdir(parents=True, exist_ok=True)
    (root / "class/net" / wifi.name).symlink_to(wifi)
    (root / "class/ieee80211" / phy.name).symlink_to(phy)
    (wifi / "phy80211").symlink_to(root if n == 55 else phy)
    (wifi / "ifindex").write_text(SECRET if n == 54 else str(number + 1))
    if n != 29:
        (wifi / "carrier").write_text({28: "0", 30: SECRET}.get(n, "1"))
    (phy / "device").symlink_to(root if n == 20 else node)
    (node / "subsystem").symlink_to(path)
    (node / "driver").symlink_to(driver)
    (driver / node.name).symlink_to(root if n == 19 else node)
    if n != 21 and not (driver / "module").exists():
        (driver / "module").symlink_to(module)
    if n != 25:
        switch = phy / "rfkill0"
        switch.mkdir()
        (switch / "type").write_text("wlan")
        (switch / "hard").write_text(SECRET if n == 27 else str(int(n in (22, 24))))
        (switch / "soft").write_text(str(int(n in (23, 24))))
        if n == 26:
            (phy / "rfkill1").mkdir()
    return wifi, phy


def classify(row):
    entries = row.split()
    assert len(entries) == 6
    values = dict(pair.split("=") for pair in entries)
    assert list(values) == ["bus", "driver", "radio", "carrier", "manager", "firmware-warning"]
    if values["bus"] == "simulated":
        assert values["driver"] == "mac80211_hwsim"
        return 10
    if "unknown" in values.values():
        return 2
    if values["firmware-warning"] == "yes":
        return 6
    if values["radio"] != "open":
        return 8
    if values["carrier"] == "no":
        return 9
    return {"station": 4, "access-point": 5, "disconnected": 3}.get(values["manager"], 7)


def snapshot(root, n, arch):
    with TABLE.open() as source:
        table = list(csv.DictReader(source))
        pairs = [(row["bus"], row["binding"]) for row in table]
        assert all(obs.MODULES.get(row["binding"], row["binding"]) == row["module"] for row in table)
    assert len(pairs) == 15 and set(pairs) == {(k, v) for k, names in obs.BINDINGS.items() for v in names}
    (root / "class/net/lo").mkdir(parents=True)
    (root / "class/ieee80211").mkdir()
    bus, driver = pairs[n - 1] if 1 <= n <= 15 else ("pci", "iwlwifi")
    if n == 17:
        driver = SECRET
    if n == 18:
        bus = "usb"
    total = {0: 0, 56: 2, 57: 17}.get(n, 1)
    for i in range(total):
        wifi, phy = device(root, i, bus, driver, n)

    def lookup(name):
        if n == 52:
            (wifi / "carrier").write_text("0")
        if n == 53:
            (wifi / "ifindex").write_text("123")
        return fake_manager(name, n)

    cpu = {"amd64": "x86_64", "arm64": "aarch64"}[arch]
    with patch.object(obs.subprocess, "run", side_effect=AssertionError("Unexpected command")):
        output = obs.report(root, cpu, "unknown", lookup)
    assert all(s not in output for s in (SECRET, str(root), "phy0", ":1.32"))
    header, *items = output.splitlines()
    assert header == f"Wi-Fi observation | cpu={arch} virtualization=unknown interfaces={total}"
    assert len(items) == total and items == sorted(items)
    if not items:
        return 1
    if len(items) == 2:
        assert all(classify(row) == 4 for row in items)
        return 11
    row, = items
    if 1 <= n <= 15:
        assert row == (f"bus={bus} driver={driver} radio=open carrier=yes "
                       "manager=station firmware-warning=no")
    if 17 <= n <= 21:
        assert row.startswith("bus=unknown driver=unknown ")
    if 22 <= n <= 27:
        assert "radio=" + {22: "hardware-blocked", 23: "software-blocked", 24: "both-blocked"}.get(n, "unknown") in row
    if n in (29, 30):
        assert "carrier=unknown" in row
    if 31 <= n <= 40:
        key = {31: "disconnected", 32: "unmanaged", 33: "unavailable", 34: "failed", 35: "authentication",
               36: "access-point", 37: "ad-hoc", 38: "mesh", 39: "active", 40: "unavailable"}[n]
        assert "manager=" + key + " " in row
    if 41 <= n <= 51:
        assert "manager=unknown " in row
    return classify(row)


def measure(n, arch):
    if n < 58:
        with TemporaryDirectory() as tmp:
            try:
                return snapshot(Path(tmp), n, arch)
            except ValueError:
                if 52 <= n <= 55 or n == 57:
                    return 0
                raise
    if n < 62:
        rc, raw = {58: (1, b"none\n"), 59: (0, b"qemu\n"), 60: (1, b"private\n"), 61: (0, b"")}[n]
        with patch.object(obs.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, raw)) as run:
            context = obs.environment()
            assert run.call_args.args == (["/usr/bin/systemd-detect-virt"],)
        return {"none-detected": 12, "vm-or-container": 13, "unknown": 2}[context]
    out = io.StringIO()
    uid = 0 if n == 62 else 1000
    with patch.object(obs.os, "getuid", return_value=uid), patch.object(obs.os, "geteuid", return_value=uid), \
            patch.object(obs, "environment", side_effect=AssertionError), redirect_stdout(out), redirect_stderr(out):
        rc = obs.main([] if n == 62 else [SECRET])
    assert rc == 2 and SECRET not in out.getvalue()
    return 0
