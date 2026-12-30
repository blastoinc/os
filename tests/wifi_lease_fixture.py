"""Simulate DHCP verification without starting a service, reading an interface or using sudo."""
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

import guest_network
import virtual_wifi as wifi


SCENARIOS = (
    "install", "installed", "recover", "restored", "wrong-phase", "core", "no-owner", "no-fresh",
    "products", "transaction", "console", "recovered-console", "console-live", "console-recovery",
    "unchanged", "ap", "client", "lease", "one-second", "full-term", "no-options", "missing-option",
    "other-server", "prefix-server", "short-offer", "unit", "no-client", "duplicate", "wrong-client",
    "no-address", "extra-address", "other-ip", "mask", "ipv6", "scope", "expired", "too-long", "permanent",
    "string", "bool", "static", "dynamic-text", "down", "delayed", "leftover", "connected",
    "server-existing", "server-start", "socket-running", "unknown-service", "other-radio", "rule-exists",
    "rule-changed", "start-failed", "reload-failed", "reconfigure-failed", "server-delay", "missing-rule",
    "missing-service-ip", "station-failed", "stop-failed", "restore-failed",
)


def route(case):
    phase = case if case in ("install", "installed", "recover", "restored") else "installed"
    if case == "wrong-phase":
        phase = "other"
    result = guest_network.devices(
        "wifi-lease", phase, owner=case != "no-owner", apps=case == "products",
        fresh=case != "no-fresh", transaction=case == "transaction", profile="core" if case == "core" else "desktop")
    return result == ["-nic", "none"]


def observe(case):
    phase = {"console": "installed", "recovered-console": "restored",
             "console-live": "install", "console-recovery": "recover"}[case]
    console = Mock()
    with redirect_stdout(StringIO()):
        guest_network.check(console, "wifi-lease", phase, b"")
    console.send.assert_called_once()
    stages = ("RADIOS", "DISABLED", "ENABLED", "AP", "SERVER", "LEASE", "CONNECTED", "RELEASED",
              "LEASE", "RECONNECTED", "RELEASED", "RULE_REMOVED", "CLEAN")
    return (b"python3 -I - --lease\n" in console.send.call_args.args[0] and
            [c.args[0] for c in console.wait.call_args_list] ==
            [b"BLASTO_WIFI_" + stage.encode() for stage in stages])


def check_options(case):
    if case == "client":
        options = wifi.address_options(True, "2")
        return options == ("ipv4.method", "auto", "ipv4.may-fail", "no", "ipv4.dhcp-timeout", "35")
    return all(wifi.address_options(case == "ap", suffix) ==
               ("ipv4.method", "manual", "ipv4.addresses", "192.0.2." + suffix + "/30")
               for suffix in ("1", "2") if case != "ap" or suffix == "1")


def check_client(case):
    options = {"dhcp_server_identifier": "192.0.2.1", "dhcp_lease_time": "600"}
    if case == "no-options":
        options = None
    elif case == "missing-option":
        options.pop("dhcp_server_identifier")
    elif case in ("other-server", "prefix-server"):
        options["dhcp_server_identifier"] = "192.0.2.11" if case == "prefix-server" else "192.0.2.2"
    elif case in ("short-offer", "unit"):
        options["dhcp_lease_time"] = "60" if case == "short-offer" else "600s"
    period = {"one-second": 1, "full-term": 600, "expired": 0, "too-long": 601, "permanent": 4294967295,
              "string": "598", "bool": True}.get(case, 598)
    row = {"family": "inet", "scope": "global", "local": "192.0.2.2", "prefixlen": 30,
           "valid_life_time": period, "dynamic": True}
    row.update({"other-ip": {"local": "192.0.2.1"}, "mask": {"prefixlen": 24},
                "ipv6": {"family": "inet6"}, "scope": {"scope": "host"}, "static": {"dynamic": False},
                "dynamic-text": {"dynamic": "true"}}.get(case, {}))
    entries = [row] * {"no-address": 0, "extra-address": 2}.get(case, 1)
    devices = [{"ifname": "ap" if case == "wrong-client" else "client", "addr_info": entries}]
    devices *= {"no-client": 0, "duplicate": 2}.get(case, 1)
    wifi.verify_lease("client", options, devices)
    return True


