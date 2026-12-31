"""Run the five serial sessions against bounded synthetic input. No VM or host I/O."""
from contextlib import nullcontext, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import hyperv_console as console
import hyperv_exchange as ex
import hyperv_install as setup
import hyperv_local_live as live

DISK = b"01234567-abcd-1234-abcd-76543210abcd"
POINT = b"20261201T161000Z-0123456789ab"
TOKEN = b"c" * 32
PASS = b"d" * 48
PHASES = ("install", "installed", "unchanged", "recover", "restored")
PROMPT = b"blasto@blasto:~$ "
GUEST = "blasto-core-" + "3" * 32


class Wire:
    def __init__(self, phase, case):
        self.sent = io.BytesIO()
        lines = []
        reject = {5: "DRIVER", 6: "DISK", 7: "OPTICAL", 8: "PREVIEW", 9: "BLANK",
                  15: "NOCHANGE", 21: "ADMIN", 22: "STATE", 23: "OWNER", 31: "STATE", 32: "SYNC"}
        fail_phase = {21: "installed", 22: "unchanged", 23: "installed", 31: "restored", 32: "restored"}

        def check(tag):
            if reject.get(case) == tag and phase == fail_phase.get(case, "install"):
                lines.append(b"HV_FAILURE")
            lines.extend([b"HV_" + tag.encode() + b"_" + TOKEN, PROMPT])

        live = phase in ("install", "recover")
        if not live:
            lines.extend([b"blasto login: ", b"Password: "])
        lines.extend([b"BLASTO_CONSOLE_READY", b"\x1b[?2004hblasto@blasto:~$ "])
        for label in ("SILENT", "PLATFORM", "DISK", "DRIVER"):
            check(label)
        if live:
            check("DVD")
            check("SOURCE")
            check("OPTICAL")
            check("LIVE")
        if phase == "install":
            check("PREVIEW")
            check("BLANK")
            for again in (False, True):
                title = b"Blasto OS Core  |  /dev/sda  |  Virtual Disk  |  4096 MiB"
                if case == 10:
                    title = title.replace(b"sda", b"sdb")
                if case == 11:
                    title = title.replace(b"Virtual Disk", b"Unknown")
                if case == 12:
                    title = title.replace(b"4096", b"8192")
                challenge = b"INSTALL sda 456789ab"
                if case == 13:
                    challenge = b"INSTALL ALONGSIDE WINDOWS"
                if case == 16 and again:
                    challenge = b"INSTALL sda 12345678"
                if case == 17:
                    challenge = challenge.replace(b"sda", b"vda")
                lines.extend([title, b"Type the following phrase to begin. Press Enter to cancel.", challenge, b"> "])
                if not again:
                    if case != 14:
                        lines.extend([b"Cancelled. No changes made.", PROMPT])
                    check("NOCHANGE")
            lines.extend([b"Local password for blasto (blank cancels): ", b"Repeat the local password: "])
            if case != 18:
                key = b"missing" if case == 19 else POINT
                lines.append(b"Installed on /dev/sda. Read-only checkpoint " + key + b".")
            if case != 20:
                lines.append(b"Shut down, eject the ISO and start the VM from its virtual disk.")
        elif phase == "recover":
            disk = b"sdb" if case == 25 else b"sda"
            lines.append(b"Offline disk /dev/" + disk + b" | " + DISK)
            lines.append((POINT[:-1] + b"0" if case == 24 else POINT) + b"  6.12.0")
            lines.append(PROMPT)
            for again in (False, True):
                uuid = DISK[:-1] + b"7" if case == 26 or (case == 27 and again) else DISK
                lines.extend([b"Type the following phrase to restore. Press Enter to cancel.",
                              b"RESTORE " + uuid + b" " + POINT, b"> "])
                if not again and case != 28:
                    lines.extend([b"Cancelled. No changes made.", PROMPT])
            if case != 29:
                lines.append(b"The previous root is retained as @failed-20261201T163000Z-abcdef012345.")
            if case != 30:
                lines.append(b"Shut down, eject the ISO and verify the restored system.")
        else:
            check("OWNER")
            lines.append(b"HV_AUTH ")
            check("ADMIN")
            check("STATE")
        check("SYNC")
        self.data = io.BytesIO(b"\r\n".join(lines) + b"\r\n")

    def read(self, count):
        return self.data.read(min(13, count))

    def write(self, data):
        return self.sent.write(data[:23])

    def flush(self):
        pass


