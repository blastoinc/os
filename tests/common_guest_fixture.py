"""Observe parsing, workflow selection and refusal before dispatch to a real VM."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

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
        elif case >= 32:
            phase = "installed" if case in (32, 33, 44) else "install" if case == 37 else "restored"
            query, test = guest.cache_checks(phase)
            with TemporaryDirectory() as tmp:
                cache = Path(tmp) / "blasto-common-test"
                if case in (33, 34, 35, 41, 42, 43):
                    cache.mkdir()
                if case == 35:
                    (cache / "archives").mkdir()
                    (cache / "archives/package.deb").write_bytes(b"test")
                elif case in (38, 39):
                    cache.write_bytes(b"" if case == 38 else b"archive")
                elif case in (40, 44):
                    empty = Path(tmp) / "empty"
                    empty.mkdir()
                    cache.symlink_to(empty, target_is_directory=True)
                elif case == 41:
                    (cache / "empty").mkdir()
                elif case in (42, 43):
                    other = Path(tmp) / "blasto-common-other"
                    other.mkdir()
                    if case == 43:
                        (other / ".index").touch()
                (Path(tmp) / "unrelated").touch()
                # Execute the guest's exact find predicate unprivileged in scratch space.
                command = query.replace(b"sudo -n find ", b"find ").replace(b"/var/cache/apt", b".")
                assert command.startswith(b"cache=$(find . ")
                return int(subprocess.run(["bash", "-ec", command + b" && " + test], cwd=tmp).returncode == 0)
        elif case == 31:
            guest.check(None, "core", "install", None, None)
        else:
            options = ("apps", "upgrade") if case == 29 else ("apps",)
            scenario = (29, 30, 31, 32, 34, 35, 36, 37, 29)[case - 21]
            return int(network_fixture.connected(arch, scenario, *options) == 2)
    except ValueError:
        return 0
    return 1
