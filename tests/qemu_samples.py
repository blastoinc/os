"""Extract only the nine fields produced by an offline, numbered Blasto sample."""
import host_samples

HOST = b"BLASTO_SAMPLE_HOST "
READY = b"BLASTO_SAMPLE_READY"
DONE = b"BLASTO_SAMPLE_DONE"
FIELDS = (HOST, READY, b"CPU_START ", b"CPU_END ", b"SWAP_KIB ",
          b"Blasto OS | ", b"Memory ", b"Current sample | ", DONE)


def capture(log):
    """Keep unrelated console messages out of the record. Validate values in series()."""
    if any(log.count(marker) != 1 for marker in (HOST, READY, DONE)):
        raise ValueError("Expected a single numbered sample")
    start = log.index(HOST)
    end = log.index(DONE) + len(DONE)
    if ((start and log[start - 1:start] != b"\n") or end < start
            or not log.startswith((b"\n", b"\r\n"), end)):
        raise ValueError("Incomplete sample boundary")
    rows = [row.removesuffix(b"\r") for row in log[start:end].split(b"\n")
            if row.startswith(FIELDS)]
    if len(rows) != len(FIELDS) or any(not row.startswith(key) for key, row in zip(FIELDS, rows)):
        raise ValueError("Missing, repeated or unordered sample fields")
    data = b"\n".join(rows) + b"\n"
    if len(data) > 4096 or not data.isascii():
        raise ValueError("Invalid sample text")
    return data.decode("ascii")


def report(arch, profile, starts, run=host_samples.budget):
    # Publish records only after all five boots agree with the native budget check.
    result = host_samples.series(arch, profile, "blasto", "qemu", starts, run)
    return {**result, "records": [record for _, record in starts]}
