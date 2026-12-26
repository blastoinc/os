"""Exercise both read-only commands with fixed inputs and check their output shape."""
import re


def preview(text):
    lines = text.splitlines()
    if len(lines) != 2 or lines[0] != "Blasto OS | Installation preview | Read only":
        return 0
    return {
        "Cancelled. No changes made.": 1,
        "Choose core, desktop or cancel.": 2,
        "Stop. Cannot verify this disk. Supply a whole disk name such as vda.": 3,
    }.get(lines[1], 0)


def recovery(text):
    lines = text.splitlines()
    if not lines or lines[0] != "Blasto OS | Recovery check":
        return 0
    if len(lines) == 4:
        if not re.fullmatch(r"Available \| / [0-9]+ KiB \| /boot [0-9]+ KiB", lines[1]):
            return 0
        if not lines[2].startswith(("Low space on both paths.", "Less than 512 MiB free on /.",
                                    "Less than 128 MiB free on /boot.", "Space at or above warning thresholds.")):
            return 0
    elif len(lines) != 3 or lines[1] != "Free space unknown. Check mounted filesystems.":
        return 0
    if not any(term in lines[-1] for term in ("unverified", "recovery media", "boot layout", "unavailable")):
        return 0
    return 4


def exercise(run, case):
    # A cancelled or unknown profile returns before looking up a disk. All
    # other requests use an absent name or a name that cannot be a disk.
    if case < 8:
        args = [
            ("cancel", "vda"), ("unknown", "vda"), ("core", "missing-blasto-disk"),
            ("desktop", "../etc"), ("core", ""), ("desktop", "/dev/vda"),
            ("desktop", "x" * 65), ("core", "bad name"),
        ][case]
        return preview(run("install", *args))
    if case == 8:
        return recovery(run("recovery"))
    if case == 9:
        return preview(run("install", "cancel", "vda") + "\nDisk /dev/vda | 4096 MiB")
    if case == 10:
        return recovery(run("recovery").splitlines()[0])
    if case == 11:
        return recovery(run("recovery").rsplit("\n", 1)[0])
    raise ValueError("Unknown report scenario")
