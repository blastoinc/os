"""Replay owner sign-in, welcome and browser responses. Never inject real guest input."""
from contextlib import nullcontext, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as console
import hyperv_exchange as ex
import hyperv_install as install
from hyperv_install_fixture import GUEST, PASS, PHASES, PROMPT, TOKEN
import hyperv_local_fixture as host
import hyperv_local_live as live
from hyperv_local_live_fixture import ENV
import hyperv_session as session
from hyperv_setup_fixture import checked, transcript

ID = "55555555-6666-7777-8888-999999999999"
DISK = "5" * 32
LOCAL = dict(ENV, BLASTO_WINDOWS_CHECK="desktop-session", BLASTO_LOCAL_FOLDER="blasto-local-test_456")


def steps(phase):
    question = [b"What would you like to do first?", b"  3. Browse the web",
                b"Choose one number, or press Enter to skip > ",
                b"App numbers, separated by spaces, or Enter for none > ",
                b"  2. Firefox ESR", b"Shortcut numbers, or Enter for none > ",
                b"Apply these choices? [y/N] "]
    lines = []
    if phase == "installed":
        lines = [checked(b"ABSENT"), *question, b"Run blasto-apps any time", checked(b"CANCELLED"),
                 *question, b"Your apps are ready.", b"Run blasto-apps any time"]
    lines.extend((checked(b"SHORTCUT"), checked(b"TTYNAME"), checked(b"TTYPASS"), checked(b"LXQT")))
    if phase != "installed":
        lines.append(b"BLASTO_COMMON_OK")
    if phase != "unchanged":
        lines.extend((b"BLASTO_COMMON_OK", checked(b"BROWSER")))
    lines.append(checked(b"FINAL"))
    return lines


def lifecycle(n):
    guests, keys = [], []
    messages = StringIO()
    phases = dict.fromkeys(range(1, 14), "installed")
    phases.update({14: "unchanged", 15: "unchanged", 16: "restored", 17: "restored",
                   18: "restored", 19: "restored", 20: "installed", 62: "installed", 63: "installed"})

    def attach(name):
        assert name == GUEST
        phase = PHASES[len(guests)]
        wire = transcript(phase, 0)
        guests.append(wire)
        if phase in session.PHASES:
            headers = wire.data.getvalue().splitlines()
            # Do not read the next simulated command's answer into an earlier prompt.
            wire.read = lambda size: wire.data.read(min(1, size))
            extra = steps(phase)
            if phase == phases.get(n):
                if n in (2, 4):
                    extra[2 if n == 2 else 14] = b"  25. Other"
                elif n == 5:
                    extra.remove(b"Your apps are ready.")
                elif n == 62:
                    extra.insert(7, PROMPT)
                elif n == 63:
                    extra.insert(16, checked(b"ABSENT"))
                elif n == 20:
                    extra.insert(2, b"  4. Browse the web")
                elif n in (11, 17):
                    extra[extra.index(checked(b"BROWSER"))] = b"HV_BROWSER_" + b"0" * 32
                elif n in (10, 14, 16):
                    extra.remove(b"BLASTO_COMMON_OK")
                elif n == 18:
                    extra.remove(checked(b"SHORTCUT"))
                elif n == 19:
                    headers.remove(checked(b"SYNC"))
                else:
                    tag = {1: b"ABSENT", 3: b"CANCELLED", 6: b"SHORTCUT", 7: b"TTYNAME",
                           8: b"TTYPASS", 9: b"LXQT", 12: b"BROWSER", 13: b"FINAL", 15: b"FINAL"}[n]
                    extra[extra.index(checked(tag))] = b"HV_FAILURE"
            insert = headers.index(checked(b"DESKTOP")) + 2
            framed = []
            for line in extra:
                framed.append(line)
                if line.startswith(b"HV_") or line in (b"BLASTO_COMMON_OK", b"Run blasto-apps any time"):
                    framed.append(PROMPT)
                if line == checked(b"LXQT") and phase == "installed":
                    framed.append(PROMPT)
                if line == b"BLASTO_COMMON_OK" and phase == "restored" and framed.count(line) == 1:
                    framed.extend((PROMPT, PROMPT))
            wire.data = BytesIO(b"\r\n".join(headers[:insert] + framed + headers[insert:]) + b"\r\n")
        return nullcontext(wire)

    worker = StringIO()
    requests = StringIO("".join(phase + "\n" for phase in PHASES))
    with patch.object(session, "pending", return_value=False), redirect_stdout(messages), \
            patch.object(install.time, "sleep"), patch.object(install, "connect", attach), \
            patch.object(install.secrets, "token_hex", side_effect=lambda size: ("d" if size == 24 else "c") * (2*size)):
        try:
            install.drive(GUEST, requests, worker, desktop=True, type_keys=keys.append)
        finally:
            assert not messages.getvalue() and PASS.decode() not in worker.getvalue()
            if n in (1, 2, 3, 4, 5, 6, 7, 20, 62, 63):
                assert not keys
            if n == 8:
                assert keys == [b"blasto"]
            if n in (2, 3, 4, 20, 62, 63):
                assert b"yes" not in guests[-1].sent.getvalue().splitlines()
    assert keys == [b"blasto", PASS] * 3 and len(guests) == 5
    assert worker.getvalue().splitlines() == ["verified install", "desktop installed", "desktop unchanged",
                                             "verified recover", "desktop restored"]
    logs = [g.sent.getvalue() for g in guests]
    assert [log.count(b"firefox('") for log in logs] == [0, 1, 0, 0, 1]
    assert [log.count(b"blasto-apps --cli") for log in logs] == [0, 2, 0, 0, 0]
    assert logs[1].count(b"\n3\n\n2\n") == 2 and logs[1].count(b"\nyes\n") == 1
    for i in (1, 2, 4):
        assert b"grep -Fq \"Password:\" /dev/vcs1" in logs[i] and b"lxqt-panel" in logs[i]
        assert b"firefox-esr.desktop" in logs[i] and logs[i].splitlines().count(PASS) == 2
        subprocess.run(["bash", "-n"], input=b"\n".join(line for line in logs[i].splitlines()
                                                        if line not in (b"blasto", PASS)), timeout=8, check=True)


