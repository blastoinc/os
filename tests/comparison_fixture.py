"""Exercise the comparison using only synthetic readings and the native budget tool."""
from itertools import product
import compare_installed as report


def exercise(run, case):
    rows = [report.COLUMNS.copy()]
    for profile, arch, source, boot in product(report.PROFILES, report.ARCHES, report.SYSTEMS, range(1, 6)):
        ram = 160 if profile == "core" else 400
        disk = 512 if profile == "core" else 1024
        if source == "debian":
            ram -= 10
            disk *= 2
        rows.append([profile, arch, source, str(boot), "65.25", str((ram + boot) * 1024),
                     str(disk * 1024), "0", "0.75"])
    if case == 1:
        rows = rows[:1] + rows[:0:-1]
    elif case == 2:
        rows[5][5] = "262145"
    elif case == 3:
        rows[21][6] = "6291457"
    elif case == 4:
        rows[-1][-1] = "100.00"
    elif case == 5:
        rows.pop()
    elif case == 6:
        rows.append(rows[-1])
    elif case == 7:
        rows[2][3] = "1"
    elif case == 8:
        rows[0][4], rows[0][5] = rows[0][5], rows[0][4]
    elif case == 9:
        rows[1].append("unexpected")
    elif case == 10:
        del rows[-5:]
    elif case in (11, 12):
        return invalid_decision(rows, case)
    elif 32 <= case <= 35:
        # All four medians display as 256.0 MiB. Count the actual
        # unrounded decisions, including the 8 KiB miss we saw in a VM.
        center = (262143, 262144, 262145, 262152)[case - 32]
        for offset in range(-2, 3):
            rows[3 + offset][5] = str(center + offset)
    elif case >= 13:
        column, value = (
            (0, "live"), (1, "i386"), (2, "other"), (3, "0"), (3, "6"), (4, "0"), (4, "NaN"),
            (4, "3.141"), (5, "-1"), (5, "0"), (5, "2621441"), (6, "0"), (6, "4194305"),
            (6, "1.5"), (7, "4194305"), (8, "-1"), (8, "100.01"), (8, "inf"), (8, "=1+1"),
        )[case - 13]
        rows[1][column] = value
    try:
        data = report.read(",".join(r) for r in rows)
    except ValueError:
        return 0
    table = report.comparison(data, run)
    for profile, arch in product(report.PROFILES, report.ARCHES):
        label = f"{profile.title()} {arch}"
        fits = 4 if (case, label) in ((2, "Core amd64"), (3, "Desktop amd64")) else 5
        if case >= 32 and label == "Core amd64":
            matches = (4, 3, 2, 0)[case - 32]
            assert f"| {label} | -50.0% | +103.0 | {center:,} | {matches} of 5 |" in table
            assert "| Core amd64 | Blasto OS | 65.25 (65.25–65.25) | 256.0 (256.0–256.0)" in table
            continue
        median = "166,912" if profile == "core" else "412,672"
        assert f"| {label} | -50.0% | +10.0 | {median} | {fits} of 5 |" in table
    assert "163.0 (161.0–" in table
    if case == 4:
        assert "0.75 (0.75–100.00)" in table
    return 2 if case in (2, 3) or case >= 32 else 1


def invalid_decision(rows, case):
    data = report.read(",".join(r) for r in rows)
    try:
        report.comparison(data, lambda *args: "" if case == 11 else "Current sample | unknown")
    except ValueError:
        return 0
    return 1
