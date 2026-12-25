"""Verify the upgrade plan, checkpoint, and manual runner with no package or network changes."""
import network_fixture
import online_upgrade as upgrade


def measure(arch, case):
    if case >= 23:
        mode = {23: ("simulate",), 25: ("unknown",), 26: ("upgrade", "simulate")}.get(case, ("upgrade",))
        scenario = {27: 30, 28: 32, 29: 36}.get(case, 29)
        return int(network_fixture.connected(arch, scenario, *mode) == 2)
    try:
        if case < 5:
            upgrade.validate("desktop" if case == 3 else "core",
                             {1: "offline", 4: "isolated"}.get(case, "internet"), case != 2)
        elif case < 19:
            old = None if case in (5, 15) else "1.30-1"
            new = {5: "1.30-1", 16: "1.33-1", 17: "1.29-1~bpo13+1"}.get(case, "1.33-1~bpo13+1")
            previous = " [1.20-1]" if case == 14 else f" [{old}]" if old else ""
            cpu = ("amd64" if arch == "arm64" else "arm64") if case == 11 else arch
            origin = "Debian:13.8/stable" if case == 5 else "Debian Backports:stable-backports"
            suffix = f"({new} {origin} [{cpu}])"
            plan = f"Inst iotop-c{previous} {suffix}\nConf iotop-c {suffix}\n"
            if case in (7, 8, 9):
                plan += ("Inst additional", "Remv other", "Purg other")[case - 7] + "\n"
            elif case == 10:
                plan = ""
            elif case == 12:
                plan = plan.replace("Conf iotop-c", "Conf extra")
            elif case == 13:
                plan = plan.replace("iotop-c", "other")
            elif case == 18:
                plan += plan
            return int(upgrade.candidate(plan, arch, old) == new)
        else:
            key = "20261225T130000Z-0123456789ab"
            entry = f"Blasto checkpoint {key} verified (estimate 32 MiB)\n"
            log = (entry, "", entry + entry, entry.replace(key, "invalid"))[case - 19]
            return int(upgrade.checkpoint(log) == key)
    except ValueError:
        return 0
    return 1
