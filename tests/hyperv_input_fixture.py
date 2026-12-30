"""Measure the input probe with simulated short reads and synthetic user events."""
import base64
import io
import re
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as hv
import hyperv_desktop as desktop
import hyperv_exchange as ex
import hyperv_input as inputs
from hyperv_console_fixture import Serial, TOKEN
from hyperv_local_fixture import workflow
from hyperv_local_live_fixture import ENV

ID = "17deb337-53c4-4251-917e-621b33dbb314"
VM = "blasto-core-" + "a" * 32


def command(case):
    env = dict(ENV, BLASTO_WINDOWS_CHECK="desktop-input", BLASTO_LOCAL_FOLDER="blasto-local-test_126")
    args = ["probe", VM, ID]
    if case == 1:
        args.pop()
    elif case == 2:
        args[1] += "-other"
    elif case == 3:
        args[-1] = "00000000-0000-0000-0000-000000000000"
    elif case == 4:
        args[-1] = "{" + ID + "}"
    elif case == 5:
        args[-1] = ID.replace("-", "")
    elif case == 6:
        args[-1] = ID + " other"
    elif case == 7:
        env["BLASTO_WINDOWS_CHECK"] = "core-live"
    elif case == 8:
        env["GITHUB_JOB"] = "sender"
    elif case == 9:
        args[0] = "click"
    with patch.object(hv, "os", SimpleNamespace(environ=env, name="nt")), patch("builtins.print"), \
            patch.object(subprocess, "run") as start:
        hv.run(args)
    start.assert_called_once()
    ex.require(start.call_args.args[0][-3:] == ["worker", VM, ID] and
               start.call_args.kwargs["timeout"] == 540, "Fixed input worker")


