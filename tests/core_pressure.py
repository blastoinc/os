"""Validate isolated Core memory trials. Never retain the transcript or the checkpoint name."""
import csv
from io import StringIO
import math
import re

MEMORY = 2560
FLOOR = 144
PAIRS = 5
POLICY = {"default": "always", "never": "never"}
KEY = rb"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}"
FIELDS = ("idle_kib", "busy_percent", "total_kib", "available_kib", "held_available_kib",
          "huge_kib", "allocation_ms", "gzip_ms", "package_ms", "final_available_kib",
          "some_start_us", "full_start_us", "some_us", "full_us")


def require(valid, problem):
    if not valid:
        raise ValueError(problem)


def plan(arch):
    require(arch in ("amd64", "arm64"), "Use a Core CPU")
    # Alternate within-pair order. Start the two CPUs at opposite settings.
    modes = ("default", "never") if arch == "amd64" else ("never", "default")
    return [(index, mode) for index in range(1, PAIRS + 1)
            for mode in (modes if index % 2 else modes[::-1])]


def stalls(some_start, full_start, some_end, full_end):
    """Preserve deltas from Linux's separately truncated microsecond counters."""
    points = some_start, full_start, some_end, full_end
    require(all(type(value) is int and 0 <= value <= 7200 * 1_000_000 for value in points),
            f"Invalid pressure readings in microseconds {points}")
    require(full_start <= some_start <= some_end and full_start <= full_end <= some_end,
            f"Invalid pressure totals in microseconds {points}")
    some, full = some_end - some_start, full_end - full_start
    # Linux 6.12 psi_show divides each accumulated nanosecond total by
    # NSEC_PER_USEC. Two subtractions can therefore differ by one tick.
    require(full <= some + 1, f"Inconsistent pressure changes in microseconds {points}")
    return some, full


def validate(row):
    require(row["mode"] in POLICY and POLICY[row["mode"]] == row["policy"], "Unexpected kernel policy")
    for field in FIELDS:
        value = row[field]
        if field == "busy_percent":
            require(type(value) in (int, float) and 0 <= value <= 100 and math.isfinite(value), "Bad CPU reading")
        else:
            require(type(value) is int and value >= 0, "Expected a nonnegative counter")
    require(type(row["miss"]) is bool, "Missing native Core budget result")
    total = row["total_kib"]
    available = row["available_kib"]
    require(2250 * 1024 < total <= MEMORY * 1024 and 1990 * 1024 <= available <= total, "Wrong guest capacity")
    require(0 < row["idle_kib"] < total, "Missing idle reading")
    require(FLOOR * 1024 <= row["held_available_kib"] <= available - 1500 * 1024, "Unexpected allocation")
    require(0 < row["final_available_kib"] <= total, "Unexpected final reading")
    require(row["huge_kib"] <= total and (row["mode"] == "default" or row["huge_kib"] == 0),
            "Unexpected huge pages")
    stalls(row["some_start_us"], row["full_start_us"],
           row["some_start_us"] + row["some_us"], row["full_start_us"] + row["full_us"])
    require(all(0 < row[k] <= 7200 * 1000 for k in ("allocation_ms", "gzip_ms", "package_ms")),
            "Unexpected duration")


def parse(mode, log, idle, original):
    """Read exactly one sequence and return the new checkpoint separately for the restore."""
    require(mode in POLICY and re.fullmatch(KEY, original), "Unknown policy or starting checkpoint")
    lines = [s.rstrip(b"\r") for s in log.split(b"\n") if s.startswith((b"CORE_", b"BLASTO_WORKLOAD_"))]
    patterns = (rb"CORE_POLICY (default|never) (always|never) (\d{1,7}) (\d{1,7})",
                rb"CORE_ALLOC (\d{1,7}) (\d{1,7}) (\d{1,7})",
                rb"CORE_ARCHIVE (\d{1,7})",
                rb"CORE_UPGRADE (\d{1,7}) (\d{1,7}) (\d{1,10}) (\d{1,10}) (\d{1,10}) (\d{1,10})",
                rb"CORE_CHECKPOINT (" + KEY + rb")",
                rb"BLASTO_WORKLOAD_DONE")
    require(len(lines) == len(patterns), "Incomplete or repeated workload")
    matches = [re.fullmatch(pattern, line) for pattern, line in zip(patterns, lines)]
    require(all(matches), "Malformed or out-of-order workload")
    policy, alloc, archive, upgrade, checkpoint, _ = matches
    require(policy[1].decode() == mode and checkpoint[1] != original, "Wrong mode or reused checkpoint")
    require(idle["swap_KiB"] == 0, "Unexpected swap use")
    high = ("memory above target", "memory and disk above target")
    require(idle["budget"] in (*high, "within target", "disk above target"), "Unknown native budget")
    starts = int(upgrade[3]), int(upgrade[4])
    some, full = stalls(*starts, int(upgrade[5]), int(upgrade[6]))
    record = dict(mode=mode, policy=policy[2].decode(), idle_kib=idle["memory_KiB"], miss=idle["budget"] in high,
                  busy_percent=idle["busy_percent"], total_kib=int(policy[3]), available_kib=int(policy[4]),
                  allocation_ms=int(alloc[1]), huge_kib=int(alloc[2]), held_available_kib=int(alloc[3]),
                  gzip_ms=int(archive[1]), package_ms=int(upgrade[1]), final_available_kib=int(upgrade[2]),
                  some_start_us=starts[0], full_start_us=starts[1], some_us=some, full_us=full)
    validate(record)
    return record, checkpoint[1]


def table(arch, digest, rows):
    require(re.fullmatch("[0-9a-f]{64}", digest), "Missing ISO digest")
    order = plan(arch)
    require(len(rows) == len(order), "All ten starts and restores are required")
    heading = ("order", "arch", "mode", "policy", "index", *FIELDS, "miss", "recovery", "iso")
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=heading, lineterminator="\n")
    writer.writeheader()
    for pos, ((index, mode), sample) in enumerate(zip(order, rows), 1):
        require(set(sample) == set(heading) - {"order"}, "Unexpected report fields")
        require(sample["arch"] == arch and sample["iso"] == digest, "Different machine or media")
        require(type(sample["index"]) is int and (sample["index"], sample["mode"]) == (index, mode),
                "Unexpected trial order")
        require(sample["recovery"] is True, "Missing recovery result")
        validate(sample)
        writer.writerow({**sample, "order": pos, "miss": str(sample["miss"]).lower(),
                         "recovery": "true"})
    return output.getvalue()
