#!/usr/bin/env python3
"""Measure five cold starts of an existing, powered-off development disk."""
import argparse
import json
import re
import statistics
from boot import boot


def metrics(text, seconds):
    memory, disk = re.search(r"Memory (\d+) KiB \| Disk (\d+) KiB", text).groups()
    swap = re.search(r"SWAP_KIB (\d+)", text).group(1)
    counters = []
    for label in ["START", "END"]:
        match = re.search("CPU_" + label + r" ((?:\d+ ){7}\d+)", text)
        counters.append([int(value) for value in match.group(1).split()])
    delta = [b - a for a, b in zip(*counters)]
    busy = sum(delta) - delta[3] - delta[4]
    return {
        "ready_seconds": round(seconds, 2),
        "memory_KiB": int(memory),
        "disk_KiB": int(disk),
        "swap_KiB": int(swap),
        "busy_percent": round(busy * 100 / sum(delta), 2),
    }


def measure(arch, profile):
    samples = []
    for number in range(1, 6):
        path, seconds = boot(arch, "offline", 900, profile, number)
        sample = metrics(path.read_text(errors="replace"), seconds)
        print(sample, flush=True)
        samples.append(sample)
        result = {"architecture": arch, "profile": profile, "samples": samples}
        for name, fn in [("median", statistics.median), ("min", min), ("max", max)]:
            result[name] = {key: fn(row[key] for row in samples) for key in sample}
        (path.parent / "measurements.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("--profile", choices=["core", "desktop"], default="core")
    args = parser.parse_args()
    measure(args.arch, args.profile)
