"""Render the standalone UEFI boot script for a live image."""
import sys


def render(arch, profile, mode):
    if arch not in ("amd64", "arm64") or profile not in ("core", "desktop") or mode not in ("blank", "windows"):
        raise ValueError("Unknown live image")
    serial = "ttyS0" if arch == "amd64" else "ttyAMA0"
    search = "search --no-floppy --file --set=root /blasto/system.squashfs"
    linux = f"linux /blasto/vmlinuz console=tty0 console={serial},115200 systemd.gpt_auto=0"
    initrd = "initrd /blasto/initrd"
    if profile == "core" or mode == "windows":
        return f"""{search}
echo "Starting Blasto OS {profile} ({arch}) in a temporary session"
{linux}
{initrd}
boot
"""
    # Keep the first entry automatic on unattended boots. Neither option writes to the installed system.
    return f"""{search}
set default=0
set timeout_style=menu
set timeout=5
menuentry 'Try or install Blasto OS Desktop' {{
    {linux}
    {initrd}
}}
menuentry 'Try or install Blasto OS Desktop (basic graphics)' {{
    {linux} nomodeset
    {initrd}
}}
"""


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Specify the CPU, edition and installation mode")
    try:
        sys.stdout.write(render(*sys.argv[1:]))
    except ValueError as exc:
        sys.exit(str(exc))
