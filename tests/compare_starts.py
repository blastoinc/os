#!/usr/bin/env python3
"""Compare five offline Blasto starts with five Debian 13 starts on one test setup."""
import argparse
from pathlib import Path
import subprocess

import host_samples

FIELDS = (
    ("ready_seconds", "Ready (s)", "seconds"),
    ("memory_KiB", "Memory (KiB)", "KiB"),
    ("disk_KiB", "Disk (KiB)", "KiB"),
    ("swap_KiB", "Swap (KiB)", "KiB"),
    ("busy_percent", "CPU busy (%)", "percentage points"),
)


def compare(folder, arch, profile, host, blasto, debian, run=host_samples.budget):
    """Read original numbered records. Only the Blasto side has budget decisions."""
    result = {}
    for system, times in (("blasto", blasto), ("debian", debian)):
        if len(times) != 5:
            raise ValueError("Provide five elapsed times per system")
        starts = [(elapsed, host_samples.capture(folder / f"{system}-{number}.txt"))
                  for number, elapsed in enumerate(times, 1)]
        result[system] = host_samples.series(arch, profile, system, host, starts, run)
    return result


def table(rows):
    """Use KiB as collected and subtract the two medians, including every miss."""
    a, b = rows["blasto"], rows["debian"]
    yield f'## {a["profile"].capitalize()} on {a["architecture"]}'
    yield ""
    yield f'Systemd VM label `{a["detected_vm"]}`. Verify the machine and settings separately.'
    yield f'Blasto OS met both targets on {a["within_target"]} of 5 starts.'
    yield ""
    yield "### Medians of five starts"
    yield ""
    yield "| Measurement | Blasto OS | Debian 13 | Blasto minus Debian | Difference unit |"
    yield "| --- | ---: | ---: | ---: | --- |"
    for key, name, unit in FIELDS:
        value, reference = a["median"][key], b["median"][key]
        delta = round(value - reference, 2)
        yield f"| {name} | {value} | {reference} | {delta} | {unit} |"
    yield ""
    yield "### All starts"
    yield ""
    yield "| System | Boot | RAM reported (KiB) | " + " | ".join(name for _, name, _ in FIELDS) + " | Targets |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"
    for title, report in (("Blasto OS", a), ("Debian 13", b)):
        for i, row in enumerate(report["samples"], 1):
            cells = " | ".join(str(row[key]) for key, _, _ in FIELDS)
            yield f'| {title} | {i} | {row["total_KiB"]} | {cells} | {row.get("budget", "—")} |'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("profile", choices=("core", "desktop"))
    parser.add_argument("folder", type=Path, help="Folder with blasto-1.txt to blasto-5.txt and debian-1.txt to debian-5.txt")
    parser.add_argument("--host", choices=host_samples.HOSTS, required=True)
    for system in ("blasto", "debian"):
        parser.add_argument("--" + system, nargs=5, required=True, metavar="SECONDS",
                            help="Five durations in boot order, with at most two decimal places")
    args = parser.parse_args()
    try:
        results = compare(args.folder, args.arch, args.profile, args.host, args.blasto, args.debian)
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        parser.error("Check both sets of five files, the times, host label and local budget tool")
    print("\n".join(table(results)))


if __name__ == "__main__":
    main()
