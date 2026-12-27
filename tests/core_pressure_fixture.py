"""Run the Core workload parser with native budget reports and record the one-boot input."""
import base64
import csv
from io import BytesIO
from pathlib import Path
import re
import runpy
from unittest.mock import patch

import core_pressure as pressure
import installed_metrics

RUN = runpy.run_path(str(Path(__file__).with_name("measure-core-pressure.py")))
ORIGINAL = b"20261225T120100Z-abcdef012345"
NEW = b"20261225T120200Z-abcdef012346"
ISO = "a" * 64


def reading(arch, run, case, counters=None):
    mode = "never" if case in (3, 12, 13) else "default"
    setting = "never" if mode == "never" else "always"
    used = 262144 + int(case in (4, 6))
    disk = 3145728 + int(case in (5, 6))
    cpu = "x86_64" if arch == "amd64" else "aarch64"
    budget = run("budget", "core", "2500000", str(2500000 - used), str(disk))
    text = (f"Blasto OS | core | {cpu} | Linux 6.12\nCPU_START 1 1 1 30 5 0 0 0\n"
            f"CPU_END 5 1 2 42 8 0 0 0\nSWAP_KIB 0\n{budget}")
    idle = installed_metrics.read("core", arch, text, 10)
    if case == 7:
        idle["budget"] = "unknown"
    if case == 8:
        idle["swap_KiB"] = 1
    if case == 9:
        idle["busy_percent"] = float("nan")
    fields = [
        f"CORE_POLICY {mode} {setting} 2500000 2230000",
        f"CORE_ALLOC 501 {0 if mode == 'never' else 1835008} 410000",
        "CORE_ARCHIVE 230",
        "CORE_UPGRADE 1700 390000 0 0 9 3",
        "CORE_CHECKPOINT " + NEW.decode(),
        "BLASTO_WORKLOAD_DONE",
    ]
    changes = {
        10: (0, "CORE_POLICY never never 2500000 2230000"),
        11: (0, "CORE_POLICY default madvise 2500000 2230000"),
        12: (0, "CORE_POLICY never always 2500000 2230000"),
        13: (1, "CORE_ALLOC 501 2048 410000"),
        14: (0, "CORE_POLICY default always 2304000 2230000"),
        15: (0, "CORE_POLICY default always 2621441 2230000"),
        16: (0, "CORE_POLICY default always 2500000 2037759"),
        17: (0, "CORE_POLICY default always 2500000 2500001"),
        18: (1, "CORE_ALLOC 501 0 147455"),
        19: (1, "CORE_ALLOC 501 0 147456"),
        20: (1, "CORE_ALLOC 501 0 694001"),
        21: (1, "CORE_ALLOC 501 0 694000"),
        22: (1, "CORE_ALLOC 501 2500001 410000"),
        23: (1, "CORE_ALLOC 0 0 410000"),
        24: (2, "CORE_ARCHIVE 0"),
        25: (2, "CORE_ARCHIVE -1"),
        26: (3, "CORE_UPGRADE 0 390000 0 0 9 3"),
        27: (3, "CORE_UPGRADE 1700 0 0 0 9 3"),
        28: (3, "CORE_UPGRADE 1700 390000 0 0 9 10"),
        29: (3, "CORE_UPGRADE 1700 390000 0 0 0 0"),
        30: (4, "CORE_CHECKPOINT " + ORIGINAL.decode()),
        31: (4, "CORE_CHECKPOINT old"),
        32: (4, "CORE_CHECKPOINT " + NEW.decode() + " more"),
        33: (5, "BLASTO_WORKLOAD_FAILED"),
    }
    if counters is not None:
        fields[3] = "CORE_UPGRADE 1700 390000 " + " ".join(map(str, counters))
    if case in changes:
        pos, value = changes[case]
        fields[pos] = value
    if case == 34:
        fields.pop()
    if case == 35:
        fields.append(fields[-1])
    if case == 36:
        fields.insert(1, fields[0])
    if case == 37:
        fields[1], fields[2] = fields[2], fields[1]
    if case == 38:
        fields.insert(1, "CORE_EXTRA 13")
    if case == 39:
        fields.insert(2, "unrelated boot text")
    data = ("\r\n".join(fields) + "\r\n").encode()
    record, key = pressure.parse(mode, data, idle, ORIGINAL)
    assert key == NEW and record["idle_kib"] == used and record["mode"] == mode
    return record


