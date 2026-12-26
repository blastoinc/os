#!/usr/bin/env python3
"""Rebuild the installed resource comparison from 40 measurements without console logs."""
import argparse
import csv
from itertools import product
from pathlib import Path
import re
import subprocess

from installed_metrics import OUTCOMES, summarize

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("core", "desktop")
ARCHES = ("amd64", "arm64")
SYSTEMS = {"blasto": "Blasto OS", "debian": "Debian 13"}
KEYS = ("ready_seconds", "memory_KiB", "disk_KiB", "swap_KiB", "busy_percent")
COLUMNS = ["profile", "architecture", "system", "boot", *KEYS]
RAM = 2560 * 1024


def read(lines):
    rows = csv.reader(lines, strict=True)
    if next(rows, None) != COLUMNS:
        raise ValueError("Expected the installed measurements CSV header")
    series = {key: {} for key in product(PROFILES, ARCHES, SYSTEMS)}
    for profile, arch, system, boot, seconds, memory, disk, swap, busy in rows:
        key = (profile, arch, system)
        if key not in series or boot not in ("1", "2", "3", "4", "5") or boot in series[key]:
            raise ValueError("Unknown guest or duplicate cold start")
        if not all(re.fullmatch(r"(?:0|[1-9][0-9]{0,7})", v) for v in (memory, disk, swap)):
            raise ValueError("Expected whole KiB")
        if not all(re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:[.][0-9]{1,2})?", v) for v in (seconds, busy)):
            raise ValueError("Expected a duration and a CPU percentage")
        ram_kib, disk_kib, swap_kib = int(memory), int(disk), int(swap)
        capacity = (4 if profile == "core" else 8) * 1024**2
        if (not 0 < ram_kib <= RAM or not 0 < disk_kib <= capacity or swap_kib > capacity
                or not float(seconds) or float(busy) > 100):
            raise ValueError("Reading outside this test configuration")
        series[key][boot] = dict(zip(KEYS, (float(seconds), ram_kib, disk_kib, swap_kib, float(busy))))
    return {key: summarize(list(samples.values())) for key, samples in series.items()}


def reading(doc, field):
    m, lo, hi = (doc[name][field] for name in ("median", "min", "max"))
    if field.endswith("_KiB"):
        if hi == 0:
            return "0"
        m, lo, hi = (v / 1024 for v in (m, lo, hi))
        return f"{m:,.1f} ({lo:,.1f}–{hi:,.1f})"
    return f"{m:,.2f} ({lo:,.2f}–{hi:,.2f})"


def comparison(series, run):
    values = ["| Profile and CPU | System | Ready (s) | RAM (MiB) | Disk (MiB) | Swap (MiB) | CPU (%) |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    differences = ["| Profile and CPU | Disk difference | RAM difference (MiB) | Blasto median RAM (KiB) | Blasto boots within both limits |",
                   "| --- | ---: | ---: | ---: | ---: |"]
    for profile, arch in product(PROFILES, ARCHES):
        label = f"{profile.title()} {arch}"
        for system, name in SYSTEMS.items():
            doc = series[profile, arch, system]
            values.append("| " + " | ".join([label, name] + [reading(doc, k) for k in KEYS]) + " |")
        blasto = series[profile, arch, "blasto"]
        other = series[profile, arch, "debian"]["median"]
        disk = 100 * (blasto["median"]["disk_KiB"] / other["disk_KiB"] - 1)
        ram = (blasto["median"]["memory_KiB"] - other["memory_KiB"]) / 1024
        fits = 0
        for sample in blasto["samples"]:
            available = RAM - sample["memory_KiB"]
            report = run("budget", profile, str(RAM), str(available), str(sample["disk_KiB"]))
            line, = [s for s in report.splitlines() if s.startswith("Current sample | ")]
            status = line.removeprefix("Current sample | ")
            if status not in OUTCOMES:
                raise ValueError("Missing budget decision")
            fits += status == "within target"
        exact = blasto["median"]["memory_KiB"]
        differences.append(f"| {label} | {disk:+.1f}% | {ram:+.1f} | {exact:,} | {fits} of 5 |")
    return "\n".join(differences + [""] + values)


def local_budget(tool, *args):
    return subprocess.check_output([ROOT / "out" / f"{tool}-amd64", *args], timeout=10, text=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8", newline="") as stream:
        print(comparison(read(stream), local_budget))
