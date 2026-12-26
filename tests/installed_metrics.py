"""Read one bounded sample and summarize only complete sets of five starts."""
import math
import re
import statistics

from measure import metrics

OUTCOMES = ("within target", "memory above target", "disk above target", "memory and disk above target")


def read(profile, arch, serial, elapsed, *, source="blasto"):
    titles = {"blasto": "Blasto OS", "debian": "Debian 13"}
    if source not in titles:
        raise ValueError("Unknown measurement source")
    if profile not in ("core", "desktop") or arch not in ("amd64", "arm64"):
        raise ValueError("Unknown benchmark target")
    if not math.isfinite(elapsed) or elapsed <= 0:
        raise ValueError("Missing guest startup time")
    machine = {"amd64": "x86_64", "arm64": "aarch64"}[arch]
    lines = serial.replace("\r", "").splitlines()

    def field(pattern):
        value, = [m for line in lines if (m := re.fullmatch(pattern, line))]
        return value

    field(r"(?:Blasto OS|Debian [0-9]+) \| .+")
    field(rf"{titles[source]} \| {profile} \| {machine} \| Linux [a-zA-Z0-9.+_-]+")
    memory = field(r"Memory [0-9]+ KiB \| Disk [1-9][0-9]* KiB")
    swap = field(r"SWAP_KIB [0-9]+")
    if source == "blasto":
        status = field(r"Current sample \| (.*)")[1]
        if status not in OUTCOMES:
            raise ValueError("Missing budget decision")
    elif any(line.startswith("Current sample |") for line in lines):
        raise ValueError("A Debian reference cannot carry a Blasto budget decision")
    counters = []
    report = [memory[0], swap[0]]
    for key in ("START", "END"):
        values = field(rf"CPU_{key} ((?:[0-9]+ ){{7}}[0-9]+)")[1]
        report.append(f"CPU_{key} {values}")
        counters.append([int(v) for v in values.split()])
    start, end = counters
    if any(last < first for first, last in zip(start, end)) or start == end:
        raise ValueError("Unusable CPU counters")
    # Only these marker lines may contribute. Ignore unrelated console text.
    sample = metrics("\n".join(report), elapsed)
    return sample | {"budget": status} if source == "blasto" else sample


def summarize(samples):
    if len(samples) != 5:
        raise ValueError("Five complete starts are required")
    if len({"budget" in row for row in samples}) != 1:
        raise ValueError("Measurements from different systems")
    keys = ("ready_seconds", "memory_KiB", "disk_KiB", "swap_KiB", "busy_percent")
    results = {"samples": samples}
    for label, fn in (("median", statistics.median), ("min", min), ("max", max)):
        results[label] = {key: fn(row[key] for row in samples) for key in keys}
    return results
