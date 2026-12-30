"""Check the five Desktop phases with short reads, host assertions and no disk I/O."""
from contextlib import nullcontext
import io
from pathlib import Path
from unittest.mock import patch

import hyperv_exchange as ex
from hyperv_local_fixture import workflow
from hyperv_local_live_fixture import ENV
import hyperv_local_live as live
import hyperv_console as console
import hyperv_install as setup
from hyperv_install_fixture import GUEST, PASS, PHASES, POINT, PROMPT, TOKEN, Wire
import hyperv_setup as gui

ANSWER = b"INSTALL sda 1324cdef"


def checked(tag):
    return b"HV_" + tag + b"_" + TOKEN


def transcript(phase, case):
    wire = Wire(phase, 0)
    lines = [v for v in wire.data.getvalue().splitlines() if v != PROMPT]
    if phase in ("install", "recover"):
        lines.insert(lines.index(checked(b"LIVE")) + 1, checked(b"SESSION"))
    else:
        lines.insert(lines.index(checked(b"SYNC")), checked(b"DESKTOP"))
    if phase == "install":
        prompt = b"HV_GUI_TARGET " + ANSWER
        lines[lines.index(checked(b"BLANK")) + 1:] = [
            b"HV_GUI_OWNER", prompt, b"HV_GUI_CANCELLED", checked(b"NOCHANGE"), checked(b"RECHECK"),
            b"HV_GUI_OWNER", prompt, b"HV_GUI_INSTALLED " + POINT, checked(b"SYNC")]
        if 1 <= case <= 17:
            stages = [i for i in range(lines.index(checked(b"PLATFORM")), len(lines))
                      if lines[i] not in (checked(b"DVD"), checked(b"SOURCE"))]
            assert len(stages) == 17
            lines[stages[case - 1]] = b"HV_FAILURE"
        if case == 18:
            lines[-3] = prompt[:-1] + b"0"
        if case == 19:
            lines[-3] = prompt.replace(b"sda", b"sdb")
        if case == 20:
            lines[-2] = b"HV_GUI_INSTALLED incomplete"
        if case == 21:
            lines[-7] = b"prefix HV_GUI_CANCELLED"
        if case == 22:
            lines[-3] = prompt + b" HOME"
    if phase in ("installed", "unchanged", "restored") and case == PHASES.index(phase) + 22:
        lines.remove(checked(b"DESKTOP"))
    if case == 25 and phase == "recover":
        lines.remove(checked(b"SESSION"))
    if case == 27 and phase == "recover":
        lines.remove(checked(b"LIVE"))
    framed = []
    for line in lines:
        framed.append(line)
        if (line.startswith(b"HV_") and line.endswith(b"_" + TOKEN) or
                line == b"HV_GUI_CANCELLED" or
                line.startswith(POINT + b"  ") or line == b"Cancelled. No changes made."):
            framed.append(PROMPT)
    wire.data = io.BytesIO(b"\r\n".join(framed) + b"\r\n")
    return wire


def lifecycle(case):
    guests = []

    def connect(name):
        assert name == GUEST
        wire = transcript(PHASES[len(guests)], case)
        guests.append(wire)
        return nullcontext(wire)

    requests = io.StringIO("".join(s + "\n" for s in PHASES))
    results = io.StringIO()
    with patch.object(setup.time, "sleep"), patch.object(setup, "connect", connect), \
             patch.object(setup.secrets, "token_hex",
                                                               side_effect=lambda n: ("d" if n == 24 else "c") * (2*n)):
        try:
            setup.drive(GUEST, requests, results, desktop=True)
        finally:
            if case in (*range(1, 16), 18, 19, 21, 22):
                assert len(guests) == 1 and ANSWER not in guests[0].sent.getvalue().splitlines()
            if case in (25, 27):
                assert len(guests) == 4 and b"RESTORE " not in guests[-1].sent.getvalue()
    ex.require(results.getvalue() == "".join("verified " + p + "\n" for p in PHASES), "Incomplete sequence")
    records = [guest.sent.getvalue() for guest in guests]
    commands = [record.splitlines() for record in records]
    assert len(records) == 5 and all(b"25769803776" in s and b"hv_storvsc" in s for s in records)
    assert all(b"4096 MiB" not in s for s in records)
    assert [v.count(PASS) for v in commands] == [2, 2, 2, 0, 2]
    assert commands[0].count(b"cancel") == commands[0].count(ANSWER) == 1
    assert commands[0].index(b"cancel") < commands[0].index(ANSWER)
    start = b"python3 -I - <<'HVGUI'"
    second = start + b" && sync && printf '\\nHV_%s_%s\\n' SYNC " + TOKEN + setup.FAIL
    assert commands[0].count(start + setup.FAIL) == commands[0].count(second) == 1
    assert commands[0].index(b"cancel") < commands[0].index(second)
    assert commands[0][-1] == ANSWER
    for phase, text in zip(PHASES, records):
        if phase in ("install", "recover"):
            assert b"xrandr --current" in text and b"lxqt-panel" in text
        else:
            assert b"firefox-esr" in text and b"blasto-apps" in text
    assert records[0].count(b"/usr/bin/blasto-installer") >= 2
    assert b"blasto-install --restore" in records[3]
    assert b"test ! -e /var/tmp/hv-test" in records[4]


def selection(case):
    trial = "desktop-install"
    if case in (28, 29, 39, 40):
        env = dict(ENV, BLASTO_WINDOWS_CHECK=trial, BLASTO_LOCAL_FOLDER="blasto-local-test_456")
        if case == 39:
            console.allowed(env)
            return
        if case == 40:
            env.update(GITHUB_JOB="recipient", BLASTO_TRIAL=trial)
            del env["BLASTO_WINDOWS_CHECK"]
            ex.context(env, "Windows", "open")
            return
        run = live.selection(env)
        ex.require(run["trial"] == trial, "Select the Desktop installer")
        if case == 29:
            image = live.Boot(Path("test"), run)
            ex.require(image.iso.name == "blasto-desktop-amd64.iso", "Select the Desktop ISO")
    elif case < 35:
        ex.volume_size(((640 << 20) + 1, 640 << 20, 1024 << 20, (1024 << 20) + 1, True)[case - 30], "desktop")
    elif case < 38:
        wire = Wire("install", 0)
        try:
            gui.install(wire, (b"", PASS[:-1], b"g" * 48)[case - 35], setup.UNTOUCHED, setup.KEY)
        finally:
            assert not wire.sent.getvalue()
    else:
        workflow()
        scripts = Path(__file__).parent / "windows"
        script = (scripts / "hyperv-install.ps1").read_text() + (scripts / "hyperv-live.ps1").read_text()
        pos = 0
        for marker in ("$choice -ceq 'desktop-install') { 24GB } else { 4GB }", "-SizeBytes $size",
                       "$disk.Size -ne $size", "-ControllerNumber 0 -ControllerLocation 0", "Test-VHD",
                       "if ($edition -ceq 'Desktop') { 4GB }", "Test-LinuxInstall $created $Root $Image",
                       "$choice -cin @('core-install', 'desktop-install')) { 2 } else { 1 }"):
            pos = script.index(marker, pos) + len(marker)


def measure(scenario):
    if not 0 <= scenario <= 40:
        raise AssertionError("Unknown graphical installation case")
    try:
        if scenario < 28:
            lifecycle(scenario)
        else:
            selection(scenario)
    except ValueError:
        return 0
    return 1
