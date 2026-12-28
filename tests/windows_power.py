"""Exercise only the generated offline two-partition Windows fixture."""
import hashlib
import re
import time

COPY = b"Copying Debian and the Blasto tools from the read-only image"
PHASES = ("occupied", "interrupt", "original", "retry", "original")


def digest(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected a temporary fixture disk")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_desktop(code, password, extras):
    if (not isinstance(code, str) or not re.fullmatch(r"(?:[0-9A-F]{4}-){3}[0-9A-F]{4}", code)
            or not password or extras):
        raise ValueError("Interrupt only the isolated Windows test with an owner and reservation code")


def written(execute):
    rows = execute({"execute": "query-blockstats"})
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Missing QEMU block counters")
    targets = [row.get("stats") for row in rows if row.get("device") == "target"]
    if len(targets) != 1 or not isinstance(targets[0], dict):
        raise ValueError("Expected one temporary target disk")
    count = targets[0].get("wr_bytes")
    failures = targets[0].get("failed_wr_operations")
    if type(count) is not int or count < 0 or type(failures) is not int or failures != 0:
        raise ValueError("Unexpected target write counters")
    return count


def cut(execute):
    """Observe at least another 4 MiB written after the installer reports the system copy."""
    first = written(execute)
    last = first
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        current = written(execute)
        if current < last:
            raise ValueError("Target write counter decreased")
        if current - first >= 4 * 1024**2:
            execute({"execute": "stop"})
            state = execute({"execute": "query-status"})
            if not isinstance(state, dict) or state.get("running") is not False or state.get("status") != "paused":
                raise RuntimeError("Guest did not pause at the interruption point")
            execute({"execute": "quit"})
            print("Observed at least 4 MiB of new virtual disk writes after the copy began", flush=True)
            return
        last = current
        time.sleep(0.2)
    raise RuntimeError("Missing disk activity during the system copy")


def written_ranges(rows):
    """Check the whole 256 GiB mapping, including holes and backing file extents."""
    if not isinstance(rows, list):
        raise ValueError("Invalid test disk map")
    offset = 0
    changes = []
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("present")) is not bool or
                any(type(row.get(key)) is not int for key in ("start", "length", "depth"))
                or row["depth"] < 0 or row["start"] != offset or row["length"] <= 0):
            raise ValueError("Invalid extent in test disk map")
        if row["depth"] == 0 and row["present"]:
            changes.append((offset, row["length"]))
        offset += row["length"]
    if offset != 256 * 1024**3:
        raise ValueError("Incomplete test disk map")
    return changes


def interrupted(data, profile):
    """Reject an early or late stop even if QEMU exited cleanly."""
    if profile not in ("core", "desktop") or data.count(COPY) != 1:
        return False
    if any(text in data for text in (b"Configuring local sign-in", b"Preparing the boot menu",
            b"Creating the first read-only checkpoint", b"Adding the UEFI choice", b"Read-only checkpoint ",
            b"BLASTO_GUI_CHECKPOINT", b"BLASTO_GUI_SHOW complete", b"BLASTO_TEST_FAILED")):
        return False
    if profile == "core":
        return b"BLASTO_GUI_" not in data
    screens = re.findall(rb"BLASTO_GUI_SHOW ([a-z]+)", data)
    return (screens == [b"review", b"products", b"login", b"confirm"]
            and b"BLASTO_GUI_PROGRESS " + COPY in data
            and data.index(b"BLASTO_GUI_SHOW confirm") < data.index(COPY))