def exchange(case):
    phases = list(PHASES)
    if case == 1:
        phases[0] = "recover"
    if case == 2:
        del phases[2]
    if case == 3:
        phases[1] = "install"
    if case == 4:
        phases.pop()
    guests = []

    def connect(name):
        assert name == GUEST
        wire = Wire(PHASES[len(guests)], case)
        guests.append(wire)
        return nullcontext(wire)

    inputs = io.StringIO("".join(p + "\n" for p in phases))
    outputs = io.StringIO()
    with patch.object(setup.time, "sleep"), patch.object(setup, "connect", connect), \
             patch.object(setup.secrets, "token_hex",
                                                               side_effect=lambda n: ("d" if n == 24 else "c") * (2*n)):
        try:
            setup.drive(GUEST, inputs, outputs)
        finally:
            if 5 <= case <= 17:
                assert len(guests) == 1
                assert b"INSTALL " not in guests[0].sent.getvalue() and PASS not in guests[0].sent.getvalue()
            if 24 <= case <= 28:
                assert len(guests) == 4 and b"RESTORE " not in guests[-1].sent.getvalue()
    ex.require(outputs.getvalue() == "".join("verified " + p + "\n" for p in PHASES), "Unexpected output")
    commands = [g.sent.getvalue().splitlines() for g in guests]
    assert len(commands) == 5 and [c.count(PASS) for c in commands] == [2, 2, 2, 0, 2]
    assert commands[0].count(b"") == commands[3].count(b"") == 1
    assert commands[0].count(b"INSTALL sda 456789ab") == 1
    assert commands[3].count(b"RESTORE " + DISK + b" " + POINT) == 1
    for n, group in enumerate(commands):
        assert all(len(c) <= 2048 for c in group)
        data = b"\n".join(group)
        assert b"hv_storvsc" in data and b"4294967296" in data and b"microsoft" in data
        if n in (1, 2, 4):
            assert b"/@root" in data and b"/@home" in data and b"sudo -k" in data
            assert b"/var/tmp/hv-test" in data and b"$HOME/hv-test" in data
    assert b"test ! -e /var/tmp/hv-test" in b"\n".join(commands[4])


def isolated():
    path = Path(__file__).with_name("hyperv_install.py")
    proc = subprocess.run([sys.executable, "-IB", path], capture_output=True, timeout=15)
    ex.require(proc.returncode == 1 and not proc.stdout and proc.stderr.startswith(b"Linux installation check failed."),
               "Run the isolated entry point")
    host = (path.parent / "windows/hyperv-install.ps1").read_text() + (path.parent / "windows/hyperv-live.ps1").read_text()
    pos = 0
    for expected in ("RedirectStandardInput = $true", "RedirectStandardOutput = $true",
                     "hyperv_install.py", "ReadLineAsync()", "verified $Phase", "function Test-LinuxInstall",
                     "Get-VMHardDiskDrive -VM $Guest", "Test-Path -LiteralPath $path",
                     "$edition -ceq 'Desktop') { 24GB } else { 4GB }",
                     "New-VHD -Path $path -Dynamic -SizeBytes $size -LogicalSectorSizeBytes 512",
                     "Add-VMHardDiskDrive -VM $Guest -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 0",
                     "Set-VMComPort", "Start-SessionWorker $Guest.Name", "'" + "', '".join(PHASES) + "'",
                     "Get-VM -Id $Guest.Id", "Get-VMNetworkAdapter -VM $vm", "Get-VMHardDiskDrive -VM $vm",
                     "$drives.Count -ne 1", "$drives[0].Path -ne $path",
                     "$checkApp = $choice -ceq 'core-app' -and $phase -ceq 'installed'",
                     "if ($live -or $checkApp)", "if ($checkApp) { Confirm-AppDisc }",
                     "$media = if ($live) { $Image } else { $appDisc }",
                     "Add-VMDvdDrive -VM $vm -Path $media", "if ($live) { $first = $dvd }",
                     "Start-VM -VM $vm", "Confirm-Session $worker $phase", "Stop-VM -VM $vm -Confirm:$false",
                     "if ($live -or $checkApp) { $dvd | Remove-VMDvdDrive", "Test-VHD -Path $path", "$worker.Dispose()", "New-VM -Name $name",
                     "Test-LinuxInstall $created $Root $Image", "Remove-VM -VM $target",
                     "$installTest = $choice -cin @('core-install', 'desktop-install', 'desktop-session', 'core-app')",
                     "if ($installTest) { 2 } else { 1 }", "foreach ($pass in 1..$count)",
                     "New-Item -ItemType Directory -Path $folder", "Remove-Item -LiteralPath $folder"):
        pos = host.index(expected, pos) + len(expected)
    ex.require(not any(s in host.lower() for s in ("mount-", "-disknumber", "get-disk", "add-vmnetworkadapter",
                                                   "start-transcript", "export-vm")), "No physical disk or export")


