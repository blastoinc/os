"""Replay private reservation checks on a simulated serial port. No VM or disk access."""
import io
from unittest.mock import patch

import hyperv_reservation as reader
from hyperv_setup_fixture import PASS, PROMPT, TOKEN, checked
from hyperv_setup_restore_fixture import RestoreWire


def private_rows(case):
    owner, admin, state = map(checked, (b"OWNER", b"ADMIN", b"STATE"))
    auth = b"HV_AUTH "
    prompt = b"\x1b[?2004h" + PROMPT if case == 2 else PROMPT
    rows = [owner, prompt, auth, admin, prompt, state, prompt]
    stale = lambda row: row.replace(TOKEN, b"f" * len(TOKEN))
    # An out-of-order line is followed by a valid one wherever possible.
    if case in (36, 37):
        return ([owner[:-1]] if case == 36 else []), []
    if case == 41:
        rows[0] += b"\r"
    if case == 47:
        rows[:0] = [b"unexpected " + PASS, b"HV_FAILURE"]
    before = {
        48: (0, b"blasto_recheck"),
        49: (0, b"-bash: blast_recheck: command not found"),
        50: (0, b"bash: " + PASS),
        51: (0, b"dpkg: warning: " + TOKEN),
        52: (0, b" \t "),
        53: (0, b"\x1b[?2004l"),
        54: (0, b"[1234567890.000001] driver: message"),
        55: (0, b"x" + owner),
        56: (0, b"blasto_recheck extra"),
        57: (0, b"-bash: unknown: command not found"),
        32: (0, b"unexpected " + PASS), 33: (0, b"> "), 34: (0, auth), 35: (0, state),
        39: (0, b"Kernel panic"), 40: (0, b"UEFI Interactive Shell"), 42: (0, b"HV_OWNER_broken"),
        43: (0, b"[  125.123456] clocksource: wd-tsc-wd read-back delay of 90ns, clock-skew test skipped!"),
        44: (0, b"[  125.123456] clocksource: unstable"), 45: (0, b"HV_FAILURE"),
        46: (0, b"\x1b[?2004h" + PROMPT),
        3: (0, stale(owner)), 4: (0, PROMPT), 5: (1, owner), 8: (0, b"HV_FAILURE"),
        9: (2, admin), 10: (2, PROMPT), 15: (2, b"HV_FAILURE"),
        16: (3, auth), 17: (3, stale(admin)), 18: (3, PROMPT), 19: (3, b"HV_FAILURE"),
        22: (5, stale(state)), 23: (5, b"> "), 24: (6, state), 27: (5, b"HV_FAILURE"),
    }
    if case in before:
        index, value = before[case]
        rows.insert(index, value)
    if case in (6, 11, 21, 26):
        i = {6: 1, 11: 2, 21: 4, 26: 6}[case]
        rows = rows[:i] + [rows[i][:-1]]
        if i <= 2:
            return rows, []
    if case == 12:
        rows[2] += b"x"
    if case == 13:
        rows[2] = b"sudo -p '" + auth + b"'"
    if case == 14:
        rows[2] += auth
    index = rows.index(auth) if auth in rows else 2
    return rows[:index + 1], rows[index + 1:]


class OwnerWire(RestoreWire):
    """Release the access result only after a single private answer."""

    def __init__(self, case):
        self.case = case
        rows, self.later = private_rows(case)
        public = [b"HV_ARMDISK", PROMPT]
        for label in (b"DISKKEYS", *(tag for _, tag, _ in reader.CHECKS), b"DISKQUIET"):
            public.extend((checked(label), PROMPT))
        super().__init__(public + rows, batch=1 if case in (0, 41, 45, 57) else 4096)
        self.tail = {7: 14, 20: 15, 25: 16}.get(case)
        self.prompts = 0
        self.lines = 0

    def read(self, size):
        if self.case == 38 and self.lines == 14:
            raise OSError("Synthetic console fault")
        data = super().read(size)
        if data.endswith(PROMPT):
            self.prompts += 1
            if self.prompts == self.tail:
                assert len(data) < size
                return data + b"x"
        return data

    def write(self, data):
        if self.lines == self.case - 15 and 28 <= self.case <= 31 and len(self.line) == 2:
            return 0
        if data == b"\n":
            self.lines += 1
            if self.line == PASS:
                assert not self.visible and self.later and not self.data.read()
                self.data = io.BytesIO(b"\r\n" + b"\r\n".join(self.later))
                self.later = []
        return super().write(data)


