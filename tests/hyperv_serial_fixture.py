"""Exercise the serial installation worker without starting a VM."""
from io import BytesIO, StringIO
from unittest.mock import patch

import hyperv_install as setup
from hyperv_install_fixture import DISK, PASS, POINT, PROMPT, TOKEN, Wire

LABELS = ("DVD", "SOURCE", "OPTICAL")


def optical(case):
    """Emulate a single-byte receiver and a delayed prompt after each reply."""
    failure, target = divmod(case, 3)
    status = StringIO()
    sent, pending, calls = bytearray(), bytearray(), []
    full = False
    index = 0

    class Peer:
        def write(self, data):
            nonlocal full
            assert len(data) == 1 and not full and not pending and index < len(LABELS)
            assert status.getvalue().endswith("BLASTO_STEP install " + LABELS[index] + "\n")
            if index == target and failure == 1 and len(sent) == 7:
                return 0
            full = True
            sent.extend(data)
            return 1

        def pause(self, seconds):
            nonlocal full
            assert full and 0.010 <= seconds < 0.1
            full = False

        def flush(self):
            nonlocal index
            assert not full and not pending and sent.count(b"\n") == 1 and sent.endswith(b"\n")
            label = LABELS[index].encode()
            prefix = b"if "
            suffix = (b"; then printf '\\nHV_%s_%s\\n' " + label + b" " + TOKEN +
                      b"; else printf '\\nHV_%s\\n' FAILURE; fi\n")
            assert sent.startswith(prefix) and sent.endswith(suffix)
            calls.append(bytes(sent[len(prefix):-len(suffix)]))
            sent.clear()
            token = b"\r\nHV_" + label + b"_" + TOKEN + b"\r\n"
            prompt = PROMPT if case != 1 else b"\033[?2004hblasto@lab-7:~$ "
            if index == target:
                token = {
                    2: b"HV_FAILURE\r\n" + token,
                    3: token.replace(TOKEN, b"f" * 32),
                    4: token.replace(label, b"OTHER"),
                    5: b"",
                    6: token.rstrip(),
                }.get(failure, token)
                prompt = {
                    7: b"", 8: b"root@blasto:~$ ", 9: b"blasto@blasto:~# ",
                    10: b"HV_FAILURE\r\n" + prompt, 11: b"prefix" + prompt,
                    12: prompt[:-1], 13: prompt.replace(b":~", b":/tmp"),
                    14: b"blasto@" + b"x" * 65 + b":~$ ",
                }.get(failure, prompt)
            pending.extend(token + prompt)
            index += 1

        def read(self, size):
            count = min(size, 4096 if case == 0 else 1 if case == 1 else 7)
            result = bytes(pending[:count])
            del pending[:count]
            return result

    peer = Peer()
    session = setup.InstallConsole(setup.SerialPort(peer, "install", status), TOKEN)
    with patch.object(setup.time, "sleep", peer.pause):
        try:
            setup.optical(session)
        finally:
            raw = status.getvalue().encode()
            assert TOKEN not in raw and PROMPT not in raw and b"/dev" not in raw
            assert all(line in setup.SIGNALS for line in raw.splitlines())
            expected = LABELS[target]
            if failure:
                assert len(calls) == target + int(failure != 1)
                expected += "" if failure == 1 else "-reply" if failure <= 6 else "-prompt"
            else:
                expected = "OPTICAL-prompt"
            assert setup.failure_hint(raw) == "Last installation step install " + expected
    assert not failure and not pending and not sent and not full and not session.buffer
    assert len(calls) == 3 and b" && ".join(calls) == setup.OPTICAL
    assert b"/dev/sr0" in calls[0] and b"sr0/ro" in calls[0] and b"/run/live/media" in calls[1]
    assert b"overlay" in calls[2] and b"hv_storvsc" in calls[2] and b"storvsc_host" in calls[2]


def interactive(case):
    # A valid line from the interactive utility does not establish that the
    # utility has exited or that Bash can safely accept another command.
    phase, step, marker, forbidden = (
        ("install", "cancelled", b"Cancelled. No changes made.", b" NOCHANGE "),
        ("install", "finish", b"start the VM from its virtual disk.", b" SYNC "),
        ("recover", "match", b"  6.12.0", b"--restore"),
        ("recover", "cancelled", b"Cancelled. No changes made.", b"RESTORE "),
        ("recover", "SYNC", b"HV_SYNC_" + TOKEN, b"if sync;"),
        ("installed", "privilege", b"HV_ADMIN_" + TOKEN, b" STATE "),
    )[case]
    wire = Wire(phase, 0)
    transcript, status = wire.data.getvalue(), StringIO()
    before = marker + b"\r\n" + PROMPT
    assert transcript.count(before) == 1
    wire.data = BytesIO(transcript.replace(before, marker + b"\r\nHV_FAILURE\r\n" + PROMPT))
    session = setup.InstallConsole(setup.SerialPort(wire, phase, status), TOKEN)
    with patch.object(setup.time, "sleep", lambda delay: None):
        try:
            setup.trial(session, phase, PASS, None if phase == "install" else POINT)
        finally:
            assert forbidden not in wire.sent.getvalue()
            assert setup.failure_hint(status.getvalue().encode()) == (
                "Last installation step " + phase + " " + step + "-prompt")
    raise AssertionError("Unexpected success")


def recovery(n):
    """Model a console that accepts no more input after confirmation."""
    wire, status = Wire("recover", 0), StringIO()
    data = wire.data.getvalue()
    ack = b"HV_SYNC_" + TOKEN
    tail = ack + b"\r\n" + PROMPT + b"\r\n"
    assert data.endswith(tail)
    replies = {
        53: ack + b"\n" + PROMPT,
        54: ack + b"\r\n\x1b[?2004h" + PROMPT,
        55: b"HV_SYNC_" + b"0" * 32 + b"\r\n" + tail,
        56: PROMPT + b"\r\n" + tail,
        57: ack[:-1] + b"\r\n" + PROMPT,
        58: PROMPT,
        59: b"HV_FAILURE\r\n" + tail,
        60: ack + b"\r",
        61: ack + b" extra\r\n" + PROMPT,
        62: ack + b"\r\n",
        63: ack + b"\r\nblasto@blasto:~# ",
    }
    wire.data = BytesIO(data[:-len(tail)] + replies.get(n, tail))
    if n == 52:
        wire.read = lambda count: wire.data.read(1)
    session = setup.InstallConsole(setup.SerialPort(wire, "recover", status), TOKEN)
    with patch.object(setup.time, "sleep", lambda delay: None):
        try:
            setup.trial(session, "recover", PASS, POINT)
        finally:
            commands = wire.sent.getvalue().splitlines()
            base = b"blasto-install --restore " + POINT
            success = b" && sync && printf '\\nHV_%s_%s\\n' SYNC " + TOKEN
            expected = [base + setup.FAIL, b"", base + success + setup.FAIL, b"RESTORE " + DISK + b" " + POINT]
            assert commands[-4:] == expected and commands.count(expected[-1]) == 1
            assert sum(b"sync" in line for line in commands) == 1
            stage = "SYNC-prompt" if n < 55 or n >= 62 else "SYNC-reply"
            events = status.getvalue().encode()
            assert setup.failure_hint(events) == "Last installation step recover " + stage
            assert TOKEN not in events and DISK not in events and POINT not in events and PASS not in events


def measure(scenario):
    try:
        if scenario < 45:
            optical(scenario)
        elif scenario < 51:
            interactive(scenario - 45)
        else:
            recovery(scenario)
    except ValueError:
        return 0
    return 1
