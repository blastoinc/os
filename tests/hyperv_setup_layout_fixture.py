"""Check both Desktop partition queries on synthetic serial streams."""
import io
from unittest.mock import call, patch

import hyperv_install as setup
import hyperv_setup as gui
from hyperv_install_fixture import PROMPT, TOKEN, Wire
from hyperv_setup_disk_fixture import transcript


def measure(scenario):
    after, case = divmod(scenario, 20)
    label, tag = (b"NOCHANGE", b"AFTERIO") if after else (b"BLANK", b"BEFOREIO")
    stage = label.decode("ascii")
    secret = b"do-not-log"
    marker = b"HV_" + label + b"_" + TOKEN
    stale = marker.replace(TOKEN, b"a" * 32)
    other = b"HV_OTHER_" + secret
    packet = transcript(label, tag, 0)
    reply = marker + b"\r\n"
    assert packet.startswith(reply + PROMPT)
    # Real printf output begins with a newline. Keep the failure visible
    # both at buffer offset zero and after a leading line terminator.
    failure = b"\r\nHV_FAILURE" if not after else b"HV_FAILURE"
    before = {4: PROMPT, 5: b"> ", 6: stale, 7: other, 8: b"HV_" + tag + b"_" + TOKEN,
              9: failure, 10: b"Kernel panic", 11: b"UEFI Interactive Shell"}
    during = {12: marker, 13: stale, 14: other, 15: b"> ", 16: failure}
    if case == 2:
        packet = packet.replace(b"\r\n", b"\n")
    elif case == 3:
        packet = b"boot message\r\n" + packet
    elif case in before:
        packet = before[case] + b"\r\n" + packet
    elif case in during:
        packet = reply + during[case] + b"\r\n" + packet[len(reply):]
    elif case == 17:
        packet = marker[:-1]
    elif case == 18:
        packet = reply
    elif case == 19:
        packet = reply + PROMPT

    wire, log = Wire("install", 0), io.StringIO()
    wire.data = io.BytesIO(packet)
    if case in (1, 6, 12, 15):
        wire.read = lambda size: wire.data.read(1)
    port = setup.SerialPort(wire, "install", log)
    session = setup.InstallConsole(port, TOKEN)
    session.desktop = case != 19
    with patch.object(setup.time, "sleep") as wait:
        try:
            if case == 19:
                # Core still uses its combined partition and counter check.
                session.check(label, setup.UNTOUCHED)
            else:
                gui.check_disk(session, label)
        except ValueError:
            assert 4 <= case < 19
            assert b"/sys/block/" not in wire.sent.getvalue()
            suffix = "-reply" if case in before or case == 17 else "-prompt"
            if 4 <= case <= 8 or 12 <= case <= 15:
                suffix += "-order"
            hint = setup.failure_hint(log.getvalue().encode())
            assert hint == "Last installation step install " + stage + suffix
            return 0
        finally:
            sent = wire.sent.getvalue()
            expected = [call(0.010)] if case == 19 else [call(0.010), call(0.020)]
            assert sent.endswith(b"\n") and wait.call_args_list == expected * len(sent)
            status = log.getvalue().encode()
            assert all(value not in status for value in (TOKEN, secret, stale, b"/dev/", b"/sys/"))
            assert ((stage + "-send").encode() in status) == (case != 19)
    assert case < 4 or case == 19
    assert wire.data.read() == b""
    assert sent.count(b"\n") == (1 if case == 19 else 2)
    assert b"/sys/block/sda/stat" in sent and (b"sha256sum" in sent) == (case != 19)
    return 1
