"""Reject buffered setup output without exposing any of its contents."""
import io

import hyperv_install as flow
import hyperv_setup as setup
from hyperv_setup_fixture import PASS, TOKEN

INSTALL = ("ARMGUI KEYS PREVIEW BLANK BEFOREIO GUIA GUIB GUIC GUID GUIE GUIF GUIG GUIH "
           "GUICOPY GUIHASH PRIVATE ARMRETRY REKEYS NOCHANGE AFTERIO RECHECK GUIRECHECK REPRIVATE")
RESTORE = ("ARMCANCEL CANCELKEYS WAITDISK HOLDKEY CANCELQUIET "
           "ARMCONFIRM CONFIRMKEYS WAITAGAIN VERIFYKEY CONFIRMQUIET")
TAGS = INSTALL.split() + RESTORE.split()


def measure(scenario):
    assert set(flow.PENDING) == {tag + "-prompt" for tag in TAGS}
    boot = "recover" if len(INSTALL.split()) <= scenario < len(TAGS) or scenario == len(TAGS) + 1 else "install"
    stream, log = io.BytesIO(), io.StringIO()
    port = flow.SerialPort(stream, boot, log)
    session = flow.InstallConsole(port, TOKEN)
    session.desktop = True
    keys = setup.CheckedKeys(session)
    expected = "setup-pending"
    if scenario < len(TAGS):
        label = TAGS[scenario]
        keys.enter(label + "-prompt")
        expected = label + "-pending"
        # The next command can have a different label before its first byte.
        keys.enter("PREVIEW-send" if boot == "install" else "WAITDISK")
    elif scenario == len(TAGS) + 1:
        keys.enter("CANCELKEYS-prompt")
        keys.enter("SYNC-prompt")
    elif scenario == len(TAGS) + 2:
        keys.enter("KEYS-prompt")
        keys.enter("untrusted-prompt")
    else:
        assert scenario == len(TAGS)

    session.buffer = b"\r\nHV_FAILURE " + TOKEN + b" " + PASS
    try:
        keys.write(b"g")
    except ValueError as error:
        assert str(error) == "Unexpected data after the setup prompt."
    else:
        raise AssertionError("Sent another key with buffered data")
    events = log.getvalue().encode()
    assert events and all(s in flow.SIGNALS for s in events.splitlines())
    assert not any(s in events for s in (TOKEN, PASS, b"HV_FAILURE", b"untrusted"))
    assert not stream.getvalue() and port.last == expected
    assert flow.failure_hint(events) == "Last installation step " + boot + " " + expected
    return int(expected != "setup-pending")
