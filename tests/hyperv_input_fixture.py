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
    wire.inbox = io.BytesIO(b"ready\r\n" + b"\r\n".join([*rows[:-1], b"blasto@blasto:~$ ", rows[-1], b"blasto@blasto:~$ "]))
    guest = hv.Console(wire, TOKEN)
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
        if case in (19, 32, 33):
            assert not calls, "Do not send input without a valid pointer target"
    ex.require(calls == [["click", "512", "384"], ["type"]], "Click the entry before typing")
    first, source = wire.sent.split(b"\n", 1)
    program, tail = source.split(b"\nHVINPUT\n")
    ex.require(b"python3 -I -" in first and b"entry.connect" in program and
               b"lsblk" in tail and TOKEN in tail, "Guest UI and final response")
    compile(program, "input-window", "exec")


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
    if not 0 <= scenario <= 40:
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
        else:
            portable_worker()
    except (ValueError, subprocess.CalledProcessError):
        return 0
    return 1