def disconnect(case):
    waits = []

    def run(*args):
        if args == ("nmcli", "-g", "GENERAL.STATE", "device", "show", "client"):
            return "100 (connected)" if case == "connected" else "30 (disconnected)"
        assert args == ("ip", "-o", "-4", "address", "show", "dev", "client")
        if case == "leftover" or case == "delayed" and not waits:
            return "192.0.2.2/30"
        return ""

    with patch.object(wifi, "command", run), patch.object(wifi.time, "sleep", waits.append):
        wifi.check_disconnected("client")
    assert waits == ([1] if case == "delayed" else [])
    return True


def server(case):
    before = ("active", "active") if case == "server-existing" else (
        "inactive", "active") if case == "socket-running" else (
        "activating", "inactive") if case == "unknown-service" else ("inactive", "inactive")
    unit = "systemd-networkd.service"
    socket = "systemd-networkd.socket"
    devices = ["ap", "station"]
    added = []
    actions = []
    sleeps = []
    state = dict(zip((unit, socket), before))
    observations = StringIO()

    def switches(names):
        assert names == devices
        if case == "other-radio":
            raise RuntimeError("Unexpected radio")

    def run(*args):
        if args[:5] == ("sudo", "-n", "/usr/bin/python3", "-IB", "-c"):
            assert args[7:] == tuple(devices)
            assert args[5] == "RULE = " + repr(wifi.SERVER_RULE) + "\n" + wifi.WRITE_RULE
            compile(args[5], "server", "exec")
            action = args[6]
            added.append(action)
            if (case, action) in (("rule-exists", "add"), ("rule-changed", "delete")):
                raise RuntimeError("File conflict")
            return ""
        if args[:-1] == ("systemctl", "show", "-p", "ActiveState", "--value"):
            return state[args[-1]]
        if args == ("networkctl", "status", "ap", "--no-pager"):
            if case == "server-delay" and not sleeps:
                return ""
            rule = "" if case == "missing-rule" else "00-blasto-wifi-lease.network"
            address = "" if case == "missing-service-ip" else "192.0.2.1"
            return rule + "\n" + address
        assert args[:2] == ("sudo", "-n")
        action = args[3]
        actions.append(action)
        if action == "start":
            assert args[2:] == ("systemctl", "start", unit)
            state.update({unit: "active", socket: "active"})
        elif action == "stop":
            assert args[2:] == (("systemctl", "stop", unit) if before[1] == "active" else
                                ("systemctl", "stop", unit, socket))
            if case != "restore-failed":
                state.update({key: "inactive" for key in args[4:]})
        else:
            assert args[2:] in (("networkctl", "reload"), ("networkctl", "reconfigure", "ap"))
        if case == action + "-failed":
            raise RuntimeError("Service error")
        return ""

    ok = False
    with patch.object(wifi, "command", run), patch.object(wifi, "switches", switches), \
            patch.object(wifi.time, "sleep", sleeps.append), redirect_stdout(observations):
        try:
            with wifi.lease_server(devices):
                assert added == ["add"]
                assert state[unit] == "active"
                if case == "station-failed":
                    raise RuntimeError("Client refused")
        except RuntimeError:
            pass
        else:
            ok = True
    if case in ("unknown-service", "other-radio", "rule-exists"):
        assert not actions and added == (["add"] if case == "rule-exists" else [])
    else:
        assert added == ["add", "delete"]
        if before[0] == "active":
            assert "start" not in actions and "stop" not in actions
        elif case != "rule-changed":
            assert actions[0] == "start" and actions[-1] == "stop"
    if case == "server-delay":
        assert sleeps == [1]
    assert ("BLASTO_WIFI_RULE_REMOVED" in observations.getvalue()) == ok
    return int(ok)


def measure(index):
    case = SCENARIOS[index]
    try:
        if index < 10:
            return int(route(case))
        if index < 14:
            return int(observe(case))
        if index < 17:
            return int(check_options(case))
        if index < 42:
            return int(check_client(case))
        if index < 46:
            return int(disconnect(case))
        return server(case)
    except (RuntimeError, ValueError):
        return 0
