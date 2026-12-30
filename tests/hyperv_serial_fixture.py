"""Exercise the serial installation worker without starting a VM."""
from io import BytesIO, StringIO
from unittest.mock import patch

import hyperv_install as setup
from hyperv_install_fixture import PASS, POINT, PROMPT, TOKEN, Wire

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
        ("recover", "finish", b"verify the restored system.", b" SYNC "),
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


def measure(scenario):
    try:
        if scenario < 45:
            optical(scenario)
        else:
            interactive(scenario - 45)
    except ValueError:
        return 0
    return 1
