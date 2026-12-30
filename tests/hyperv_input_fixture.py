"""Measure the input probe with simulated short reads and synthetic user events."""
import io
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as hv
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
    prefix = b"".join(line + b"\r\n" + prompt + b"\r\n" for line in chunks)
    wire.inbox = io.BytesIO(prefix + b"\r\n".join([*rows[:-1], prompt, rows[-1], prompt]))
    status = io.StringIO()
    guest = inputs.InputConsole(wire, TOKEN, status)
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
        ("login", "PARTA", "PARTB", "PARTC", "PARTD", "PARTE", "SOURCE", "window", "pointer",
         "click", "typing", "key1", "key2", "key3", "key4", "key5", "key6", "return", "prompt", "INPUT", "done")]


def transfer(case):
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
        body[2] += b"QUJD"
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
