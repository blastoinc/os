"""Exercise Desktop selection, input limits and console checks without a VM."""
import io
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as hv
import hyperv_desktop as desktop
import hyperv_exchange as ex
from hyperv_console_fixture import Serial, TOKEN
from hyperv_local_fixture import workflow
from hyperv_local_live_fixture import ENV


def context(case):
    if case in (1, 2):
        windows = case == 1
        host = "Windows" if windows else "Linux"
        env = dict(ENV, GITHUB_JOB="recipient" if windows else "sender", BLASTO_TRIAL="desktop-live", RUNNER_OS=host)
        del env["BLASTO_WINDOWS_CHECK"]
        ex.context(env, host, "open" if windows else "seal")
        return
    trial = {5: "desktop", 6: "Desktop-live", 7: "windows-kit"}.get(case, "desktop-live")
    env = dict(ENV, BLASTO_WINDOWS_CHECK=trial, BLASTO_LOCAL_FOLDER="blasto-local-abcdef12")
    if case == 3:
        env["RUNNER_OS"] = "Linux"
    if case == 4:
        env["BLASTO_TRIAL"] = "core-live"
    ex.require(hv.allowed(env) == "desktop-live", "Select the desktop console")


def media(case):
    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp).resolve()
        folder = repo / "out" / ("amd64" if case == 18 else "desktop-amd64")
        folder.mkdir(parents=True)
        name = "blasto-core-amd64.iso" if case == 19 else "blasto-desktop-amd64.iso"
        disc = folder / name
        with disc.open("xb") as f:
            f.seek(16 * 2048)
            f.write(b"\x01CD001\x01")
            f.seek(16 * 2048 + 40)
            f.write(b"BLASTO_LIVE" if case == 17 else b"BLASTO_LIVE_" + b"B3" * 10)
            f.truncate((640 << 20) + 2048)
        if case == 20:
            os.link(disc, folder / "another.iso")
        if case in (21, 22, 23):
            (repo / "out" / ("dual-core-amd64", "dual-desktop-amd64", "windows-kits")[case - 21]).mkdir()
        checksum = "a" * 64
        line = checksum + "  " + ("blasto-core-amd64.iso" if case == 24 else name) + "\n"
        disc.with_suffix(".iso.sha256").write_text(line)
        fake = SimpleNamespace(ROOT=repo)

        def inspect(path, cpu, profile, work, *, windows):
            ex.require(path == disc and profile == "desktop" and cpu == "amd64" and
                       windows is False and work.is_dir(), "Desktop inspection")
            called.append(True)
            if case == 25:
                raise ValueError("Unexpected payload.")

        fake.payload = inspect
        called = []
        hashes = [checksum, "b" * 64 if case == 26 else checksum]
        with patch.dict("sys.modules", preview=fake), patch("sys.path", []), patch.object(ex, "digest", side_effect=hashes):
            actual = ex.build_input(repo, "desktop")
        ex.require(actual == disc and called == [True], "Check the selected image once")


def console(case):
    wire = Serial(28)
    labels = ("SILENT", "PLATFORM", "OPTICAL", "DISKLESS", "LIVE", "SESSION", "REPORT", "WINDOW")
    records = [b"HV_" + s.encode() + b"_" + TOKEN for s in labels]
    if 28 <= case <= 35:
        records[case - 28] = b"HV_FAILURE"
    elif case == 36:
        records.pop()
    elif case == 37:
        records[-1] = records[-1].replace(TOKEN, b"a" * 32)
    elif case == 38:
        records[-2], records[-1] = records[-1], records[-2]
    elif case == 39:
        records[-1] = b"printf 'HV_%s_%s' WINDOW " + TOKEN
    wire.inbox = io.BytesIO(b"\r\nblasto@blasto:~$ \r\n".join([b"BLASTO_CONSOLE_READY", *records, b""]))
    hv.probe(hv.Console(wire, TOKEN), desktop=True)
    checks = wire.sent.splitlines()
    markers = (b"stty -echo", b"microsoft", b"hv_storvsc", b"lsblk", b"dpkg --audit",
               b"xrandr --current", b"Graphics | hyperv_drm", b"w.refresh.clicked()")
    ex.require(len(checks) == len(labels) and all(marker in command and label.encode() in command
               and TOKEN in command for command, marker, label in zip(checks, markers, labels)),
               "Require all the Desktop checks")
    args = shlex.split(desktop.GUI.decode())
    ex.require(args[:-1] == ["timeout", "120", "python3", "-I", "-c"], "Bounded isolated window check")
    compile(args[-1], "window", "exec")
    for line in checks:
        subprocess.run(["bash", "-n"], input=line + b"\n", check=True)


def host():
    workflow()
    script = (Path(__file__).parent / "windows/hyperv-live.ps1").read_text()
    offset = 0
    for marker in ("$edition -ceq 'Desktop') { 4GB }", "-NoVHD", "-MemoryStartupBytes $ram",
                   "Remove-VMNetworkAdapter", "if ($choice -cin @('core-install', 'desktop-install'))",
                   "Test-LinuxInstall $created $Root $Image", "return", "Add-VMDvdDrive -VM $created",
                   "Get-VMHardDiskDrive -VM $created", "Get-VMNetworkAdapter -VM $created",
                   "python -IB $console probe $name", "Stop-VM -VM $created", "Remove-VM -VM $target",
                   "$choice -cin @('desktop-live', 'desktop-input', 'desktop-install')) { 'Desktop' }", '"blasto-" + $edition.ToLowerInvariant()',
                   "Get-FileHash -LiteralPath $iso", "Test-LinuxVM $folder $iso", "Get-FileHash -LiteralPath $iso"):
        offset = script.index(marker, offset) + len(marker)


def measure(scenario):
    if not 0 <= scenario <= 40:
        raise AssertionError("Unknown Hyper-V Desktop case")
    try:
        if scenario < 8:
            context(scenario)
        elif scenario < 16:
            count = ((640 << 20) + 1, 640 << 20, 1024 << 20, (1024 << 20) + 1,
                     400 << 20, 1 << 20, True, 800 << 20)[scenario - 8]
            ex.volume_size(count, "core" if scenario == 15 else "desktop")
        elif scenario < 27:
            media(scenario)
        elif scenario < 40:
            console(scenario)
        else:
            host()
    except ValueError:
        return 0
    return 1
