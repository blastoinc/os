"""Check the five Desktop phases with short reads, host assertions and no disk I/O."""
from contextlib import nullcontext
import hashlib
import inspect
import io
import random
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import call, patch

import hyperv_exchange as ex
from hyperv_local_fixture import workflow
from hyperv_local_live_fixture import ENV
import hyperv_local_live as live
import hyperv_console as console
import hyperv_install as setup
from hyperv_install_fixture import DISK, GUEST, PASS, PHASES, POINT, PROMPT, TOKEN, Wire
import hyperv_setup as gui

ANSWER = b"INSTALL sda 1324cdef"


def checked(tag):
    return b"HV_" + tag + b"_" + TOKEN


class SetupWire(Wire):
    """The next printable byte must wait for the previous key's echo."""

    def __init__(self, phase="install"):
        super().__init__(phase, 0)
        self.pending = b""
        self.line = bytearray()
        self.visible = False
        self.typed = []

    def read(self, count):
        if self.pending:
            assert count == 1
            key, self.pending = self.pending, b""
            return key
        # Never deliver a later canned reply past the current prompt.
        return self.data.read(1)

    def write(self, data):
        assert len(data) == 1 and not self.pending
        if data == b"\n":
            if self.visible:
                self.typed.append(bytes(self.line))
                if any(label + TOKEN in self.line for label in
                       (b" PRIVATE ", b" REPRIVATE ", b" CANCELQUIET ", b" CONFIRMQUIET ", b" DISKQUIET ")):
                    self.visible = False
            elif b"stty icanon echo" in self.line:
                self.visible = True
            self.line.clear()
        else:
            self.line.extend(data)
            if self.visible:
                self.pending = data
        return super().write(data)


