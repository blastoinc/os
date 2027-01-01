"""Verify the WPA3 trial without creating radios or accessing a network."""
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

import guest_network
import virtual_wifi as wifi


SCENARIOS = (
    "install", "installed", "recover", "restored", "wrong-phase", "core", "no-owner", "no-fresh",
    "products", "transaction", "console", "recovered-console", "console-live", "console-recovery",
    "sae-options", "psk-options", "no-lease", "peer-match", "peer-absent", "peer-address", "peer-name",
    "peer-mode", "peer-wpa", "peer-unknown-wpa", "peer-incomplete", "peer-transition", "peer-psk",
    "peer-group", "peer-pairwise", "peer-tkip", "association", "uppercase", "wrong-bssid", "wrong-network",
    "pending", "wpa2", "transition", "bad-group", "bad-pairwise", "bad-management", "optional", "disabled",
    "missing", "padded", "duplicate", "conflict", "invalid", "empty",
)


def route(case):
    phase = case if case in ("install", "installed", "recover", "restored") else "installed"
    if case == "wrong-phase":
        phase = "other"
    result = guest_network.devices(
        "wifi-sae", phase, owner=case != "no-owner", apps=case == "products",
        fresh=case != "no-fresh", transaction=case == "transaction", profile="core" if case == "core" else "desktop")
    return result == ["-nic", "none"]


def observe(case):
    phase = {"console": "installed", "recovered-console": "restored",
             "console-live": "install", "console-recovery": "recover"}[case]
    console = Mock()
    with redirect_stdout(StringIO()):
        guest_network.check(console, "wifi-sae", phase, b"")
    console.send.assert_called_once()
    stages = ("RADIOS", "DISABLED", "ENABLED", "AP", "SERVER", "SAE", "LEASE", "CONNECTED",
              "RELEASED", "SAE", "LEASE", "RECONNECTED", "RELEASED", "RULE_REMOVED", "CLEAN")
    return (b"python3 -I - --sae\n" in console.send.call_args.args[0] and
            [c.args[0] for c in console.wait.call_args_list] ==
            [b"BLASTO_WIFI_" + stage.encode() for stage in stages])


SSID = "blasto-test"
RADIO = "02:00:00:00:00:ab"


def peer(case):
    caps = {"HwAddress": RADIO.upper(), "Ssid": SSID.encode(), "Mode": 2, "WpaFlags": 0, "RsnFlags": 0x488}
    changes = {"peer-address": {"HwAddress": "02:00:00:00:00:ac"}, "peer-name": {"Ssid": b"another"},
               "peer-mode": {"Mode": 1}, "peer-wpa": {"WpaFlags": 0x188},
               "peer-transition": {"RsnFlags": 0x588}, "peer-psk": {"RsnFlags": 0x188},
               "peer-group": {"RsnFlags": 0x408}, "peer-pairwise": {"RsnFlags": 0x480},
               "peer-tkip": {"RsnFlags": 0x48c}}
    if case == "peer-unknown-wpa":
        del caps["WpaFlags"]
    elif case == "peer-incomplete":
        del caps["RsnFlags"]
    elif case not in ("peer-match", "peer-absent"):
        caps.update(changes[case])
    wifi.verify_peer(case != "peer-absent", SSID, RADIO, caps, sae=True)
    return True


def negotiated(case):
    fields = {"ssid": SSID, "bssid": RADIO, "id": "3", "pairwise_cipher": "CCMP", "group_cipher": "CCMP",
              "key_mgmt": "SAE", "pmf": "2", "mgmt_group_cipher": "BIP", "wpa_state": "COMPLETED"}
    changes = {"uppercase": ("bssid", RADIO.upper()), "wrong-bssid": ("bssid", "02:00:00:00:00:ac"),
               "wrong-network": ("ssid", "other"), "pending": ("wpa_state", "ASSOCIATING"),
               "wpa2": ("key_mgmt", "WPA2-PSK"), "transition": ("key_mgmt", "SAE WPA2-PSK"),
               "bad-group": ("group_cipher", "TKIP"), "bad-pairwise": ("pairwise_cipher", "TKIP"),
               "bad-management": ("mgmt_group_cipher", "NONE"), "optional": ("pmf", "1"),
               "disabled": ("pmf", "0"), "padded": ("pmf", " 2")}
    prefix = {"duplicate": "pmf=2\n", "conflict": "key_mgmt=WPA2-PSK\n", "invalid": "key_mgmt\n"}
    if case == "missing":
        del fields["pmf"]
    elif case == "empty":
        fields.clear()
    elif case != "association" and case not in prefix:
        key, value = changes[case]
        fields[key] = value
    status = prefix.get(case, "") + "".join(f"{key}={value}\n" for key, value in fields.items())
    wifi.verify_sae(status, SSID, RADIO)
    return True


def measure(index):
    case = SCENARIOS[index]
    try:
        if index < 10:
            return int(route(case))
        if index < 14:
            return int(observe(case))
        if case == "sae-options":
            return int(wifi.security_options(True) == (
                "wifi-sec.key-mgmt", "sae", "wifi-sec.pmf", "3",
                "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp"))
        if case == "psk-options":
            return int(wifi.security_options(False) == ("wifi-sec.key-mgmt", "wpa-psk"))
        if case == "no-lease":
            with patch.object(wifi, "command", side_effect=AssertionError("Started guest probes")):
                wifi.exercise(sae=True)
            return 1
        return int(peer(case) if case.startswith("peer-") else negotiated(case))
    except (RuntimeError, ValueError):
        return 0
