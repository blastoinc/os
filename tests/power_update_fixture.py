"""Measure the disposable power test without invoking an emulator or package manager."""
import re
import signal

import power_update


def exercise(case):
    if 13 <= case <= 18:
        displaced = b"BLASTO_DISPLACED_OK\r\n"
        restored = b"BLASTO_APT_RESTORED\r\n"
        sample = (displaced + restored, b"", restored, displaced,
                  restored + displaced, displaced + displaced + restored)[case - 13]
        try:
            power_update.confirm(sample)
        except ValueError:
            return 0
        return 2

    initial = b"20261225T000000Z-000000000000"
    key = b"20261225T000001Z-111111111111"
    start = b"BLASTO_UPDATE_START\r\n"
    verified = b"Blasto checkpoint " + key + b" verified (estimate 8 MiB)\r\n"
    written = b"BLASTO_UPDATE_WRITTEN\r\n"
    data = {2: verified + written, 7: start + verified,
            8: start + written + verified, 9: verified + start + written}.get(case, start + verified + written)
    remaining = {19: b"0", 20: b"512", 21: b"511", 22: b"1000", 23: b"1"}.get(case, b"447")
    low = b"BLASTO_LOW_DATA_OK " + remaining + b"\r\n"
    if case == 25:
        data += low
    elif case != 24:
        data = low + data
    if case == 3:
        data = data.replace(key, initial)
    if case == 4:
        data = data.replace(key, b"wrong")
    if case == 5:
        data = data.replace(b"verified", b"failed")
    if case == 6:
        data = data.replace(b"8 MiB", b"0 MiB")
    if case == 26:
        data = data.replace(written, b"\r\n" + written)
    elif case == 27:
        data = data.replace(written, b"prefix" + written)
    elif case == 28:
        data = data.replace(written, b"BLASTO_UPDATE_WRITTEN is pending\r\n")
    elif case == 29:
        data = data.replace(low, b"skipped " + low)
    elif case == 30:
        data = data.replace(start, b"missing " + start)
    events = []

    class Console:
        def wait(self, pattern):
            nonlocal data
            match = re.search(pattern, data)
            if not match:
                raise TimeoutError
            data = data[match.end():]
            return match

    def execute(command):
        assert command == {"execute": "stop"}
        if case == 10:
            raise RuntimeError("No QMP reply")
        events.append("stopped")

    class Guest:
        def poll(self):
            return 0 if case == 11 else None

        def kill(self):
            assert events == ["stopped"]
            events.append("killed")

        def wait(self, timeout):
            assert timeout > 0 and events == ["stopped", "killed"]
            return 0 if case == 12 else -signal.SIGKILL

    try:
        result = power_update.interrupt(Console(), b"" if case == 1 else initial, execute, Guest())
    except (TimeoutError, RuntimeError, ValueError):
        if case < 12:
            assert "killed" not in events
        return 0
    assert events == ["stopped", "killed"] and result == (key, int(remaining))
    return 1