def transcript(phase, case):
    wire = SetupWire(phase) if phase in ("install", "recover") else Wire(phase, 0)
    lines = [v for v in wire.data.getvalue().splitlines() if v != PROMPT]
    if phase in ("install", "recover"):
        lines.insert(lines.index(checked(b"LIVE")) + 1, checked(b"SESSION"))
    else:
        lines.insert(lines.index(checked(b"SYNC")), checked(b"DESKTOP"))
    if phase == "install":
        prompt = b"HV_GUI_TARGET " + ANSWER
        start = lines.index(checked(b"BLANK")) + 1
        lines[start:] = [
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
        upload = [checked(label) for label, _ in gui.blocks(gui.program())]
        first = upload + [checked(b"GUICOPY"), checked(b"GUIHASH")]
        second = checked(b"GUIRECHECK")
        if 51 <= case <= 55:
            index = (0, len(upload)//2, len(upload)-1, -2, -1)[case - 51]
            first[index] = b"HV_FAILURE"
        if case == 56:
            second = b"HV_FAILURE"
        if case == 57:
            first[-1] = checked(b"GUIHASH").replace(TOKEN, b"1" * len(TOKEN))
        if case == 58:
            second = checked(b"GUIHASH")
        if case == 59:
            first[-1] = checked(b"GUIHASH")[:-1]
        lines[start + 5:start + 5] = [second, checked(b"REPRIVATE")]
        lines.insert(start + 3, checked(b"REKEYS"))
        lines[start:start] = first + [checked(b"PRIVATE")]
        lines.insert(start - 2, checked(b"KEYS"))
    if phase in ("installed", "unchanged", "restored") and case == PHASES.index(phase) + 22:
        lines.remove(checked(b"DESKTOP"))
    if phase == "recover":
        offers = [i for i, line in enumerate(lines) if line.startswith(b"Type the following phrase to restore.")]
        assert len(offers) == 2
        scan = lines.index(b"Offline disk /dev/sda | " + DISK)
        batches = ((b"WAITDISK", b"HOLDKEY", b"CANCELQUIET"),
                   (b"CONFIRMKEYS", b"WAITAGAIN", b"VERIFYKEY", b"CONFIRMQUIET"))
        for i, labels in reversed(list(zip(offers, batches))):
            lines[i:i] = [*map(checked, labels), b"Offline disk /dev/sda | " + DISK, POINT + b"  6.12.0"]
        lines.insert(scan, checked(b"CANCELKEYS"))
    if case == 25 and phase == "recover":
        lines.remove(checked(b"SESSION"))
    if case == 27 and phase == "recover":
        lines.remove(checked(b"LIVE"))
    pos = lines.index(checked(b"SILENT"))
    lines[pos:pos] = [b"HV_MUTED", PROMPT, b"HV_PLAIN", PROMPT]
    framed = []
    arms = {checked(key): b"HV_" + value for key, value in (
        (b"KEYS", b"ARMGUI"), (b"REKEYS", b"ARMRETRY"),
        (b"CANCELKEYS", b"ARMCANCEL"), (b"CONFIRMKEYS", b"ARMCONFIRM"))}
    for line in lines:
        if line in arms:
            framed.extend((arms[line], PROMPT))
        framed.append(line)
        if (line.startswith(b"HV_") and line.endswith(b"_" + TOKEN) or
                line == b"HV_GUI_CANCELLED" or
                (line.startswith(POINT + b"  ") and checked(b"HOLDKEY") not in framed) or
                line == b"Cancelled. No changes made."):
            framed.append(PROMPT)
        if line == checked(b"CANCELKEYS"):
            framed.append(checked(b"ROWS"))
        if line in (checked(b"BLANK"), checked(b"NOCHANGE")):
            tag = b"BEFOREIO" if line == checked(b"BLANK") else b"AFTERIO"
            counters = b" 5 0 44 7 0 0 0 0 0 9 2 0 0 0 0 0 0"
            digest = hashlib.sha256(counters + b"\n").hexdigest().encode("ascii")
            framed.extend((b" ".join((checked(tag), digest, counters)), PROMPT))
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
            if 51 <= case <= 59:
                assert len(guests) == 1
                sent = guests[0].sent.getvalue().splitlines()
                assert sent.count(PASS) == int(case in (56, 58)) and ANSWER not in sent
            if case in (25, 27):
                assert len(guests) == 4 and b"RESTORE " not in guests[-1].sent.getvalue()
    ex.require(results.getvalue() == "".join("verified " + p + "\n" for p in PHASES), "Incomplete sequence")
    records = [guest.sent.getvalue() for guest in guests]
    commands = [record.splitlines() for record in records]
    assert len(records) == 5 and all(b"25769803776" in s and b"hv_storvsc" in s for s in records)
    assert all(b"4096 MiB" not in s for s in records)
    assert [v.count(PASS) for v in commands] == [2, 2, 2, 0, 2]
    assert not guests[0].visible and not guests[0].pending
    for label in (b" KEYS ", b" PRIVATE ", b" REKEYS ", b" REPRIVATE "):
        assert sum(label + TOKEN in s for s in guests[0].typed) == 1
    assert all(s not in (PASS, ANSWER, b"cancel") and PASS not in s for s in guests[0].typed)
    assert commands[0].count(b"cancel") == commands[0].count(ANSWER) == 1
    assert commands[0].index(b"cancel") < commands[0].index(ANSWER)
    start = b'python3 -I - <<<"$blasto_setup"'
    second = start + b" && sync && printf '\\nHV_%s_%s\\n' SYNC " + TOKEN + setup.FAIL
    assert commands[0].count(start + setup.FAIL) == commands[0].count(second) == 1
    assert commands[0].index(b"cancel") < commands[0].index(second)
    assert commands[0][-1] == ANSWER
    for phase, text in zip(PHASES, records):
        if phase in ("install", "recover"):
            assert b"xrandr --current" in text and b"lxqt-panel" in text
        else:
            assert b"firefox-esr" in text and b"blasto-apps" in text
    assert b"/usr/bin/blasto-installer" in records[0] and b"/usr/bin/blasto-installer" in gui.program()
    assert records[0].count(b"blasto_zip=") == 1
    assert records[0].count(b'sha256sum <<<"$blasto_setup"') == 2
    assert records[0].count(b'sha256sum <<<"$counts"') == 2
    assert records[0].index(b" BEFOREIO ") < records[0].index(b"blasto_zip=")
    assert records[0].index(b"cancel") < records[0].index(b" AFTERIO ") < records[0].index(b" GUIRECHECK ")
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
            gui.install(wire, (b"", PASS[:-1], b"g" * 48)[case - 35], setup.KEY)
        finally:
            assert not wire.sent.getvalue()
    else:
        workflow()
        scripts = Path(__file__).parent / "windows"
        script = (scripts / "hyperv-install.ps1").read_text() + (scripts / "hyperv-live.ps1").read_text()
        pos = 0
        for marker in ("$edition -ceq 'Desktop') { 24GB } else { 4GB }", "-SizeBytes $size",
                       "$disk.Size -ne $size", "-ControllerNumber 0 -ControllerLocation 0", "Test-VHD",
                       "if ($edition -ceq 'Desktop') { 4GB }", "Test-LinuxInstall $created $Root $Image",
                       "if ($installTest) { 2 } else { 1 }"):
            pos = script.index(marker, pos) + len(marker)


def program_trial(case):
    # Use Bash's real command substitution and here-string behavior. The
    # receiver only prints bytes. Do not run the received installer program.
    received = []

    class Capture:
        def check(self, label, command):
            received.append((label, command))

    gui.verify_program(Capture(), False)
    gui.verify_program(Capture(), True)
    blocks = received[:-3]
    assert [key for key, _ in received[-3:]] == [b"GUICOPY", b"GUIHASH", b"GUIRECHECK"]
    assert all(key.decode() in setup.GUI_UPLOAD for key, _ in received)
    assert 3 <= len(blocks) <= 8
    source = (inspect.getsource(gui.products_skipped) + "\n" + inspect.getsource(gui.guest_setup)
              + "guest_setup()\n").encode("ascii")
    digest = hashlib.sha256(source).hexdigest().encode()
    assert all(digest in command for _, command in received[-2:])
    if case == 50:
        list(gui.blocks(random.Random(0).randbytes(4096)))
        return
    commands = [cmd for _, cmd in received]
    if case == 42:
        commands[1] = commands[1][:-1]
    elif case == 43:
        other = source.replace(b"Runs in the live system.", b"Run in the live system.")
        assert source != other
        commands[:-3] = [value for _, value in gui.blocks(other)]
    elif case == 44:
        commands[-4] = commands[-4][:-12]
    elif case == 45:
        commands[1], commands[2] = commands[2], commands[1]
    elif case == 46:
        commands.insert(2, commands[1])
    elif case in (47, 48):
        pos = case - 49
        commands[pos] = commands[pos].replace(digest, b"0" * 64)
    elif case == 49:
        commands.insert(-1, b"blasto_setup=changed")
    elif case == 60:
        commands = commands[-1:]
    commands = [b"if " + cmd + b"; then :; else exit 1; fi" for cmd in commands]
    commands.append(b'cat <<<"$blasto_setup"')
    with TemporaryDirectory() as tmp:
        p = subprocess.run(["/bin/bash", "-eu", "-c", b"\n".join(commands)],
                           env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, cwd=tmp,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    if p.returncode:
        assert not p.stdout
        raise ValueError("No usable program")
    assert p.stdout == source and not p.stderr


def copy_policy(case):
    wire, progress = Wire("install", 0), io.StringIO()
    port = setup.SerialPort(wire, "install", progress)
    if case == 61:
        with patch.object(setup.time, "sleep") as sleep:
            for label in sorted(setup.GUI_UPLOAD) + ["LIVE", "installer", "password", "SYNC"]:
                port.enter(label)
                sleep.reset_mock()
                assert port.write(b"abc") == 1
                expected = [call(0.010)] + ([call(0.020)] if label in setup.GUI_UPLOAD else [])
                assert sleep.call_args_list == expected
    elif case == 62:
        for label in sorted(setup.GUI_UPLOAD):
            for suffix in ("", "-reply", "-prompt"):
                port.enter(label + suffix)
                assert setup.failure_hint(progress.getvalue().encode()) == "Last installation step install " + label + suffix
    else:
        port.enter("GUIHASH-reply")
        secret = PASS + b" malformed"
        assert setup.failure_hint(progress.getvalue().encode() + b"BLASTO_STEP install " + secret) == \
            "Last installation step install GUIHASH-reply"


def measure(scenario):
    if not 0 <= scenario <= 63:
        raise AssertionError("Unknown graphical installation case")
    try:
        if scenario < 28 or 51 <= scenario <= 59:
            lifecycle(scenario)
        elif 41 <= scenario <= 50 or scenario == 60:
            program_trial(scenario)
        elif scenario >= 61:
            copy_policy(scenario)
        else:
            selection(scenario)
    except ValueError:
        return 0
    return 1
