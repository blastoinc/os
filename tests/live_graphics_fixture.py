"""Run the live GRUB generator and check the complete script for each target."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def measure(arch, case):
    port = {"amd64": "ttyS0", "arm64": "ttyAMA0"}[arch]
    args = (
        (arch, "desktop", "blank"), (arch, "desktop", "windows"),
        (arch, "core", "blank"), (arch, "core", "windows"),
        ("x86", "desktop", "blank"), (arch, "server", "blank"), (arch, "desktop", "legacy"),
        (arch, "core"), (arch, "desktop", "blank", "nomodeset"), (arch + "\nboot", "desktop", "blank"),
        (arch, "desktop ", "blank"), (arch, "desktop", ""),
    )[case]
    proc = subprocess.run([sys.executable, "-IS", ROOT / "live/boot_config.py", *args],
                          capture_output=True, timeout=10)
    if proc.returncode == 1 and not proc.stdout and proc.stderr in (
            b"Unknown live image\n", b"Specify the CPU, edition and installation mode\n"):
        return 0
    proc.check_returncode()
    search = "search --no-floppy --file --set=root /blasto/system.squashfs"
    kernel = f"linux /blasto/vmlinuz console=tty0 console={port},115200 systemd.gpt_auto=0"
    ramdisk = "initrd /blasto/initrd"
    direct = [search, f'echo "Starting Blasto OS {args[1]} ({arch}) in a temporary session"',
              kernel, ramdisk, "boot"]
    menu = [search, "set default=0", "set timeout_style=menu", "set timeout=5",
            "menuentry 'Try or install Blasto OS Desktop' {", "    " + kernel, "    " + ramdisk, "}",
            "menuentry 'Try or install Blasto OS Desktop (basic graphics)' {",
            "    " + kernel + " nomodeset", "    " + ramdisk, "}"]
    for result, lines in enumerate((direct, menu), 1):
        if not proc.stderr and proc.stdout == ("\n".join(lines) + "\n").encode("ascii"):
            return result
    raise ValueError("Unexpected live boot program")
