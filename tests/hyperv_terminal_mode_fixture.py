"""Exercise the four terminal transitions on a synthetic serial stream."""
import io
from unittest.mock import call, patch

import hyperv_install as flow
import hyperv_setup as setup
from hyperv_restore_keys_fixture import FaultWire
from hyperv_setup_fixture import PASS, PROMPT, TOKEN, checked

STAGES = ((b"ARMGUI", b"KEYS", b"PRIVATE"),
          (b"ARMRETRY", b"REKEYS", b"REPRIVATE"),
          (b"ARMCANCEL", b"CANCELKEYS", b"CANCELQUIET"),
          (b"ARMCONFIRM", b"CONFIRMKEYS", b"CONFIRMQUIET"))


def measure(scenario):
    phase, case = divmod(scenario, 16)
    arm, start, stop = STAGES[phase]
    previous, first, last = STAGES[phase ^ 1]
    opening = b"HV_" + arm
    nonce = checked(start)
    stale = nonce.replace(TOKEN, b"f" * len(TOKEN))
    assert stale != nonce
    lines = [opening, PROMPT, nonce, PROMPT, checked(stop), PROMPT]
    # Keep a correct exchange behind each injected line. It must never
    # rescue the attempt that has already failed.
    before = {2: b"HV_FAILURE", 3: PROMPT, 4: b"> ", 5: b"HV_" + previous, 6: opening}
    after = {9: b"HV_FAILURE", 10: stale, 11: checked(first), 12: nonce}
    pending = -1
    if case in before:
        lines.insert(0, before[case])
    elif case in after:
        lines.insert(2, after[case])
    elif case in (7, 13):
        pending = len(b"\r\n".join(lines[:2 if case == 7 else 4]))
    elif case == 14:
        lines.insert(4, checked(last))

    fault = 5 if case == 8 else None
    wire = FaultWire(lines, 0 if fault else -1, fault, pending)
    wire.batch = 1 if case == 1 else 4096
    log = io.StringIO()
    boot = "install" if phase < 2 else "recover"
    port = flow.SerialPort(wire, boot, log)
    session = flow.InstallConsole(port, TOKEN)
    session.desktop = True
    entered = False
    with patch.object(flow.time, "sleep") as delay:
        try:
            with setup.public_checks(session, start, last if case == 15 else stop):
                entered = True
            session.send(PASS)
            ok = True
        except (OSError, ValueError):
            ok = False

    assert session.stream is port
    sent = wire.sent.getvalue().splitlines()
    assert ok == (case < 2) and entered == (ok or case == 14), (scenario, port.last, ok, entered)
    assert wire.injected == bool(fault)
    assert sent.count(PASS) == int(ok) and all(PASS not in s for s in wire.typed)
    if case == 15:
        assert not sent and not log.getvalue()
        return 0
    assert delay.call_args_list.count(call(0.090)) == len(sent[0]) + 1
    assert len(sent[0]) <= 75 and opening not in sent[0] and TOKEN not in sent[0]
    assert b"stty icanon echo" in sent[0] and b"if " not in sent[0]
    if ok:
        assert len(sent) == 4 and wire.typed == sent[1:3] and sent[-1] == PASS
        assert not wire.visible and not wire.pending and wire.data.read() == b""
        assert start + b" " + TOKEN in sent[1] and nonce not in sent[1]
        assert b"! -o histexpand" in sent[1] and b"t.ICANON|t.ECHO" in sent[1]
        assert stop + b" " + TOKEN in sent[2] and b"stty -echo -echonl" in sent[2]
        assert all(b"t.tcgetattr(0)" in s for s in wire.typed)
    else:
        expected = {2: arm + b"-reply", 3: arm + b"-reply-order", 4: arm + b"-reply-order",
                    5: arm + b"-reply-order", 6: arm + b"-prompt-order", 7: arm + b"-pending",
                    8: b"setup-echo", 9: start + b"-reply", 10: start + b"-reply-order",
                    11: start + b"-reply-order", 12: start + b"-prompt-order", 13: start + b"-pending",
                    14: stop + b"-reply-order"}
        assert port.last == expected[case].decode(), (scenario, port.last)
    events = log.getvalue().encode()
    assert events and all(s in flow.SIGNALS for s in events.splitlines())
    assert not any(s in events for s in (TOKEN, PASS, stale, b"HV_FAILURE", b"stty", b"python3"))
    return int(ok)
