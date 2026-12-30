"""Exercise the optional Core page-size trial without changing host memory settings."""
import csv
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import core_pressure as pressure
from core_pressure_fixture import ISO, NEW, ORIGINAL, RUN, reading


def measurement(arch, run, mode, case=-1):
    reference = reading(arch, run, 4 if mode == "default" else 3)
    idle = dict(memory_KiB=reference["idle_kib"], busy_percent=reference["busy_percent"],
                swap_KiB=0, budget="memory above target" if reference["miss"] else "within target")
    count = {"default": "0 0 896", "mixed": "0 3584 0", "never": "0 0 0"}[mode]
    lines = [f"THP_START {mode} 6000", f"CORE_POLICY {mode} {pressure.POLICY[mode]} 2500000 2230000",
             "THP_DELTA " + count, f"CORE_ALLOC 501 {reference['huge_kib']} 410000",
             "CORE_ARCHIVE 230", "CORE_UPGRADE 1700 390000 0 0 9 3",
             "CORE_CHECKPOINT " + NEW.decode(), "BLASTO_WORKLOAD_DONE"]
    changes = {
        5: (2, "THP_DELTA 28672 0 0"), 7: (2, "THP_DELTA 0 0 0"),
        8: (2, "THP_DELTA 1 1 1"), 9: (2, "THP_DELTA 0 1 0"), 10: (2, "THP_DELTA 1 0 0"),
        11: (2, "THP_DELTA 0 0 1"), 12: (2, "THP_DELTA -1 3 0"),
        13: (2, "THP_DELTA 9223372036854775808 0 0"), 14: (2, "THP_DELTA 3 4"),
        15: (0, "THP_START never 6000"), 16: (0, "THP_START mixed 0"),
        17: (0, "THP_START mixed 2500000"), 18: (1, "CORE_POLICY mixed always 2500000 2230000"),
        19: (1, "CORE_POLICY default always 2500000 2230000"),
        24: (2, "THP_DELTA 16 3582 0"),
    }
    if case in changes:
        index, text = changes[case]
        lines[index] = text
    if case == 20:
        del lines[2]
    if case == 21:
        lines.insert(3, lines[2])
    if case == 22:
        lines[1], lines[2] = lines[2], lines[1]
    if case == 23:
        lines = [v for v in lines if not v.startswith("THP_")]
    record, key = pressure.parse(mode, ("\r\n".join(lines) + "\r\n").encode(), idle, ORIGINAL,
                                 pages=case not in (23, 25))
    assert key == NEW and record["mode"] == mode and record["miss"] == reference["miss"]
    assert record["min_free_kib"] == 6000
    assert [record[k] for k in pressure.PAGE_FIELDS[1:]] == [int(v) for v in lines[2].split()[1:]]
    return record


def menu(case):
    setting = "mixed" if case != 29 else "default"
    option = b"transparent_hugepage=never thp_anon=64K,512K:always"
    lines = iter((b"Blasto OS  |  Linux 6.", b"initrd /@root/boot/initrd.img-",
                  b"systemd.gpt_auto=0 " + option,
                  {27: b"login:", 28: b"error: unknown command"}.get(case, b"Command line: " + option)))

    class Console:
        stdin = BytesIO()
        deadline = 10000

        def wait(self, pattern):
            match = re.search(pattern, next(lines))
            assert match
            return match

    console = Console()
    with patch("time.sleep"):
        try:
            RUN["one_boot"](console, console, setting)
        except RuntimeError as error:
            assert "one-boot" in str(error)
            return 0
        except ValueError:
            assert not console.stdin.getvalue()
            raise
    assert console.deadline == 10000
    assert console.stdin.getvalue() == b"e\x0e\x0e\x05 " + option + b"\x18"
    return 4


