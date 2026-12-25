"""Compile the Windows Forms wizard. Direct invocation always builds an unpaired wizard."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FLAGS = ("mcs", "-warnaserror+", "-optimize+", "-platform:anycpu")
SOURCES = ("windows/Media.cs", "windows/Reservation.cs")


def compile_cs(out, *arguments):
    subprocess.run([*FLAGS, "-out:" + str(out), *arguments], cwd=ROOT, check=True, timeout=120)


def wizard(folder, record=None):
    executable = folder / "BlastoSetup.exe"
    binding = ["-resource:" + str(record) + ",blasto.media"] if record is not None else []
    compile_cs(executable, "-target:winexe", "-r:System.Management", "-r:System.Drawing",
               "-r:System.Windows.Forms", "-resource:branding/blasto-mark-solid-512.png,blasto.mark",
               *binding, *SOURCES, "windows/WindowsStorage.cs", "windows/SetupWindow.cs")
    return executable


def verifier(folder):
    program = folder / "VerifyPair.exe"
    compile_cs(program, "-target:exe", *SOURCES, "tests/windows/VerifyPair.cs")
    return program


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Use scripts/windows-setup with no arguments.")
    folder = ROOT / "out/windows"
    folder.mkdir(exist_ok=True, parents=True)
    wizard(folder)
    compile_cs(folder / "PlannerTests.exe", "-r:System.Management", "-target:exe",
               *SOURCES, "windows/WindowsStorage.cs", "tests/windows/Probe.cs")