def keyboard(n):
    name, identity, disk = GUEST, ID, DISK
    data = {21: b"blasto", 23: b"", 24: PASS[1:], 25: PASS + b"0", 26: b"x" * 48, 27: b"blasto\n",
            28: b"root", 29: b"BLASTO", 30: b"-" * 48}.get(n, PASS)
    if n == 31:
        name += "x"
    if n == 32:
        identity = ID[:-1]
    if n == 33:
        identity = "00000000-0000-0000-0000-000000000000"
    if n == 34:
        disk += "/other"
    calls = []

    def runner(args, **kw):
        calls.append(1)
        assert args == ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(session.SCRIPT),
                        "-GuestName", GUEST, "-GuestId", ID, "-Folder", DISK]
        assert PASS.decode() not in args and kw["input"] == data + b"\n"
        assert kw["stdout"] == kw["stderr"] == subprocess.DEVNULL and kw["timeout"] == 55
        assert "shell" not in kw
        if n == 36:
            raise subprocess.TimeoutExpired("mock", 55)
        if n == 37:
            raise FileNotFoundError()
        return SimpleNamespace(returncode=int(n == 35))

    with patch.object(session.subprocess, "run", runner):
        try:
            session.keyboard(name, identity, disk, data)
        finally:
            assert len(calls) == int(n in (21, 22, 35, 36, 37))


def results(n):
    lines = []
    for i in range(2):
        for phase in PHASES:
            if phase in session.PHASES:
                lines.append(live.OWNER)
            lines.append(f"Verified Desktop {phase} and guest shutdown in 300 ms.".encode())
        lines.extend((live.DISK, *live.DESKTOP_RESULTS[2:], live.CLEAN[i]))
    if 39 <= n <= 44:
        lines.pop((1, 3, 6, 13, 15, 18)[n - 39])
    if n == 45:
        lines.insert(2, live.OWNER)
    if n == 46:
        lines[0], lines[1] = lines[1], lines[0]
    if n == 47:
        lines[2] = lines[2].replace(b"Desktop", b"Core")
    if n == 48:
        lines = lines[:12]
    if n == 49:
        lines[1] += b"extra"
    text = StringIO()
    with redirect_stdout(text):
        try:
            live.replies([*lines, b"private transcript"], live.SETUP if n == 50 else live.SESSION)
        finally:
            assert "private transcript" not in text.getvalue()


def bounds(n):
    if n == 51:
        host.lifecycle(65)
    elif n == 52:
        host.workflow()
        script = session.SCRIPT.read_text()
        assert all(piece in script for piece in
                   ("BLASTO_WINDOWS_CHECK -cne 'desktop-session'", "Get-VM -Id $GuestId", "IsInputRedirected",
                    "Get-VMNetworkAdapter -VM $vm", "Get-VMDvdDrive -VM $vm", "$disks.Count -ne 1",
                    "$disks[0].Path -ne $expected", "$vm.Name -cne $GuestName", "Msvm_Keyboard",
                    "SystemName='$GuestId'", "-MethodName 'TypeKey'"))
        assert not any(word in script.lower() for word in ("write-output", "write-host", "clipboard", "sendkeys"))
    elif n == 53:
        assert live.Boot(Path("test"), live.selection(LOCAL)).iso.name == "blasto-desktop-amd64.iso"
    elif n == 54:
        console.allowed(LOCAL)
    elif n == 55:
        env = dict(ENV, GITHUB_JOB="recipient", BLASTO_TRIAL=live.SESSION)
        del env["BLASTO_WINDOWS_CHECK"]
        ex.context(env, "Windows", "open")
    elif n == 56:
        install.trial(None, "install", PASS, None, type_keys=lambda _: None)
    elif n in (57, 58):
        session.verify(None, "recover" if n == 57 else "installed", PASS if n == 57 else b"", None)
    elif n == 59:
        session.Guide(SimpleNamespace(expect=None)).send(b"blasto-apps --cli other")
    elif n == 60:
        session.open_page(SimpleNamespace(nonce=b"bad"))
    elif n == 61:
        live.selection(dict(LOCAL, BLASTO_TRIAL="core-live"))
    else:
        raise AssertionError("Unknown Desktop owner case")


