"""Exercise the guest's checks without loading a driver, starting a radio or opening D-Bus."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

import guest_network
import virtual_wifi as wifi


def observation(scenario):
    on = scenario not in (24, 27, 28, 33)
    state = "enabled" if on else "disabled"
    flags = [("0", "0" if on else "1")] * 2
    advice = ["[untested] No scan." if on else "[disabled] Turned off."] * 2
    if scenario in (25, 26):
        state = "disabled" if scenario == 25 else "unknown"
    elif scenario in (27, 28, 31, 35):
        flags[1] = {27: ("0", "0"), 28: ("1", "1"), 31: ("0", "00"), 35: ("?", "0")}[scenario]
    elif scenario in (29, 30):
        flags = flags[:1] if scenario == 29 else flags + flags[:1]
    elif scenario == 32:
        advice.pop()
    elif scenario in (33, 34):
        advice[1] = "[untested] No scan." if scenario == 33 else "[scanned] Unsupported scan."
    return int(wifi.power_matches(on, state, flags, advice))


def exercise_switches(root, scenario):
    sysfs = root / "class"
    net = sysfs / "net"
    module = root / "mac80211_hwsim"
    module.mkdir()
    (sysfs / "rfkill").mkdir(parents=True)
    names = ["wlan0", "wlan1"]
    for i, name in enumerate(names):
        phy = sysfs / "ieee80211" / f"phy{i}"
        driver = phy / "device/driver"
        driver.mkdir(parents=True)
        (driver / "module").symlink_to(root if scenario == 44 and i == 0 else module)
        (net / name).mkdir(parents=True)
        (net / name / "phy80211").symlink_to(phy)
        if scenario == 41 and i == 1:
            continue
        local = phy / f"rfkill{i}"
        switch = root / "foreign" if scenario == 43 and i == 1 else local
        switch.mkdir()
        if switch != local:
            local.symlink_to(switch)
        (sysfs / "rfkill" / local.name).symlink_to(switch)
        (switch / "type").write_text("bluetooth" if scenario == 40 and i == 1 else "wlan")
        (switch / "hard").write_text("0\n")
        (switch / "soft").write_text("0\n")
    if scenario == 38:
        (sysfs / "rfkill/rfkill2").mkdir()
    elif scenario == 39:
        (sysfs / "ieee80211/phy2").mkdir()
    elif scenario == 42:
        (sysfs / "ieee80211/phy1/rfkill2").mkdir()

    actions = []
    delays = []
    inspect = wifi.switches
    checks = 0

    def switches(names):
        nonlocal checks
        checks += 1
        if scenario == 51 and checks == 2:
            raise RuntimeError("Transient failure immediately before power off")
        return inspect(names)

    def run(*args):
        if args[:5] == ("sudo", "-n", "nmcli", "radio", "wifi"):
            action = args[5]
            actions.append(action)
            if action == "off" and scenario == 45:
                raise RuntimeError("Test failure while switching off")
            if action == "off" and scenario == 48:
                (sysfs / "rfkill/rfkill2").mkdir()
            if action != "on" or scenario != 47:
                for p in (sysfs / "rfkill").glob("rfkill*"):
                    (p / "soft").write_text("1" if action == "off" else "0")
            return ""
        blocked = (sysfs / "rfkill/rfkill0/soft").read_text().strip() == "1"
        if args == ("nmcli", "radio", "wifi"):
            return "disabled" if blocked else "enabled"
        assert args == ("blasto-hw",)
        stale = scenario == 46 or (scenario == 37 and not delays)
        line = "[disabled] Turned off." if blocked and not stale else "[untested] No scan."
        return line + "\n" + line

    transcript = StringIO()
    passed = True
    with patch.multiple(wifi, SYS=sysfs, NET=net, SIM=module, command=run, switches=switches), \
            patch.object(wifi.time, "sleep", delays.append), redirect_stdout(transcript):
        try:
            wifi.cycle_power(names)
        except RuntimeError:
            passed = False
    expected = [] if 38 <= scenario <= 44 or scenario == 51 else ["off"] if scenario == 48 else ["off", "on"]
    assert actions == expected
    if scenario == 51:
        assert checks == 2
    if scenario == 37:
        assert delays == [1]
    markers = transcript.getvalue().splitlines()
    assert markers == (["BLASTO_WIFI_DISABLED", "BLASTO_WIFI_ENABLED"] if passed else
                       ["BLASTO_WIFI_DISABLED"] if scenario == 47 else [])
    return int(passed)


def observe_stages(phase):
    console = Mock()
    with redirect_stdout(StringIO()):
        guest_network.check(console, "virtual-wifi", phase, b"")
    console.send.assert_called_once()
    stages = ("RADIOS", "DISABLED", "ENABLED", "AP", "CONNECTED", "RECONNECTED", "CLEAN")
    return int([c.args[0] for c in console.wait.call_args_list] ==
               [b"BLASTO_WIFI_" + stage.encode() for stage in stages])


def measure(arch, scenario):
    if 23 <= scenario <= 35:
        return observation(scenario)
    if 36 <= scenario <= 48 or scenario == 51:
        with tempfile.TemporaryDirectory() as folder:
            return exercise_switches(Path(folder), scenario)
    if scenario in (49, 50):
        return observe_stages("installed" if scenario == 49 else "restored")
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