def report(arch, run, case):
    rows = [dict(measurement(arch, run, mode), arch=arch, iso=ISO, index=index, recovery=True)
            for index, mode in pressure.plan(arch, pages=True)]
    if case == 31:
        rows.pop()
    if case == 32:
        rows.reverse()
    if case == 33:
        rows.append(rows[-1])
    if case == 34:
        del rows[1]["alloc_512k"]
    changes = {35: {"recovery": False}, 36: {"iso": "b" * 64}, 37: {"index": 2}, 38: {"arch": "bad"},
               39: {"checkpoint": NEW.decode()}, 40: {"min_free_kib": True}, 41: {"alloc_64k": 1.0},
               42: {"alloc_512k": -1}, 43: {"alloc_2048k": 1}, 44: {"mode": "never"}}
    rows[1].update(changes.get(case, {}))
    data = pressure.table(arch, ISO, rows, pages=case != 45)
    actual = list(csv.DictReader(data.splitlines()))
    assert len(actual) == 3 and NEW.decode() not in data and ORIGINAL.decode() not in data
    for pos, row in enumerate(actual, 1):
        assert row["order"] == str(pos) and row["recovery"] == "true" and row["arch"] == arch
        expected = rows[pos - 1]
        assert row["iso"] == ISO and row["mode"] == expected["mode"]
        assert all(int(row[k]) == expected[k] for k in pressure.PAGE_FIELDS)
    return 5


def switches(case):
    """Run just the read-only page checks using a private boot line and sysfs tree."""
    script = RUN["payload"](pages=True).decode()
    assert "\npage_trial=1\n" in script and b"\npage_trial=0\n" in RUN["payload"]()
    source = script.split("<<'CORE_PRESSURE'\n", 1)[1]
    body = source.split("home = Path(", 1)[0] + "args = [" + source.split("args = [", 1)[1].split('idle = fields(', 1)[0]
    mode = {46: "default", 47: "never", 52: "never", 55: "default"}.get(case, "mixed")
    options = {"default": "", "never": "transparent_hugepage=never",
               "mixed": "transparent_hugepage=never thp_anon=64K,512K:always"}
    line = options[mode]
    if case in (49, 52):
        line = options["never"] if case == 49 else options["mixed"]
    if case == 50:
        line += " thp_anon=64K,512K:always"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        args = root / "cmdline"
        args.write_text("root=LABEL=test " + line + "\n")
        (root / "min_free").write_text("6200\n")
        (root / "enabled").write_text("[always]" if mode == "default" or case == 51 else "[never]")
        for size in (64, 128, 512, 2048):
            if case == 53 and size == 512:
                continue
            path = root / f"hugepages-{size}kB"
            path.mkdir()
            value = "inherit" if mode != "mixed" and size == 2048 else "never"
            if mode == "mixed" and size in (64, 512):
                value = "always"
            if case == 54 and size == 128 or case == 55 and size == 64:
                value = "always"
            if case == 56 and size == 2048:
                value = "inherit"
            (path / "enabled").write_text("[" + value + "]")
        body = body.replace('"/proc/cmdline"', '"cmdline"').replace('"/sys/kernel/mm/transparent_hugepage"', '"."')
        body = body.replace('"/proc/sys/vm/min_free_kbytes"', '"min_free"')
        assert '"/sys/' not in body and '"/proc/cmdline"' not in body
        trial = subprocess.run([sys.executable, "-IS", "-c", body, mode, "qemu", "0" if case == 57 else "1"],
                               cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        if trial.returncode:
            assert trial.stderr.startswith("WORKLOAD_REFUSED "), trial.stderr[-240:]
            return 0
        assert trial.stdout == f"THP_START {mode} 6200\n"
        return 6


def exercise(arch, run, case):
    try:
        if case < 3:
            order = pressure.plan("unknown" if case == 2 else arch, pages="yes" if case == 1 else True)
            modes = ["default", "mixed", "never"]
            assert order == [(1, v) for v in (modes if arch == "amd64" else modes[::-1])]
            return 1
        if case < 26:
            mode = {3: "default", 6: "never", 9: "default", 10: "never", 11: "never", 25: "default"}.get(case, "mixed")
            return 3 if measurement(arch, run, mode, case)["miss"] else 2
        if case < 30:
            return menu(case)
        if case < 46:
            return report(arch, run, case)
        return switches(case)
    except ValueError:
        return 0