def copies(label, data, prompt):
    rows = []
    for i in range(0, len(data), 128):
        reply = b"HV_%s%d0_%s:" % (label, i // 128, TOKEN) + data[i:i + 128]
        rows.extend((reply, prompt))
    return rows


def with_copies(rows, labels, source, size, prompt):
    result = []
    data = base64.b64encode(source)
    for offset in range(0, len(data), size):
        label = labels[offset // size]
        result.extend(copies(label, data[offset:offset + size], prompt))
        result.extend(rows[:2])
        rows = rows[2:]
    return result + rows


def events(case):
    wire = Serial(28)
    rows = [b"BLASTO_POINTER 1024 768 512 384", b"BLASTO_USB_CLICK",
            *(b"BLASTO_USB_KEY %d" % i for i in range(1, 7)), b"BLASTO_INPUT_OK", b"HV_INPUT_" + TOKEN]
    if 19 <= case <= 28:
        del rows[case - 19]
    elif case == 29:
        rows.insert(4, rows[3])
    elif case == 30:
        rows[2], rows[3] = rows[3], rows[2]
    elif case == 31:
        rows[1] = b"BLASTO_USB_KEY 1"
    elif case == 32:
        rows[0] += b" 1"
    elif case == 33:
        rows[0] = b"BLASTO_POINTER 1024 768 1000 384"
    elif case == 34:
        rows[7] = b"HV_FAILURE"
    elif case == 35:
        rows[8] = b"prefix BLASTO_INPUT_OK"
    elif case == 36:
        rows[9] = b"HV_INPUT_" + b"0" * 32
    prompt = b"blasto@blasto:~$ "
    chunks = [b"HV_" + label + b"_" + TOKEN for label in (*inputs.BLOCKS[:5], b"SOURCE")]
    if 42 <= case <= 47:
        del chunks[case-42]
    if case == 48:
        chunks[1] = chunks[0]
    if case == 49:
        chunks[-1] = b"HV_SOURCE_" + b"0" * 32
    if case == 50:
        chunks[3] = b"HV_FAILURE"
    chunks = [item for line in chunks for item in (line, prompt)]
    blocks = with_copies(chunks, inputs.BLOCKS, inputs.program(), 640, prompt)
    prefix = b"\r\n".join(blocks) + b"\r\n"
    wire.inbox = io.BytesIO(prefix + b"\r\n".join([*rows[:-1], prompt, rows[-1], prompt]))
    status = io.StringIO()
    guest = inputs.InputConsole(wire, TOKEN, status, slot_wait=lambda seconds: None)
    calls = []

    def invoke(argv, **kwargs):
        action = argv[8]
        ex.require(argv[:5] == ["pwsh", "-NoLogo", "-NonInteractive", "-NoProfile", "-File"] and
                   Path(argv[5]) == Path(__file__).resolve().parent / "windows/hyperv-input.ps1" and
                   argv[6:8] == [VM, ID] and kwargs["timeout"] == 24 and kwargs["check"] and
                   all(kwargs[k] == subprocess.DEVNULL for k in ("stdin", "stdout", "stderr")),
                   "Bound the local call")
        calls.append(argv[8:])
        if case == (37 if action == "click" else 38):
            raise subprocess.CalledProcessError(1, ["pwsh"])

    try:
        with patch.object(subprocess, "run", side_effect=invoke):
            inputs.check(guest, VM, ID)
    finally:
        if case in (20, 31, 37):
            assert calls == [["click", "512", "384"]], "Do not type after a failed click"
        if case in (19, 32, 33) or 42 <= case <= 50:
            assert not calls, "Do not send input without a valid pointer target"
    ex.require(calls == [["click", "512", "384"], ["type"]], "Click the entry before typing")
    assert b"python3 -Iu -" in wire.sent and b"sha256sum" in wire.sent and b"lsblk" in wire.sent
    assert TOKEN in wire.sent and all(len(line) <= 2048 for line in wire.sent.splitlines())
    assert status.getvalue().splitlines() == ["BLASTO_INPUT_STEP " + step for step in
        ("login", "PARTA-copy", "PARTA", "PARTB-copy", "PARTB", "PARTC-copy", "PARTC",
         "PARTD-copy", "PARTD", "PARTE-copy", "PARTE", "SOURCE", "window", "pointer",
         "click", "typing", "key1", "key2", "key3", "key4", "key5", "key6", "return", "prompt", "INPUT", "done")]


def transfer(case, *, invalid=False):
    """Exercise the real command in Bash without launching any program from the wire."""
    commands = []
    launch = []
    console = SimpleNamespace(check=lambda label, data: commands.append((label, data)), send=launch.append)
    if case in (55, 56):
        with patch.object(inputs, "program", return_value=b"" if case == 55 else b"x"*3841):
            try:
                inputs.window(console)
            finally:
                assert not commands and not launch
        return
    inputs.window(console)
    assert [tag for tag, data in commands] == [*inputs.BLOCKS[:5], b"SOURCE"]
    assert all(0 < len(data) < 900 and b"\n" not in data for tag, data in commands)
    assert len(launch) == 1 and b"| timeout 100 python3 -Iu -" in launch[0]
    body = [item[1] for item in commands]
    if case == 52:
        body[1] = body[1][:-1]
    elif case == 53:
        body[2], body[3] = body[3], body[2]
    elif case == 54:
        body[2] += b"!" if invalid else b"QUJD"
    command = b" && ".join(body) + b" && " + launch[0].split(b" | timeout")[0]
    result = subprocess.run(["bash", "--norc", "-c", command], env={"PATH": "/usr/bin:/bin", "blasto_gtk": "old"},
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    if result.returncode:
        assert not result.stdout
        raise ValueError("Source check refused input")
    assert result.stdout == inputs.program()
    compile(result.stdout, "desktop-entry", "exec")


def hints(case):
    if case == 57:
        for step in inputs.PROGRESS:
            status = io.StringIO()
            inputs.notice(status, step)
            assert inputs.failure_hint(status.getvalue().encode("ascii")) == "Last virtual input step " + step
    elif case == 58:
        inputs.notice(io.StringIO(), "unknown\nBLASTO_INPUT_STEP login")
    elif case == 59:
        data = b"BLASTO_INPUT_STEP click\r\nBLASTO_INPUT_STEP typing\r\nprivate message\r\n"
        assert inputs.failure_hint(data) == "Last virtual input step typing"
    elif case == 60:
        assert inputs.failure_hint(b"") == "No virtual input step received"
    elif case == 61:
        data = b"BLASTO_INPUT_STEP click suffix\nother BLASTO_INPUT_STEP click\nBLASTO_INPUT_STEP \xff"
        assert inputs.failure_hint(data) == "No virtual input step received"
    else:
        from contextlib import redirect_stdout
        import hyperv_local_live as live
        result = subprocess.CompletedProcess([], 1, b"private output\n", b"private\nBLASTO_INPUT_STEP prompt\n")
        output = io.StringIO()
        with patch.object(live.subprocess, "run", return_value=result), redirect_stdout(output):
            try:
                live.power(Path("temporary"), live.INPUT if case == 62 else live.DESKTOP)
            except ValueError:
                assert output.getvalue() == ("Last virtual input step prompt\n" if case == 62 else "")
                return
        raise AssertionError("Do not accept incomplete results")


def host():
    workflow()
    scripts = Path(__file__).resolve().parent / "windows"
    script = (scripts / "hyperv-input.ps1").read_text()
    offset = 0
    for marker in ("RUNNER_ENVIRONMENT -cne 'github-hosted'", "GITHUB_JOB -cne 'probe'",
                   "BLASTO_WINDOWS_CHECK -cne 'desktop-input'", "Get-VM -Id $GuestId", "$vm.Name -cne $GuestName",
                   "Get-VMNetworkAdapter -VM $vm", "Get-VMHardDiskDrive -VM $vm", "$dvd[0].Path -ne $iso",
                   "Msvm_SyntheticMouse", "Msvm_Keyboard", "SystemName='$GuestId'", "$devices.Count -ne 1",
                   "$devices[0].SystemName -ne $GuestId.ToString()", "Invoke-CimMethod -InputObject $devices[0]",
                   "$reply.ReturnValue -ne 0", "SetAbsolutePosition", "isDown=$true", "finally {",
                   "isDown=$false", "66, 76, 65, 83, 84, 79, 13", "'TypeKey'"):
        offset = script.index(marker, offset) + len(marker)
    live = (scripts / "hyperv-live.ps1").read_text()
    ex.require("python -IB $console probe $name $created.Id" in live and
               not any(s in script.lower() for s in ("-computername", "-cimsession", "sendkeys",
                                                        "user32", "get-clipboard", "set-clipboard")), "Local device methods")


def portable_worker():
    # Start clean so the fixture's own imports cannot hide a guest-only dependency.
    script = """import sys
sys.path.insert(0, sys.argv[1])
sys.modules.update(grp=None, pwd=None, gi=None)
from hyperv_input_fixture import events
events(18)
"""
    subprocess.run([sys.executable, "-IBS", "-c", script, str(Path(__file__).resolve().parent)],
                   stdin=subprocess.DEVNULL, timeout=20, check=True)


def measure(scenario):
    if not 0 <= scenario <= 63:
        raise AssertionError("Unknown Hyper-V input case")
    try:
        if scenario < 10:
            command(scenario)
        elif scenario < 18:
            inputs.target(*((640, 400, 220, 100), (4096, 2160, 2148, 1180),
                            (639, 400, 320, 200), (640, 399, 320, 200), (4097, 400, 2048, 200),
                            (640, 2161, 320, 1080), (1024, 768, 613, 384), (1024, 768, 512, 283))[scenario - 10])
        elif scenario < 39:
            events(scenario)
        elif scenario == 39:
            host()
        elif scenario == 40:
            portable_worker()
        elif scenario < 51:
            events(scenario)
        elif scenario < 57:
            transfer(scenario)
        else:
            hints(scenario)
    except (ValueError, subprocess.CalledProcessError):
        return 0
    return 1


LOGIN = ["login", "settle", "mute-send", "mute-read", "mute-prompt", "term-send", "term-read",
         "term-prompt", "SILENT", "silent-read", "silent-prompt"]
COMMANDS = [
    b"stty -echo && printf '\\nHV_%s\\n' MUTED",
    b"export TERM=dumb && printf '\\nHV_%s\\n' PLAIN",
    b"printf '\\nHV_SILENT_%s\\n' " + TOKEN,
]


def login_trial(case):
    if case == 30:
        for label in LOGIN:
            stream = io.StringIO()
            inputs.notice(stream, label)
            stream.write("private detail\nBLASTO_INPUT_STEP unknown\n")
            assert inputs.failure_hint(stream.getvalue().encode()) == "Last virtual input step " + label
        return
    if case == 31:
        port = Serial(28)
        hv.Console(port, TOKEN).ready()
        assert port.sent.startswith(b"if stty -echo && export TERM=dumb; then ")
        return

    prompt = (b"\x1b[?2004h" if case == 1 else b"") + b"blasto@desktop:~$ "
    rows = [b"BLASTO_CONSOLE_READY", prompt, b"HV_MUTED", prompt, b"HV_PLAIN", prompt, b"HV_SILENT_" + TOKEN, prompt]
    if 6 <= case <= 13:
        rows.pop(case - 6)
    elif case in (14, 15, 16, 17, 18, 23, 24):
        index, value = {
            14: (6, b"HV_SILENT_" + b"a" * 32), 15: (2, b"xHV_MUTED"), 16: (4, b"HV_PLAIN extra"),
            17: (2, COMMANDS[0]), 18: (6, rows[6] + b"x"), 23: (6, rows[6][:-1]), 24: (4, rows[2])
        }[case]
        rows[index] = value
    elif case == 19:
        rows[2], rows[4] = rows[4], rows[2]
    elif 20 <= case <= 22:
        rows.insert(2 * (case - 19), prompt)
    elif 25 <= case <= 27:
        rows.insert(2, (b"HV_FAILURE", b"Kernel panic", b"UEFI Interactive Shell")[case - 25])
    elif case == 32:
        rows = rows[:2]
    elif case == 33:
        rows.insert(7, b"HV_FAILURE")
    elif 35 <= case <= 37:
        pos = 2 + 2 * (case - 35)
        rows.insert(pos, rows[pos])
    elif case == 4:
        rows[1] += COMMANDS[0]

    class Channel(Serial):
        def read(self, size):
            return super().read(1 if case == 3 else size)

    port = Channel(38 if case == 28 else 28)
    status = io.StringIO()
    session = inputs.InputConsole(port, TOKEN, status)
    port.inbox = io.BytesIO((b"\n" if case == 2 else b"\r\n").join(rows) + b"\r\n")
    with patch.object(inputs.time, "sleep") as delay:
        if case == 29:
            try:
                session.check(b"SILENT", b"other")
            finally:
                assert not port.sent
            return
        try:
            session.ready()
        finally:
            if case in (20, 21, 22, 32):
                assert port.sent.splitlines() == COMMANDS[:1 if case == 32 else case - 19]
        delay.assert_called_once_with(5)
    assert port.sent.splitlines() == COMMANDS and max(map(len, COMMANDS)) <= 64
    assert status.getvalue().splitlines() == ["BLASTO_INPUT_STEP " + step for step in LOGIN]
    if case == 5:
        assert inputs.failure_hint((status.getvalue() + "private\n").encode()) == "Last virtual input step silent-prompt"
    if case == 34:
        subprocess.run(["bash", "-n"], input=port.sent, check=True, timeout=5)


def login_measure(scenario):
    try:
        login_trial(scenario)
    except ValueError:
        return 0
    return 1


VM_LABELS = (b"VMA", b"VMB", b"VMC", b"VMD", b"VMSOURCE", b"WINDOW")


def window_trial(case):
    prompt = (b"\x1b[?2004h" if case == 3 else b"") + b"blasto@desktop:~$ "
    rows = [line for label in VM_LABELS for line in (b"HV_" + label + b"_" + TOKEN, prompt)]
    if 4 <= case <= 15:
        rows.pop(case - 4)
    elif case == 16:
        rows[10] = b"HV_WINDOW_" + b"0" * 32
    elif case == 17:
        rows.insert(10, prompt)
    elif case == 18:
        rows.insert(10, rows[8])
    elif case == 19:
        rows[10] = rows[10][:-1]
    elif case in (20, 21, 40, 41):
        alert = {40: b"Kernel panic", 41: b"UEFI Interactive Shell"}.get(case, b"HV_FAILURE")
        rows.insert(11 if case == 21 else 10, alert)
    elif case == 22:
        rows[2], rows[4] = rows[4], rows[2]
    elif case == 23:
        rows[6] = rows[4]
    elif case == 24:
        rows[8] = b"HV_VMSOURCE_" + b"0" * 32
    elif case == 27:
        rows[10] = b"printf 'HV_%s_%s' WINDOW " + TOKEN

    class Channel(Serial):
        def read(self, size):
            return super().read(1 if case == 2 else size)

    wire = Channel(38 if case == 25 else 28)
    rows = with_copies(rows, VM_LABELS, desktop.WINDOW.encode("ascii"), 384, prompt)
    wire.inbox = io.BytesIO((b"\n" if case == 1 else b"\r\n").join(rows) + b"\r\n")
    if case == 37:
        wire.inbox = io.BytesIO(b"HV_WINDOW_" + TOKEN + b"\r\n" + prompt)
        hv.Console(wire, TOKEN).check(b"WINDOW", desktop.GUI)
        assert desktop.GUI in wire.sent and b"sha256sum" not in wire.sent
        return
    status = io.StringIO()
    guest = inputs.InputConsole(wire, TOKEN, status, slot_wait=lambda seconds: None)
    try:
        guest.check(b"WINDOW", desktop.GUI + (b" " if case == 26 else b""))
    finally:
        if 4 <= case <= 13 or case in (22, 23, 24, 25, 26):
            assert b"python3" not in wire.sent
        if case in (25, 26):
            assert not wire.sent
    lines = wire.sent.splitlines()
    assert len(lines) == 17 and max(map(len, lines)) <= 320 and desktop.GUI not in wire.sent
    assert b"sha256sum" in lines[-2] and b"timeout 120 python3 -I -" in lines[-1]
    assert all(TOKEN in line for line in lines)
    steps = ["login"]
    for part in ("VMA", "VMB", "VMC", "VMD", "VMSOURCE"):
        if part != "VMSOURCE":
            steps.append(part + "-copy")
        steps.extend((part, part + "-read", part + "-prompt"))
    steps.extend(("WINDOW", "vm-read", "vm-prompt"))
    if case == 28:
        for label in steps:
            data = ("BLASTO_INPUT_STEP " + label + "\nprivate\nBLASTO_INPUT_STEP unknown\n").encode()
            assert inputs.failure_hint(data) == "Last virtual input step " + label
    if case == 39:
        assert status.getvalue().splitlines() == ["BLASTO_INPUT_STEP " + step for step in steps]
    if case in (29, 30, 31, 32, 33, 38):
        shell_trial(case, lines)


def shell_trial(case, lines):
    # Run the actual writes, appends and digest check under Bash. Damage
    # individual slots even after an apparent success to exercise the final
    # integrity check independently from the wire reader.
    writes = [i for i, line in enumerate(lines) if line.startswith(b"blasto_p")]
    if case == 30:
        left, right = lines[writes[0]].split(b"=", 1)
        lines[writes[0]] = left + b"=" + right[1:]
    if case == 31:
        a, b = writes[1], writes[2]
        first, rest = lines[a].split(b"; printf", 1)
        other, trailer = lines[b].split(b"; printf", 1)
        lines[a] = first.split(b"=", 1)[0] + b"=" + other.split(b"=", 1)[1] + b"; printf" + rest
        lines[b] = other.split(b"=", 1)[0] + b"=" + first.split(b"=", 1)[1] + b"; printf" + trailer
    if case in (32, 33):
        last = writes[-1]
        lines[last] = lines[last].replace(b"; printf", (b"QUJD" if case == 32 else b"!") + b"; printf", 1)
    assert all(line.endswith(b" FAILURE; fi") for i, line in enumerate(lines) if i not in writes)
    source = b"\n".join(line.replace(b" FAILURE; fi", b" FAILURE; exit 1; fi") for line in lines)
    actual = source.replace(b"timeout 120 python3 -I -", b"false" if case == 38 else b"cat")
    assert actual != source
    r = subprocess.run(["bash", "--norc"], input=actual, env={"PATH": "/usr/bin:/bin", "blasto_gtk": "old"},
                       capture_output=True, timeout=10)
    replies = [b"\nHV_" + label + b"_" + TOKEN + b"\n" for label in VM_LABELS]
    echoes = re.findall(rb"\nHV_VM[A-D][0-2]0_[a-f0-9]{32}:[^\n]*\n", r.stdout)
    assert len(echoes) == len(writes)
    output = r.stdout
    for echoed in echoes:
        output = output.replace(echoed, b"", 1)
    if case == 38:
        assert r.returncode == 1 and output == b"".join(replies[:-1]) + b"\nHV_FAILURE\n"
        return
    if r.returncode:
        assert r.returncode == 1 and output == b"".join(replies[:4]) + b"\nHV_FAILURE\n"
        raise ValueError("Digest refused the transmitted program")
    assert output == b"".join(replies[:-1]) + desktop.WINDOW.encode("ascii") + replies[-1]


def window_measure(scenario):
    try:
        if scenario == 42:
            transfer(54, invalid=True)
        elif 34 <= scenario <= 36:
            calls = []
            stub = SimpleNamespace(check=lambda label, data: calls.append(label))
            source = b"x" * (0, 1152, 1153)[scenario - 34]
            try:
                inputs.transfer(stub, source, inputs.VM_PARTS, 384, b"VMSOURCE")
            finally:
                if scenario != 35:
                    assert not calls
            assert calls == list(VM_LABELS[:-1])
        else:
            window_trial(scenario)
    except ValueError:
        return 0
    return 1