def counters(arch, run, case):
    values = [
        (0, 0, 0, 0), (120, 38, 168, 40), (20, 20, 26, 26),
        (1, 0, 1, 1), (100, 82, 103, 86), (2, 3, 5, 4), (3, 2, 5, 6),
        (5, 1, 4, 1), (9, 3, 10, 2), (20, 1, 28, 11), (0, -1, 0, 0),
        (0, 0, 7200000000, 7200000000), (0, 0, 7200000001, 1),
        (0, 0, 2), (0, 0, 2, 1, 3),
    ]
    points = values[case] if case < len(values) else values[1]
    try:
        reading_row = reading(arch, run, 2, points)
        rows = [dict(reading_row, arch=arch, mode=mode, policy=pressure.POLICY[mode],
                     index=index, recovery=True, iso=ISO, huge_kib=0)
                for index, mode in pressure.plan(arch)]
        if case == 15:
            del rows[2]["some_start_us"]
        if case == 16:
            rows[3]["full_start_us"] = True
        if case == 17:
            rows[4]["full_us"] = rows[4]["some_us"] + 2
        if case == 18:
            rows[5]["some_start_us"] = 7200000000
        if case == 19:
            rows[6].update(full_start_us=120, full_us=49)
        data = pressure.table(arch, ISO, rows)
    except ValueError:
        return 0
    start, full, end, last = points
    results = list(csv.DictReader(data.splitlines()))
    assert len(results) == len(rows) == 10
    for row in results:
        observed = tuple(int(row[k]) for k in ("some_start_us", "full_start_us", "some_us", "full_us"))
        assert observed == (start, full, end - start, last - full)
    return 2 if observed[3] > observed[2] else 1


def report(arch, run, case):
    samples = {"default": reading(arch, run, 4), "never": reading(arch, run, 3)}
    rows = [dict(samples[mode], arch=arch, index=index, recovery=True, iso=ISO)
            for index, mode in pressure.plan(arch)]
    if case == 41:
        rows.pop()
    if case == 42:
        rows.append(rows[0])
    if case == 43:
        rows[0], rows[1] = rows[1], rows[0]
    if case == 44:
        rows[2] = rows[0]
    replacements = {
        45: {"arch": "arm64" if arch == "amd64" else "amd64"}, 46: {"iso": "b" * 64},
        47: {"recovery": False}, 48: {"recovery": 1}, 49: {"extra": "private"},
        50: {"index": 0}, 51: {"busy_percent": 101}, 52: {"allocation_ms": True},
        53: {"full_us": -1}, 54: {"idle_kib": 0}, 55: {"final_available_kib": 2500001},
        56: {"package_ms": 7200001}, 57: {"miss": "no"},
    }
    rows[-1].update(replacements.get(case, {}))
    if case == 58:
        del rows[-1]["policy"]
    data = pressure.table(arch, "wrong" if case == 59 else ISO, rows)
    parsed = list(csv.DictReader(data.splitlines()))
    assert NEW.decode() not in data and len(parsed) == 10
    for i, ((index, mode), item) in enumerate(zip(pressure.plan(arch), parsed), 1):
        assert item["order"] == str(i) and item["index"] == str(index) and item["mode"] == mode
        assert item["miss"] == ("true" if mode == "default" else "false")
        assert item["recovery"] == "true" and item["iso"] == ISO
    return 4


def menu(case):
    class Console:
        stdin = BytesIO()
        deadline = 10000

        def wait(self, pattern):
            match = re.search(pattern, next(lines))
            assert match
            return match

    lines = iter((b"Linux version " if case == 61 else b"Blasto OS  |  Linux 6.",
                  b"initrd /@root/boot/initrd.img-", b"systemd.gpt_auto=0 transparent_hugepage=never",
                  b"login:" if case == 62 else b"Command line: transparent_hugepage=never"))
    console = Console()
    with patch("time.sleep"):
        try:
            RUN["one_boot"](console, console)
        except RuntimeError:
            if case == 61:
                assert not console.stdin.getvalue()
            return 0
    assert console.deadline == 10000
    assert console.stdin.getvalue() == b"e\x0e\x0e\x05 transparent_hugepage=never\x18"
    return 5


def exercise(arch, run, case):
    try:
        if case < 2:
            order = pressure.plan("unknown" if case == 1 else arch)
            first, second = ("default", "never") if arch == "amd64" else ("never", "default")
            assert [s for _, s in order] == [first, second, second, first] * 2 + [first, second]
            assert [v for v, _ in order] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
            return 1
        if case < 40:
            return 3 if reading(arch, run, case)["miss"] else 2
        if case < 60:
            return report(arch, run, case)
        if case == 60:
            packed = RUN["payload"]()
            assert b"INSERT_UPDATE_HERE" not in packed
            assert base64.b64encode(Path(__file__).with_name("installed-update").read_bytes()) in packed
            return 1
        return menu(case)
    except ValueError:
        return 0
