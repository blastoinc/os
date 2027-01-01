"""Time the real installed Desktop commands against a synthetic Hyper-V serial port."""
from io import BytesIO, StringIO
from unittest.mock import patch

import hyperv_install as flow
from hyperv_install_fixture import PROMPT, TOKEN
from hyperv_pacing_fixture import Wire
from hyperv_session import PHASES, SESSION


class Stream(Wire):
    def __init__(self, fault, reply, split):
        super().__init__(fault)
        self.incoming = BytesIO(reply)
        self.split = split

    def read(self, size):
        assert self.flushed and size > 0
        return self.incoming.read(1 if self.split else size)


def startup(boot, choice):
    ok = b"HV_LXQT_" + TOKEN + b"\r\n"
    full = ok + PROMPT
    replies = (
        full, full, ok + b"\x1b[?2004h" + PROMPT, b"Starting\r\n" + full,
        ok.replace(TOKEN, b"a" * 32) + full, b"HV_PROMPT_" + TOKEN + b"\r\n" + full,
        PROMPT + b"\r\n" + full, b"> \r\n" + full, ok + full, b"HV_FAILURE\r\n" + full,
        b"", ok, full, full, ok + b"HV_FAILURE\r\n" + PROMPT, ok + b"> \r\n" + PROMPT,
    )
    fault = {12: 1, 13: 2}.get(choice, 0)
    stream = Stream(fault, replies[choice], choice in (1, 4, 6, 8, 15))
    log = StringIO()
    guest = flow.InstallConsole(flow.SerialPort(stream, boot, log), TOKEN)
    guest.desktop = True
    result = 1
    with patch.object(flow.time, "sleep", stream.delay):
        try:
            guest.check(b"LXQT", SESSION)
        except BrokenPipeError:
            assert choice == 13
            result = 0
        except ValueError as error:
            assert choice >= 4 and choice != 13
            if choice == 12:
                assert str(error) == "Short serial write"
            elif choice in (10, 11):
                assert str(error) == "Guest disconnected."
            elif choice in (9, 14):
                assert str(error) == "Guest check failed."
            else:
                assert str(error) == "Unexpected Desktop setup response."
            result = 0
    payload = b"".join(byte for _, byte in stream.sent)
    if fault:
        assert payload == b"if"
    else:
        assert payload.startswith(b"if " + SESSION + b"; then ")
    assert stream.flushed == (fault == 0)
    assert [tick for tick, _ in stream.sent] == [15000 + 100 * i for i in range(len(payload))]
    assert stream.now == 15000 + 100 * (len(payload) if not fault else 1)
    if not fault:
        assert payload.endswith(b"; fi\n") and payload.count(b"\n") == 1
    labels = log.getvalue().splitlines()
    assert all(line.startswith("BLASTO_STEP " + boot + " ") for line in labels)
    assert TOKEN.decode() not in log.getvalue() and SESSION.decode() not in log.getvalue()
    steps = [line.split(" ")[-1] for line in labels]
    assert steps[:2] == ["LXQT-settle", "LXQT"] and steps.count("LXQT-settle") == 1
    if choice in (4, 5, 6, 7):
        assert steps[-1] == "LXQT-reply-order"
    if choice in (8, 15):
        assert steps[-1] == "LXQT-prompt-order"
    if result:
        assert steps[-1] == "LXQT-prompt" and not guest.buffer and not stream.incoming.read()
    return result


def measure(scenario):
    if scenario < 48:
        return startup(PHASES[scenario // 16], scenario % 16)
    group, fault = divmod(scenario - 48, 4)
    phase, ms = (("welcome", 30), ("welcome-prompt", 30), ("browser", 30), ("SHORTCUT", 100))[group]
    stream = Wire(fault)
    log = StringIO()
    guest = flow.InstallConsole(flow.SerialPort(stream, "installed", log), TOKEN)
    guest.desktop = True
    guest.phase = phase
    data = b"" if fault == 3 else b"public"
    with patch.object(flow.time, "sleep", stream.delay):
        try:
            guest.send(data)
        except ValueError as error:
            assert str(error) == "Short serial write" and fault == 1
        except BrokenPipeError:
            assert fault == 2
    expected = data[:2] if fault in (1, 2) else data + b"\n"
    assert stream.sent == [(i * ms, bytes([byte])) for i, byte in enumerate(expected)]
    assert stream.flushed == (fault in (0, 3))
    assert stream.now == (len(expected) if stream.flushed else 1) * ms
    tag = "app-SHORTCUT" if phase == "SHORTCUT" else phase
    assert log.getvalue() == "BLASTO_STEP installed " + tag + "\n"
    return int(stream.flushed)
