#!/usr/bin/env python3
"""Summarize five offline starts on one observed Linux guest or machine."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess

import installed_metrics

HOSTS = ("parallels", "vmware", "microsoft", "qemu", "kvm", "none")
U64_MAX = 2**64 - 1


def capture(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Choose a local sample file")
    with path.open("rb") as stream:
        data = stream.read(4097)
    if len(data) > 4096:
        raise ValueError("Supply just the sample output")
    return data.decode("ascii").replace("\r\n", "\n")


def series(arch, profile, system, host, starts, run):
    """Use the same guest parser and native budget check as the QEMU comparison."""
    if host not in HOSTS or system not in ("blasto", "debian") or len(starts) != 5:
        raise ValueError("Choose one host and system with five cold starts")
    samples = []
    headers = set()
    readings = set()
    for number, (time, report) in enumerate(starts, 1):
        if (not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", time) or not math.isfinite(float(time))
                or float(time) <= 0):
            raise ValueError("Give positive seconds with up to two decimal places")
        lines = report.removesuffix("\n").split("\n")
        if (any(c != "\n" and not 32 <= ord(c) <= 126 for c in report) or
                len(lines) != (9 if system == "blasto" else 8)):
            raise ValueError("Expected one complete observation per input")
        tag = re.fullmatch(rf"BLASTO_SAMPLE_HOST {host} {number} ([1-9][0-9]{{0,19}})", lines[0])
        if not tag or lines[1] != "BLASTO_SAMPLE_READY" or lines[-1] != "BLASTO_SAMPLE_DONE":
            raise ValueError("Check the host, the boot order and the completion markers")
        total = int(tag[1])
        body = "\n".join(lines[2:-1])
        if body in readings or not (lines[2].startswith("CPU_START ") and lines[3].startswith("CPU_END ")
                                    and lines[4].startswith("SWAP_KIB ") and lines[6].startswith("Memory ")):
            raise ValueError("Repeated or out-of-order records")
        readings.add(body)
        headers.add(lines[5])
        row = installed_metrics.read(profile, arch, body, float(time), source=system)
        if not (0 < row["memory_KiB"] <= total <= U64_MAX and
                0 < row["disk_KiB"] <= U64_MAX and row["swap_KiB"] <= U64_MAX):
            raise ValueError("Resource count outside the measured range")
        if system == "blasto":
            actual = run("budget", profile, str(total), str(total - row["memory_KiB"]), str(row["disk_KiB"]))
            if actual.splitlines() != lines[6:8]:
                raise ValueError("Recorded memory, disk and budget results disagree")
        samples.append({"total_KiB": total, **row})
    if len(headers) != 1:
        raise ValueError("Use the same system and kernel for all five observations")
    result = installed_metrics.summarize(samples)
    if system == "blasto":
        result["within_target"] = sum(r["budget"] == "within target" for r in samples)
    return dict(profile=profile, architecture=arch, system=system, detected_vm=host, **result)


def budget(tool, *values):
    cpu = {"aarch64": "arm64", "x86_64": "amd64"}.get(os.uname().machine)
    if not cpu or tool != "budget":
        raise ValueError("Use a supported Linux measurement host")
    program = Path(__file__).resolve().parents[1] / "out" / f"budget-{cpu}"
    return subprocess.check_output([program, *values], text=True, timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("profile", choices=("core", "desktop"))
    parser.add_argument("system", choices=("blasto", "debian"))
    parser.add_argument("--host", choices=HOSTS, required=True)
    parser.add_argument("--start", nargs=2, action="append", metavar=("SECONDS", "REPORT"), required=True)
    args = parser.parse_args()
    if len(args.start) != 5:
        parser.error("Supply exactly five --start pairs in order")
    try:
        starts = [(time, capture(Path(path))) for time, path in args.start]
        report = series(args.arch, args.profile, args.system, args.host, starts, budget)
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        parser.error("Check the five sample files, elapsed times, host label and local budget tool")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
