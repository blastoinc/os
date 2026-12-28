"""Exercise power-off detection and the actual final wait without a guest disk."""
from io import BytesIO
import os
from pathlib import Path
import runpy
from types import SimpleNamespace

from desktop_poweroff import Poweroff

SERIAL = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))["Serial"]
STOP = b"[  150.850382] systemd-shutdown[1]: Powering off.\r\n"
DOWN = b"[  150.882011] reboot: Power down\r\n"
HEADER = b"WARNING: CPU:"
MODULE = b"[virtio_gpu]"
DRIVER = b"drivers/gpu/drm/virtio/"
WARNING = b"[  150.883906] " + HEADER + b" 0 PID: 1 at " + DRIVER + b"example.c:12 " + MODULE + b"\r\n"
REASON = "VirtIO GPU warning during guest shutdown"


def streamed(*parts):
    guard = Poweroff()
    try:
        for part in parts:
            guard.observe(part)
            assert len(guard.tail) <= 640
    except RuntimeError as error:
        assert str(error) == REASON
        return 0
    return 1


def drain(case):
    message = STOP + WARNING
    buffered, pending = b"", message
    reason = REASON
    if case == 19:
        pending = STOP + DOWN
    elif case == 21:
        buffered, pending = message, b""
    elif case == 22:
        buffered, pending = message[:25], message[25:]
    elif case == 24:
        pending += b"READY"
    elif case == 25:
        split = message.index(DRIVER) + 7
        buffered, pending = message[:split], message[split:]
    elif case in (26, 27):
        reason = "Kernel panic - not syncing" if case == 26 else "BLASTO_TEST_FAILED"
        pending = STOP + reason.encode()
    elif case not in (20, 23):
        raise AssertionError("Unknown serial fixture")

    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as stream:
        log = BytesIO()
        console = SERIAL(SimpleNamespace(stdout=stream), log, 3, desktop=case != 23)
        with os.fdopen(writer, "wb", buffering=0) as output:
            if buffered:
                output.write(b"READY" + buffered)
                console.wait(b"READY")
            output.write(pending)
        try:
            if case == 24:
                console.wait(b"READY")
            console.wait()
        except RuntimeError as error:
            assert str(error) == reason
            return 0
        assert log.getvalue() == (b"READY" + buffered if buffered else b"") + pending
        return 1


def measure(case):
    if case >= 19:
        return drain(case)
    if case == 11:
        data = STOP + WARNING
        results = {streamed(data[:i], data[i:]) for i in range(len(data) + 1)}
        assert len(results) == 1
        return results.pop()
    if case == 12:
        return streamed(*(bytes([c]) for c in DOWN + WARNING))
    if case == 13:
        return streamed(STOP, *([b"x" * 65536] * 3), b"\n", WARNING)
    if case == 18:
        assert streamed(STOP) == 1
        return streamed(WARNING)
    parts = {
        0: (b"",),
        1: (STOP, b"Syncing filesystems.\n"),
        2: (DOWN,),
        3: (STOP, WARNING),
        4: (WARNING + STOP, DOWN),
        5: (STOP, HEADER + b" 1 [unrelated]\n"),
        6: (STOP, HEADER + b" 0\n", MODULE),
        7: (STOP, HEADER + b" 0\r", DRIVER),
        8: (STOP, HEADER + b" 1 at " + DRIVER + b"example.c"),
        9: (DOWN, HEADER + b" 0 " + MODULE),
        10: (STOP, b"Completed shutdown " + MODULE),
        14: (STOP, HEADER, b"x" * 512, MODULE),
        15: (STOP, HEADER, b"x" * 513, MODULE),
        16: (DOWN, HEADER + b" 1 [virtio_gpu_extra]"),
        17: (STOP + DOWN + WARNING,),
    }
    return streamed(*parts[case])
