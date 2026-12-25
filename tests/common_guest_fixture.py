"""Observe parsing, workflow selection and refusal before dispatch to a real VM."""
import common_guest as guest
import network_fixture


def measure(arch, case):
    try:
        if case <= 6 or case == 30:
            guest.validate({1: "desktop", 2: "other"}.get(case, "core"),
                           {3: "offline", 4: "isolated", 30: "mirror"}.get(case, "internet"),
                           case != 5, case == 6)
        elif case < 15:
            label = {7: b"Browse the web", 14: b"Firefox ESR"}.get(case, b"htop (htop)")
            rows = [
                "  1. Browse the web\n", "  1. tmux (tmux)\r\n  23. htop (htop) · Monitor processes.\r\n",
                "  2. htop (htop)\n  3. htop (htop)\n", "  9. htop (htop) extra\n",
                "  0. htop (htop)\n", "  100. htop (htop)\n", "", "  2. Firefox ESR\r\n",
            ]
            return int(guest.number(rows[case - 7].encode(), label))
        elif case < 21:
            key = b"20261225T011010Z-0abcdef00123"
            record = b"Blasto checkpoint " + key + b" verified (estimate 23 MiB)\r\n"
            log = {17: b"", 18: b"prefix " + record, 19: record * 2,
                   20: record.replace(key, b"invalid")}.get(case, record)
            guest.checkpoint(log, key if case == 16 else b"initial")
        elif case == 31:
            guest.check(None, "core", "install", None, None)
        else:
            options = ("apps", "upgrade") if case == 29 else ("apps",)
            scenario = (29, 30, 31, 32, 34, 35, 36, 37, 29)[case - 21]
            return int(network_fixture.connected(arch, scenario, *options) == 2)
    except ValueError:
        return 0
    return 1