def environment(case):
    host = "Linux" if case == 43 else "Windows"
    env = {"GITHUB_REPOSITORY": "blastoinc/os", "GITHUB_EVENT_NAME": "workflow_dispatch",
           "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTIONS": "true",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_ARCH": "X64", "GITHUB_RUN_ID": "121",
           "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "3" * 40, "BLASTO_WINDOWS_CHECK": "core-install",
           "GITHUB_JOB": "sender" if case == 43 else "probe", "RUNNER_OS": host}
    if case == 41:
        env["RUNNER_ENVIRONMENT"] = "self-hosted"
    if case == 42:
        env["GITHUB_REF"] = "refs/heads/other"
    if case == 44:
        env["RUNNER_ARCH"] = "ARM64"
    if case == 63:
        env["BLASTO_LOCAL_FOLDER"] = "blasto-local-1234_hvf"
        console.allowed(env)
    ex.require(live.selection(env)["trial"] == "core-install", "Expected the local build")


def outcomes(n):
    stage = "core-install"
    lines = []
    for i in (1, 2):
        lines.extend(f"Verified Core {phase} and guest shutdown in 100 ms.".encode() for phase in PHASES)
        lines.extend([b"Verified the disposable VHDX after recovery.", b"Removed the temporary Core VM.",
                      b"Verified the unchanged Core ISO.", f"Removed the temporary files for guest {i}.".encode()])
    if 46 <= n <= 54:
        lines.pop(n - 46)
    if n == 55:
        del lines[9:]
    if n == 56:
        lines[1], lines[2] = lines[2], lines[1]
    if n == 57:
        lines[0] = lines[0].replace(b"100", b"0")
    if n == 58:
        lines[1] = lines[1].replace(b"100", b"1000000")
    if n == 59:
        lines[-1] = lines[8]
    if n == 60:
        lines.insert(1, lines[0])
    if n == 61:
        stage = "core-live"
    if n == 62:
        lines[3] += b" ::error::private"
    lines.insert(3, b"private")
    stream = io.StringIO()
    with redirect_stdout(stream):
        try:
            live.replies(lines, stage)
        finally:
            assert "private" not in stream.getvalue()


def measure(scenario):
    try:
        if scenario <= 32:
            exchange(scenario)
        elif scenario <= 35:
            size = 1 << 20 if scenario == 34 else 420 << 20
            ex.check_size(size, "windows-kit" if scenario == 35 else ex.MEDIA)
        elif scenario == 36:
            isolated()
        elif scenario <= 39:
            phase = ("install", "installed", "other")[scenario - 37]
            setup.trial(None, phase, PASS, None if scenario == 38 else POINT)
        elif scenario <= 44 or scenario == 63:
            environment(scenario)
        else:
            outcomes(scenario)
    except ValueError:
        return 0
    return 1
