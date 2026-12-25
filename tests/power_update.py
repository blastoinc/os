"""Verify the update reached configuration before cutting power in the test VM."""
import re
import signal

KEY = rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"


def interrupt(console, initial, execute, proc):
    if not re.fullmatch(KEY, initial):
        raise ValueError("Missing initial checkpoint")
    low = console.wait(rb"(?:^|[\r\n])BLASTO_LOW_DATA_OK ([1-9][0-9]{0,2})\r?\n")
    remaining = int(low.group(1))
    if remaining >= 512:
        raise ValueError("Expected less than the minimum data reserve")
    console.wait(rb"(?:^|[\r\n])BLASTO_UPDATE_START\r?\n")
    verified = console.wait(rb"Blasto checkpoint (" + KEY + rb") verified \(estimate [1-9][0-9]* MiB\)")
    key = verified.group(1)
    if key == initial:
        raise ValueError("The package update needs its own checkpoint")
    console.wait(rb"(?:^|[\r\n])BLASTO_UPDATE_WRITTEN\r?\n")
    cut_power(execute, proc)
    return key, remaining


def cut_power(execute, proc):
    execute({"execute": "stop"})
    if proc.poll() is not None:
        raise RuntimeError("The guest shut down before the simulated interruption")
    proc.kill()
    if proc.wait(timeout=30) != -signal.SIGKILL:
        raise RuntimeError("Expected an abrupt VM stop")


def confirm(log):
    # Both markers must be printed by the guest in this order. No marker
    # from an earlier boot can stand in for the restored disk check.
    markers = re.findall(rb"^(BLASTO_(?:DISPLACED_OK|APT_RESTORED))\r?$", log, re.M)
    if markers != [b"BLASTO_DISPLACED_OK", b"BLASTO_APT_RESTORED"]:
        raise ValueError("Missing evidence of either the displaced or restored package state")