def measure(scenario):
    return exchange(*divmod(scenario, 32))[0]


def stop(scenario):
    """Read the actual failure hint, independent of the worker's marker order."""
    codes = ("owner-failure", "owner-abort", "owner-link", "owner-shell", "owner-more",
             "owner-challenge", "owner-early", "owner-output", "owner-clock", "owner-ending",
             "owner-echo", "owner-command", "owner-bash", "owner-tool",
             "owner-space", "owner-control", "owner-console", "owner-framing")
    cases = (0, 1, 2, 3, 4, 8, *range(32, 48))
    if scenario < 44:
        second, offset = divmod(scenario, len(cases))
        case = cases[offset]
    else:
        second, offset = divmod(scenario - 44, 10)
        case = 48 + offset
    complete, step = exchange(second, case)
    if complete:
        assert step == "state-prompt"
        return 0
    return codes.index(step) + 1


def exchange(second, case):
    placement, boot = ("shared", "unchanged") if second else ("aligned", "installed")
    wire = OwnerWire(case)
    status = io.StringIO()
    guest = reader.DiskConsole(reader.DiskPort(wire, boot, None), TOKEN)
    waits = []
    try:
        with patch.object(reader.time, "sleep", waits.append):
            reader.attached(guest, PASS, placement, status=status)
    except (ValueError, OSError):
        complete = False
    else:
        complete = True
    assert guest.private is None and guest.progress is None and not wire.visible
    assert len(wire.typed) == 12 and all(PASS not in line for line in wire.typed)
    sent = wire.sent.getvalue()
    lines = sent.splitlines(keepends=True)
    assert len(lines) >= 14 and b"".join(lines[1:13]).splitlines() == wire.typed
    assert reader.PREFLIGHT in wire.typed[-2]
    assert b"readonly -f blasto_system" in wire.typed[-2] and reader.setup.OWNER in wire.typed[-2]
    assert b"stty -echo -echonl" in wire.typed[-1]
    assert not any(key in line for line in wire.typed for key in (b"sudo ", b"hv-test"))
    assert sent.count(PASS) == int(16 <= case <= 27 or case in (0, 1, 2, 31))
    assert b"sudo -p " not in sent or case not in (3, 4, 5, 6, 7, 8, 28)
    assert b"hv-test" not in sent or case in (0, 1, 2, 22, 23, 24, 25, 26, 27)
    assert b"blasto_read" not in sent and b"timeout " not in sent
    log = status.getvalue().encode()
    assert all(line in reader.MARKERS for line in log.splitlines())
    assert not any(word in log for word in (TOKEN, PASS, b"HV_", b"sudo", b"/dev/", b"hv-test"))
    steps = ("owner", "owner-reply", "owner-prompt", "request", "request-prompt", "answer",
             "privilege-reply", "privilege-prompt", "state", "state-reply", "state-prompt")
    end = 1 if case >= 32 else (10, 10, 10, 1, 1, 2, 2, 2, 1, 4, 4, 4, 4, 4, 4, 4,
           6, 6, 6, 6, 7, 7, 9, 9, 10, 10, 10, 9, 0, 3, 5, 8)[case]
    progress = log.decode().splitlines()
    received = [line.split()[-1] for line in progress[progress.index(
        f"BLASTO_RESERVATION {placement} owner"):]]
    assert received[:end + 1] == list(steps[:end + 1])
    if end == 1:
        assert len(lines) == 14 and b"sudo " not in sent
        assert len(received) == 3 and received[-1] in reader.OWNER_ERRORS
    else:
        assert len(received) == end + 1
    hint = reader.failure_hint(log)
    assert hint == f"Last reservation step {placement} {received[-1]}"
    if complete:
        assert not guest.buffer and not wire.data.read() and not wire.later
        assert len(lines) == 17 and lines[13] == b"blasto_recheck\n"
        assert reader.recheck(TOKEN) in wire.typed[-2] and b"HV_OWNER_" not in wire.typed[-2]
        assert b"sudo -k" in lines[14] and lines[15] == PASS + b"\n"
        assert reader.setup.PERSIST[boot] in lines[16]
        assert waits.count(5) == 1
        slow = len(lines[0]) + sum(map(len, lines[13:]))
        assert waits.count(0.090) == slow
        assert waits.count(0.010) == slow + len(wire.typed)
        assert waits.count(0.020) == len(wire.typed)
    return int(complete), hint.split()[-1]
