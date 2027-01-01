"""Test two Desktop restore offers over a fake serial port. No guest or disk."""
import io
from unittest.mock import call, patch

import hyperv_install as setup
from hyperv_install_fixture import DISK, POINT, PROMPT, TOKEN
from hyperv_setup_fixture import SetupWire, checked

HEADER = b"Offline disk /dev/sda | " + DISK
ENTRY = POINT + b"  6.12.117+deb13-amd64"
ASK = b"Type the following phrase to restore. Press Enter to cancel."
ANSWER = b"RESTORE " + DISK + b" " + POINT
CANCEL = b"Cancelled. No changes made."
BACKUP = b"Restored a writable system. The previous root is retained as @failed-" + POINT
FINISH = b"Shut down, eject the ISO and verify the restored system."
DONE = b"HV_SYNC_" + TOKEN


def offer(second, case):
    label = b"VERIFYKEY" if second else b"HOLDKEY"
    tag = b"HV_" + label + b"_" + TOKEN
    lines = [tag, PROMPT, HEADER, ENTRY, b"Restores system files.", ASK, ANSWER, b"> "]
    alternate = DISK[:-1] + b"f"
    other = POINT[:-1] + b"f"
    if case == 2:
        lines[1] = b"\x1b[?2004h" + PROMPT
    if case == 3:
        lines[0] = b"HV_FAILURE"
    if case == 4:
        lines[0] = tag[:-1] + b"d"
    if case == 5:
        lines[0] = tag.replace(label, b"HOLDKEY" if second else b"VERIFYKEY")
    if case == 6:
        return [tag]
    if case == 7:
        lines[2] = HEADER.replace(b"sda", b"sdb")
    if case == 8:
        lines[2] = HEADER.replace(DISK, alternate)
    if case == 9:
        lines[2] += b" extra"
    if case == 10:
        lines[2:2] = [HEADER.replace(DISK, alternate)]
    if case == 11:
        lines[2:2] = [PROMPT]
    if case == 12:
        lines[2:2] = [b"> "]
    if case == 13:
        lines[2] = b"HV_FAILURE"
    if case == 14:
        lines[3] = other + b"  6.12.0"
    if case == 15:
        lines[3] = POINT + b"  Checkpoint failed validation"
    if case == 16:
        lines[3] = POINT + b"  "
    if case == 17:
        lines[3] += b" failure"
    if case == 18:
        lines[3] = b"prefix " + ENTRY
    if case == 19:
        lines[3] = PROMPT
    if case == 20:
        lines[4] = HEADER
    if case == 21:
        lines[4] = ANSWER
    if case == 22:
        lines[4] = PROMPT
    if case == 23:
        lines[4] = b"HV_FAILURE"
    if case == 24:
        lines[5] = b"Type the following phrase to begin. Press Enter to cancel."
    if case == 25:
        lines[6] = ANSWER.replace(DISK, alternate)
    if case == 26:
        lines[6] = ANSWER.replace(POINT, other)
    if case == 27:
        lines[6] = ANSWER + b" NOW"
    if case == 28:
        lines[6] = b"prefix " + ANSWER
    if case == 29:
        lines[7] = b">"
    if case == 30:
        lines[4] = ENTRY
    if case == 31:
        return lines[:3]
    if case == 32:
        lines[3] = POINT + b"  6.12.118+deb13-amd64"
    return lines


def measure(scenario):
    if not 0 <= scenario < 64:
        raise AssertionError("Unexpected restore case")
    second, case = divmod(scenario, 32)
    # Both an invalid status and a valid but changed kernel must be refused.
    variants = (17, 32) if case == 17 else (case,)
    return max(exercise(second, variant) for variant in variants)


