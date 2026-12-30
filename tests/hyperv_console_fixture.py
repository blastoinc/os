"""Exercise the Core media boundary and serial protocol without a hypervisor."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import hyperv_console as hv
import hyperv_exchange as ex


def selection(case):
    env = {"GITHUB_REPOSITORY": "blastoinc/os", "GITHUB_EVENT_NAME": "workflow_dispatch",
           "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTIONS": "true",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_ARCH": "X64", "GITHUB_RUN_ID": "121",
           "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "3" * 40,
           "BLASTO_TRIAL": ("core-live", "core-live", "windows-kit", "../core.iso")[case]}
    system = env["RUNNER_OS"] = "Linux" if case == 1 else "Windows"
    ex.context(env, system, "seal" if case == 1 else "open")


def media(case):
    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp).resolve()
        folder = repo / "out" / "amd64"
        folder.mkdir(parents=True)
        disc = folder / "blasto-core-amd64.iso"
        label = b"BLASTO_LIVE_" + b"7F" * 10
        if case == 11:
            label = b"BLASTO_LIVE".ljust(32)
        if case == 12:
            label = label[:-1] + b"G"
        with disc.open("xb") as f:
            f.seek(16 * 2048)
            f.write(b"\x01CD001\x01" if case != 13 else b"\x01CD002\x01")
            f.seek(16 * 2048 + 40)
            f.write(label)
            f.truncate((256 << 20) - int(case == 14))
        if case == 15:
            original = disc.rename(folder / "copy")
            disc.symlink_to(original)
        if case == 16:
            os.link(disc, folder / "other")
        if case <= 16:
            return ex.check_iso(disc)
        if case in (17, 18):
            (repo / "out" / ("windows-kits" if case == 17 else "dual-core-amd64")).mkdir()
            with patch.object(ex, "check_iso", side_effect=AssertionError):
                return ex.build_input(repo)
        if case in (20, 21):
            name = disc.name if case == 20 else "other.iso"
            check = "0" * 64 if case == 20 else ex.digest(disc)
            disc.with_suffix(".iso.sha256").write_text(check + "  " + name + "\n")
        ex.build_input(repo)


def jobs(case):
    sender = {"name": "sender", "status": "completed", "conclusion": "success"}
    options = ([dict(sender, status="in_progress", conclusion=None)], [sender],
               [dict(sender, conclusion="failure")], [dict(sender, conclusion="cancelled")],
               [sender, sender], [])
    ex.check_builder({"jobs": [{"name": "recipient"}] + options[case - 22]})


TOKEN = b"f" * 32


class Serial:
    def __init__(self, case):
        self.case = case
        self.sent = b""
        lines = [b"BLASTO_CONSOLE_READY"]
        for tag in (b"SILENT", b"PLATFORM", b"OPTICAL", b"DISKLESS", b"LIVE"):
            lines.append(b"HV_" + tag + b"_" + TOKEN)
        if case == 29:
            lines[1] = b"if stty -echo; then printf '\\nHV_%s_%s\\n' SILENT " + TOKEN
        elif case == 30:
            lines[4] = lines[4].replace(TOKEN, b"a" * 32)
        elif case in (31, 32, 33):
            lines.insert(3, (b"HV_FAILURE", b"UEFI Interactive Shell", b"Kernel panic")[case - 31])
        elif case == 34:
            del lines[3]
        elif case == 35:
            lines[2], lines[3] = lines[3], lines[2]
        elif case == 36:
            lines[-1] = b"prefix" + lines[-1]
        self.inbox = io.BytesIO(b"boot\r\n" + b"\r\nblasto@blasto:~$ \r\n".join([*lines, b""]))

    def read(self, n):
        return self.inbox.read(min(n, 7))

    def write(self, data):
        if self.case == 38:
            return 0
        n = min(len(data), 11)
        self.sent += data[:n]
        return n

    def flush(self):
        pass


def dialogue(case):
    wire = Serial(case)
    guest = hv.Console(wire, b"short" if case == 45 else TOKEN)
    if case <= 38:
        if case == 37:
            guest.total = hv.MAX_LOG
        hv.probe(guest)
        commands = wire.sent.splitlines()
        ex.require(len(commands) == 5 and all(TOKEN in command and b"HV_FAILURE" not in command
                   for command in commands), "Expected five interactive checks")
        for marker, command in zip((b"stty -echo", b"microsoft", b"hv_storvsc", b"lsblk",
                                    b"dpkg --audit"), commands):
            ex.require(marker in command, "Expected the Core guest check")
    elif case in (39, 40):
        name = "blasto-core-" + "c" * 32
        ex.require(hv.NAME.fullmatch(name if case == 39 else name + "/other"), "Guest name")
    elif case < 45:
        line = (b"test\nexit", b"t" * 2048, b"t" * 2049, b"\xff")[case - 41]
        guest.send(line)
        ex.require(wire.sent == line + b"\n", "Incomplete command")


def host():
    console = Path(__file__).with_name("hyperv_console.py")
    result = subprocess.run([sys.executable, "-IB", console], capture_output=True, timeout=15)
    ex.require(result.returncode == 1 and result.stderr.strip() == b"Linux console check failed. ValueError",
               "Require the isolated Windows entry point to import and reject an incomplete command")
    path = Path(__file__).parent / "windows/hyperv-live.ps1"
    script = path.read_text()
    offset = 0
    for marker in ("New-VM -Name $name -Generation 2 -NoVHD", "-AutomaticCheckpointsEnabled $false",
                   "Remove-VMNetworkAdapter", "$choice -cin @('core-install', 'desktop-install')",
                   "Test-LinuxInstall $created $Root $Image", "return", "Add-VMDvdDrive -VM $created -Path $Image",
                   "-EnableSecureBoot Off -FirstBootDevice $dvd", "Set-VMComPort",
                   "Get-VMHardDiskDrive -VM $created", "Get-VMNetworkAdapter -VM $created",
                   "Start-VM -VM $created", "python -IB $console probe $name", "if ($LASTEXITCODE)",
                   "Stop-VM -VM $created -Confirm:$false", "finally {", "Get-VM -Id $created.Id",
                   "Remove-VM -VM $target", "RUNNER_ENVIRONMENT -cne 'github-hosted'",
                   "GITHUB_JOB -cne 'recipient'", "BLASTO_TRIAL -cne 'core-live'",
                   "Get-FileHash -LiteralPath $iso", "Test-LinuxVM $folder $iso", "Get-FileHash -LiteralPath $iso"):
        offset = script.index(marker, offset) + len(marker)
    ex.require(not any(k in script for k in ("New-VHD", "Mount-", "Add-VMHardDiskDrive", "Add-VMNetworkAdapter")),
               "Expected a diskless and disconnected VM")


def console_job(n):
    env = {"GITHUB_REPOSITORY": "blastoinc/os", "GITHUB_EVENT_NAME": "workflow_dispatch",
           "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTIONS": "true",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_ARCH": "X64", "RUNNER_OS": "Windows",
           "GITHUB_RUN_ID": "121", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "3" * 40}
    if n < 4:
        env.update(GITHUB_JOB="recipient", BLASTO_TRIAL="core-live")
        env.update(({}, {"BLASTO_LOCAL_FOLDER": "blasto-local-test_456"},
                    {"BLASTO_WINDOWS_CHECK": "core-live"}, {"BLASTO_TRIAL": "sample"})[n])
    else:
        env.update(GITHUB_JOB="probe", BLASTO_WINDOWS_CHECK="core-live",
                   BLASTO_LOCAL_FOLDER="blasto-local-test_456")
        env.update(({}, {"BLASTO_TRIAL": "core-live"}, {"GITHUB_JOB": "sender"},
                    {"BLASTO_WINDOWS_CHECK": "probe"}, {"BLASTO_WINDOWS_CHECK": "core"},
                    {"BLASTO_WINDOWS_CHECK": "windows-kit"}, {"BLASTO_LOCAL_FOLDER": ""},
                    {"BLASTO_LOCAL_FOLDER": "../test_123"}, {"GITHUB_RUN_ID": "0"},
                    {"GITHUB_RUN_ATTEMPT": "-1"}, {"GITHUB_SHA": "z" * 40},
                    {"GITHUB_REPOSITORY": "fork/os"}, {"GITHUB_EVENT_NAME": "push"})[n - 4])
    hv.allowed(env)


def measure(scenario):
    try:
        if scenario < 4:
            selection(scenario)
        elif scenario < 10:
            ex.check_size((256 << 20, (256 << 20) - 1, 640 << 20, (640 << 20) + 1, 1 << 20,
                           True)[scenario - 4], "core-live")
        elif scenario < 22:
            media(scenario)
        elif scenario < 28:
            jobs(scenario)
        elif scenario < 46:
            dialogue(scenario)
        elif scenario == 46:
            host()
        else:
            console_job(scenario - 47)
    except ValueError:
        return 0
    return 1