def measure(scenario):
    try:
        if scenario <= 20 or scenario in (62, 63):
            lifecycle(scenario)
        elif scenario <= 37:
            keyboard(scenario)
        elif scenario <= 50:
            results(scenario)
        else:
            bounds(scenario)
    except ValueError:
        return 0
    return 1


def shortcut(n):
    # Keep valid replies after each conflict so scanning ahead would give
    # a false pass. Never launch a browser or use a real account here.
    lines = steps("installed")
    lines = lines[:lines.index(checked(b"SHORTCUT")) + 1]
    reply = checked(b"SHORTCUT")
    wrong = b"HV_ABSENT_" + b"0" * 32
    stale = checked(b"TTYNAME")
    first, second = checked(b"ABSENT"), checked(b"CANCELLED")
    faults = {
        3: (0, PROMPT, "ABSENT-reply-order"),
        4: (0, wrong, "ABSENT-reply-order"),
        5: (0, first, "ABSENT-prompt-order"),
        6: (1, PROMPT, "decline-start-order"),
        7: (3, stale, "decline-activity-order"),
        8: (4, b"> ", "decline-apps-order"),
        9: (6, PROMPT, "decline-shortcut-order"),
        10: (7, stale, "decline-confirm-order"),
        11: (8, PROMPT, "decline-exit-order"),
        12: (9, b"HV_CANCELLED_stale\rincorrect", "CANCELLED-reply-order"),
        13: (9, second, "CANCELLED-prompt-order"),
        14: (16, stale, "apply-confirm-order"),
        15: (15, b"  9. Firefox ESR", "apply-shortcut"),
        16: (17, PROMPT, "apply-success-order"),
        17: (18, stale, "apply-exit-order"),
        18: (18, stale, "apps-prompt-order"),
        19: (19, wrong, "SHORTCUT-reply-order"),
        20: (19, reply, "SHORTCUT-prompt-order"),
    }
    framed = []
    for index, line in enumerate(lines):
        if n in faults and index == faults[n][0]:
            extra = faults[n][1]
            if n in (5, 13, 18, 20):
                framed.extend((line, extra))
            else:
                framed.extend((extra, line))
        else:
            framed.append(line)
        if line in (first, second, reply, b"Run blasto-apps any time"):
            framed.append(PROMPT)
    raw = b"\r\n".join(framed)
    if n == 21:
        raw = raw[:raw.index(reply) + len(reply) - 1]
    chunk = {0: 4096, 2: 7}.get(n, 1)
    sent, inbox, progress = BytesIO(), BytesIO(raw), StringIO()
    wire = SimpleNamespace(write=sent.write, flush=sent.flush, read=lambda size: inbox.read(min(size, chunk)))
    guest = install.InstallConsole(install.SerialPort(wire, "installed", progress), TOKEN)
    guest.desktop = True
    pauses = []
    with patch.object(install.time, "sleep", pauses.append):
        try:
            session.shortcut(guest, "installed")
        except ValueError:
            reason = faults[n][2] if n in faults else "SHORTCUT-reply"
            assert install.failure_hint(progress.getvalue().encode()) == "Last installation step installed " + reason
            if n <= 15:
                assert b"yes" not in sent.getvalue().splitlines()
            if n <= 5:
                assert b"blasto-apps" not in sent.getvalue()
            raise
        finally:
            assert all(line in install.SIGNALS for line in progress.getvalue().encode().splitlines())
            assert pauses == [0.010, 0.090] * len(sent.getvalue())
    assert not guest.buffer and not inbox.read()
    assert sent.getvalue().count(b"\n3\n\n2\n") == 2 and sent.getvalue().count(b"\nyes\n") == 1
    assert sent.getvalue().count(b"blasto-apps --cli") == 2
    assert install.failure_hint(progress.getvalue().encode()) == "Last installation step installed SHORTCUT-prompt"


def measure_shortcut(scenario):
    try:
        shortcut(scenario)
    except ValueError:
        return 0
    return 1