class RestoreWire(SetupWire):
    """Deliver batched replies only as far as the current shell prompt."""

    def __init__(self, lines, batch=5):
        super().__init__("recover")
        self.batch = batch
        self.data = io.BytesIO(b"\r\n".join(lines))

    def read(self, size):
        if self.pending:
            return super().read(size)
        limit = min(self.batch, size)
        start = self.data.tell()
        end = self.data.getvalue().find(PROMPT, max(0, start + 1 - len(PROMPT)))
        if end >= 0:
            limit = min(limit, end + len(PROMPT) - start)
        return self.data.read(limit)


def exchange(second, case):
    opening = b"CONFIRMKEYS" if second else b"CANCELKEYS"
    waiting = b"WAITAGAIN" if second else b"WAITDISK"
    quiet = b"CONFIRMQUIET" if second else b"CANCELQUIET"
    challenge = offer(second, case)
    arm = b"HV_ARMCONFIRM" if second else b"HV_ARMCANCEL"
    result = [arm, PROMPT, checked(opening), PROMPT]
    if not second:
        result.extend((b"HV_ROWS_" + TOKEN, HEADER, ENTRY, PROMPT))
    result.extend((checked(waiting), PROMPT, *challenge[:2]))
    if len(challenge) > 2:
        result.extend((checked(quiet), PROMPT, *challenge[2:]))
    return result


def exercise(second, case):
    lines = exchange(False, 0 if second else case)
    lines.extend((CANCEL, PROMPT))
    lines.extend(exchange(True, case if second else 0))
    lines.extend((BACKUP, FINISH, DONE, PROMPT))
    if case == 2:
        lines = [POINT + b"  6.12.0" if line == ENTRY else line for line in lines]
    wire = RestoreWire(lines, 1 if case == 0 else 4096 if case == 1 else 5)
    progress = io.StringIO()
    session = setup.InstallConsole(setup.SerialPort(wire, "recover", progress), TOKEN)
    session.desktop = True
    with patch.object(setup.time, "sleep") as delay:
        try:
            setup.recover(session, POINT)
        except ValueError:
            sent = wire.sent.getvalue().splitlines()
            assert ANSWER not in sent and sent.count(b"") <= second
            report = progress.getvalue().encode()
            assert TOKEN not in report and POINT not in report and DISK not in report
            assert b"/dev/" not in report and b"HV_FAILURE" not in report
            if not second:
                assert not any(b"VERIFYKEY" in cmd for cmd in sent)
            if case >= 7:
                step = ("restore-confirm" if second else "restore-cancel")
                assert setup.failure_hint(report).startswith("Last installation step recover " + step)
            return 0
    cmds = wire.sent.getvalue().splitlines()
    assert len(cmds) == 15 and cmds[2] == setup.listing_command(TOKEN)
    assert b"readonly restore_key=" + POINT in cmds[4]
    assert b"readonly" not in cmds[11]
    for i, label, arm in ((4, b"HOLDKEY", 0), (11, b"VERIFYKEY", 8)):
        assert b"stty icanon echo" in cmds[arm]
        assert b"tcgetattr(0)" in cmds[arm + 1] and b"ICANON|t.ECHO" in cmds[arm + 1]
        assert b"udevadm settle --timeout=30" in cmds[i - 1]
        assert b'test "$restore_key" = ' + POINT in cmds[i] and label in cmds[i]
        assert b"stty -echo -echonl" in cmds[i + 1] and b"tcgetattr(0)" in cmds[i + 1]
    restore = b'blasto-install --restore "$restore_key"'
    assert cmds[6] == restore + setup.FAIL and cmds[7] == b""
    assert cmds[13] == session.with_sync(restore) + setup.FAIL and cmds[14] == ANSWER
    assert wire.typed == cmds[1:6] + cmds[9:13] and not wire.visible and not wire.pending
    # Each public check paces its line feed. Include the quiet commands,
    # their replies and both lines that enable echo in the slower group.
    assert delay.call_args_list.count(call(0.020)) == 9
    assert delay.call_args_list.count(call(0.090)) == sum(len(cmds[i]) + 1 for i in (0, 6, 7, 8, 13, 14))
    assert session.stream.last == "SYNC-prompt"
    return 1
