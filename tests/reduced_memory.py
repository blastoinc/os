"""Keep the two smaller installed boots separate from the normal budget series."""
import re

RAM_MIB = {"core": 512, "desktop": 1024}
BOOTS = 2


def memory(profile):
    if profile not in RAM_MIB:
        raise ValueError("Unknown workload profile")
    return RAM_MIB[profile]


def read(profile, index, serial):
    """Only accept complete, ordered observations from one offline workload."""
    limit = memory(profile)
    if index not in range(1, BOOTS + 1):
        raise ValueError("Unexpected workload number")
    lines = [line.rstrip("\r") for line in serial.split("\n") if line.startswith("LOW_")]
    expected = [
        f"LOW_BEGIN {profile} {index}",
        r"LOW_TOTAL ([1-9][0-9]{0,6})",
        "LOW_FILES_READY",
        f"LOW_TOUCH {limit * 256}",
        r"LOW_AVAILABLE ([1-9][0-9]{0,6})",
        "LOW_MEMORY_OK",
    ]
    if profile == "desktop":
        expected.append("LOW_BROWSER_OK")
    expected.extend(["LOW_KILLS 0", r"LOW_SWAP (0|[1-9][0-9]{0,7})", "LOW_WORK_OK"])
    numbers = []
    for pattern, line in zip(expected, lines, strict=True):
        match = re.fullmatch(pattern, line)
        if not match:
            raise ValueError("Incomplete or inconsistent workload observations")
        numbers.extend(int(n) for n in match.groups())
    total, available, swap = numbers
    # Linux does not count reserved pages in MemTotal. Refuse the normal 2.5 GiB VM.
    if not limit * 768 <= total <= limit * 1024 or available >= total:
        raise ValueError("Unexpected guest memory size")
    return {"boot": index, "profile": profile, "total_KiB": total,
            "touched_KiB": limit * 256, "available_KiB": available,
            "swap_after_KiB": swap, "oom_kills": 0}


def report(profile, samples):
    if len(samples) != BOOTS:
        raise ValueError("Both workload boots are required")
    for index, sample in enumerate(samples, 1):
        observed = sample.get("workload", {})
        if observed.get("boot") != index or observed.get("profile") != profile:
            raise ValueError("Missing or mismatched workload")
    return {"memory_MiB": memory(profile), "samples": samples}
