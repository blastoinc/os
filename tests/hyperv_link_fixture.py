"""Simulate the local link probe. Never use a real network or host VM."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as console
from hyperv_console_fixture import Serial, TOKEN
import hyperv_exchange as exchange
import hyperv_link as link
import hyperv_local_fixture as host
import hyperv_local_live as live
from hyperv_local_live_fixture import ENV

LOCAL = dict(ENV, BLASTO_WINDOWS_CHECK="core-link", BLASTO_LOCAL_FOLDER="blasto-local-link_123")
A, B = "fe80::11", "fe80::22"
FIRST, SECOND = "1" * 32, "2" * 32


def worker(n):
    args = ["probe", "blasto-core-" + FIRST, "blasto-core-" + SECOND]
    env = LOCAL.copy()
    if n == 15:
        args[-1] = args[1]
    if n == 16:
        args[1] += "1"
    if n == 17:
        args.append("third")
    if n == 18:
        args.pop()
    if n == 19:
        args[0] = "dial"
    env.update({
        20: {"BLASTO_WINDOWS_CHECK": "core-live"}, 21: {"BLASTO_WINDOWS_CHECK": "desktop-live"},
        22: {"BLASTO_TRIAL": "core-live"}, 23: {"BLASTO_LOCAL_FOLDER": ""},
        24: {"BLASTO_LOCAL_FOLDER": "../other"}, 25: {"GITHUB_JOB": "recipient"},
        26: {"GITHUB_EVENT_NAME": "push"}, 27: {"GITHUB_REPOSITORY": "other/os"},
        28: {"RUNNER_OS": "Linux"},
    }.get(n, {}))
    with patch.object(link, "os", SimpleNamespace(environ=env, name="nt")), \
            patch.object(subprocess, "run") as child, redirect_stdout(StringIO()) as log:
        try:
            link.run(args)
        finally:
            if n != 14:
                child.assert_not_called()
    child.assert_called_once_with([link.sys.executable, "-IB", str(Path(link.__file__).resolve()), "worker", *args[1:]],
                                  stdin=subprocess.DEVNULL, timeout=900, check=True)
    assert log.getvalue() == link.RESULT + "\n"


def serial(n):
    left, right = Serial(28), Serial(28)
    if n == 63:
        ready = Barrier(2, timeout=5)

        class PairedSerial(Serial):
            def read(self, size):
                if not self.inbox.tell():
                    ready.wait()
                return super().read(size)

        left, right = PairedSerial(28), PairedSerial(28)
    tag = TOKEN.decode()
    a = [f"HV_ADDRESS_{tag} {A}", "HV_LISTEN_" + FIRST, "HV_DONE_" + FIRST,
         "HV_DONE_" + SECOND, "HV_FINAL_" + tag]
    ip = {30: A, 32: "2001:db8::1"}.get(n, B)
    b = [f"HV_ADDRESS_{tag} {ip}", "HV_DONE_" + FIRST, "HV_LISTEN_" + SECOND,
         "HV_DONE_" + SECOND, "HV_FINAL_" + tag]
    if n == 31:
        b[0] = b[0].replace(tag, FIRST)
    if n == 34:
        a[2] = "HV_DONE_" + SECOND
    bad = {33: (a, 1), 35: (a, 2), 36: (b, 1), 37: (b, 2), 38: (b, 3), 39: (a, 3), 40: (b, 4)}
    if n in bad:
        group, index = bad[n]
        group[index] = "HV_FAILURE"
    if n == 41:
        b.clear()
    if n == 42:
        b.insert(0, "Kernel panic")
    copy = [label.decode() for label, _ in link.blocks(link.program())] + ["UNPACK", "DIGEST"]
    for wire, replies in ((left, a), (right, b)):
        probe = b"HV_LIVE_" + TOKEN
        before = b"".join(b"HV_" + k + b"_" + TOKEN + b"\r\nblasto@blasto:~$ \r\n"
                          for k in (b"KIND", b"INSTALLER", b"REPORT", b"CORE", b"AUDIT"))
        assert wire.inbox.getvalue().count(probe) == 1
        wire.inbox = BytesIO(wire.inbox.getvalue().replace(probe, before + probe))
        replies = [f"HV_{label}_{tag}" for label in copy] + replies
        replies = [r if r.startswith("HV_LISTEN_") else r + "\r\nblasto@lab:~$ " for r in replies]
        wire.inbox = BytesIO(wire.inbox.getvalue() + ("\r\n".join(replies) + "\r\n").encode())
    status = StringIO()
    with patch.object(link.secrets, "token_hex", side_effect=[FIRST, SECOND]):
        try:
            link.verify(link.LinkConsole(left, TOKEN, "left", status), link.LinkConsole(right, TOKEN, "right", status))
        finally:
            assert all(line.encode() in link.NOTES for line in status.getvalue().splitlines())
            if n in (30, 31, 32, 41, 42):
                assert all(b"'listen'" not in w.sent and b"'dial'" not in w.sent for w in (left, right))
    for wire, own, peer, verbs in ((left, A, B, ["listen", "dial"]), (right, B, A, ["dial", "listen"])):
        commands = wire.sent.decode().splitlines()
        calls = [line for line in commands if line.startswith("timeout 185 python3 -I - ")]
        assert len(calls) == 3 and f"'address' '{tag}' '' ''" in calls[0]
        for call, action, nonce in zip(calls[1:], verbs, (FIRST, SECOND)):
            assert f"'hv_netvsc' '{action}' '{nonce}' '{own}' '{peer}'" in call
        assert all('<<<"$pair_code"' in line for line in calls)
        assert wire.sent.count(b"readonly pair_code") == 1
        subprocess.run(["bash", "-n"], input=wire.sent, timeout=5, check=True)


def results(n):
    stage = "core-live" if n == 49 else "core-link"
    lines = [b"Prepared two diskless Core guests on one private Hyper-V switch.", link.RESULT.encode(),
             b"Both private guests shut down normally.",
             b"Removed both private guests and their temporary virtual switch.", b"Verified the unchanged Core ISO."]
    if 44 <= n <= 48:
        lines.pop(n - 44)
    if n == 50:
        lines[2], lines[3] = lines[3], lines[2]
    if n == 51:
        lines.insert(2, lines[1])
    if n == 52:
        lines[1] = live.DESKTOP_RESULTS[0]
    if n == 43:
        # Intermediate PowerShell progress must not replace the final cleanup receipt.
        lines[3:3] = [b"Confirmed the private VMs were removed.",
                      b"Verified the private switch has no attached adapters.",
                      b"Requested removal of the private switch."]
    stream = StringIO()
    with redirect_stdout(stream):
        try:
            live.replies([*lines, b"sensitive output"], stage)
        finally:
            assert "sensitive output" not in stream.getvalue()


def isolated():
    host.workflow()
    folder = Path(__file__).parent / "windows"
    script = (folder / "hyperv-link.ps1").read_text()
    start = (folder / "hyperv-live.ps1").read_text()
    assert "$choice -ceq 'core-link'" in start and "Test-PrivatePair $folder $iso" in start
    markers = ["Get-VMSwitch -Id $Link.Id", "$wire.SwitchType -ne 'Private'", "$cards.Count -ne 1",
               "$cards[0].SwitchId -ne $Link.Id", "BLASTO_WINDOWS_CHECK -cne 'core-link'",
               "New-VMSwitch -Name $tag -SwitchType Private", "foreach ($i in 1,2)",
               "-Generation 2 -NoVHD -Path $Root -SwitchName $tag", "Set-VMFirmware", "Set-VMComPort",
               "Confirm-PrivatePeer $entry $link $Image 'Off'", "Start-VM -VM $target",
               "python -IB $worker probe $known[0].Name $known[1].Name", "Stop-VM -VM $target -Confirm:$false",
               "finally {", "Remove-VM -VM $target", "Remove-PrivatePairSwitch $link $tag $known",
               "function Remove-PrivatePairSwitch", "[guid]::Empty", "$Link.Name -cne $Tag",
               "Get-VM -ErrorAction Stop", "$_.Id -in $Known.Id -or $_.Name -in $Known.Name",
               "if ($remaining.Count) { throw", "Get-VMNetworkAdapter -All -ErrorAction Stop",
               "$_.SwitchId -eq $Link.Id", "if ($ports.Count) { throw", "Get-VMSwitch -Id $Link.Id",
               "$wire.Id -ne $Link.Id", "$wire.Name -cne $Tag", "$wire.SwitchType -ne 'Private'",
               "Remove-VMSwitch -VMSwitch $wire -Force -Confirm:$false -ErrorAction Stop",
               "Get-VMSwitch -ErrorAction Stop", "$_.Id -eq $Link.Id -or $_.Name -eq $Tag",
               "if (!$left.Count) { return }", "throw 'Private switch is still registered.'"]
    offset = 0
    for marker in markers:
        offset = script.index(marker, offset) + len(marker)
    assert script.count("Remove-VMSwitch") == 1 and script.count("Start-Sleep -Milliseconds 500") == 3
    assert script.count("for ($i = 0; $i -lt 20; $i++)") == 3
    assert script.count("New-VMSwitch") == 1 and script.count("New-VM ") == 1
    assert not any(text in script.lower() for text in ("-managementos", "netadaptername", "new-netnat",
                                                       "new-netipaddress", "add-vmharddiskdrive", "new-vhd"))


def boundaries(n):
    if n == 53:
        isolated()
    elif n == 54:
        host.lifecycle(64)
    elif n == 55:
        console.allowed(LOCAL)
    elif n <= 60:
        wire = Serial(28)
        args = {56: ("run", TOKEN, A, B), 57: ("dial", TOKEN, B, B), 58: ("dial", b"x", A, B),
                59: ("address", TOKEN, A, ""), 60: ("listen", TOKEN, A, "2001:db8::1")}
        try:
            link.execute(console.Console(wire, TOKEN), *args[n])
        finally:
            assert not wire.sent
    elif n == 61:
        live.replies(live.LINK_RESULTS, "desktop-input")
    else:
        env = dict(ENV, GITHUB_JOB="recipient", BLASTO_TRIAL="core-link")
        del env["BLASTO_WINDOWS_CHECK"]
        exchange.context(env, "Windows", "open")


def measure(scenario):
    try:
        if scenario < 14:
            link.address((A, B, "", "2001:db8::1", "::1", "10.0.0.1", "ff02::1", A + "%eth0",
                          A + ";false", A + " ", "FE80::B", "fe81::1", "fe80::", "fe80::0011")[scenario])
        elif scenario < 29:
            worker(scenario)
        elif scenario < 43 or scenario == 63:
            serial(scenario)
        elif scenario < 53:
            results(scenario)
        else:
            boundaries(scenario)
    except ValueError:
        return 0
    return 1
