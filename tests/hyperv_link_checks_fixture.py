"""Exercise the live session checks without a VM, disk or network."""
from io import BytesIO, StringIO

import hyperv_link as link
from hyperv_console_fixture import Serial, TOKEN

TAGS = (b"KIND", b"INSTALLER", b"REPORT", b"CORE", b"AUDIT", b"LIVE")
PROMPT = b"blasto@guest:~$ "


def measure(scenario):
    if not 0 <= scenario < 60:
        raise AssertionError("Unknown live check")
    target, case = divmod(scenario, 10)
    replies = []
    for index, tag in enumerate(TAGS):
        token = b"HV_" + tag + b"_" + TOKEN
        prompt = PROMPT
        if target == index:
            if case == 2:
                token = b"HV_FAILURE"
            if case == 3:
                token = token[:-1] + b"0"
            if case == 4:
                token = token.replace(tag, TAGS[index - 1])
            if case == 5:
                prompt = b""
            if case == 6:
                token = b"Kernel panic\r\n" + token
            if case == 7:
                token = b"prefix " + token
            if case == 8:
                token, prompt = token[:-1], b""
            if case == 9:
                prompt = b"root@guest:~$ "
        replies.extend([token, prompt])
        if target == index and case > 1:
            break
    wire, report = Serial(28), StringIO()
    wire.inbox = BytesIO(b"\r\n".join(replies))
    if case == 0:
        wire.read = lambda size: wire.inbox.read(1)
    if case == 1:
        wire.read = wire.inbox.read
    side = "right" if target % 2 else "left"
    session = link.LinkConsole(wire, TOKEN, side, report)
    try:
        link.live_checks(session)
    except ValueError:
        lines = report.getvalue().encode().splitlines()
        assert lines and all(line in link.NOTES for line in lines)
        suffix = "-prompt" if case in (5, 9) else "-reply"
        assert link.NOTES[lines[-1]] == (side, TAGS[target].decode() + suffix)
        assert len(wire.sent.splitlines()) == target + 1
        return 0
    sent = wire.sent.splitlines()
    assert len(sent) == len(TAGS)
    checks = []
    for line, tag in zip(sent, TAGS):
        assert line.startswith(b"if ") and len(line) < 220
        command, guard = line[3:].split(b"; then printf ", 1)
        assert guard == (b"'\\nHV_%s_%s\\n' " + tag + b" " + TOKEN +
                         b"; else printf '\\nHV_%s\\n' FAILURE; fi")
        checks.append(command)
    assert b" && ".join(checks) == link.LIVE
    assert checks[4] == b'audit=$(dpkg --audit) && test -z "$audit"'
    assert wire.inbox.read() == b"" and session.buffer == b""
    return 1
