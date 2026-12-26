"""Exercise the live X11 display checks without changing the host display."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import desktop_devices as devices
import desktop_devices_guest as guest


def display_report(mode):
    w, h = mode.split("x")
    return (f"Screen 0: minimum 320 x 200, current {w} x {h}, maximum 8192 x 8192\n"
            f"Virtual-1 connected primary {mode}+0+0 (normal left inverted right x axis y axis) 325mm x 203mm\n"
            "   1280x800     60.00\n   800x600      60.32\nVirtual-2 disconnected\n")


def mode_check(case):
    report = display_report("1280x800")
    change = [
        ("", ""), (" primary", ""), ("0+0", "1+0"), ("0+0", "0+1"),
        ("current 1280", "current 800"), ("x 800,", "x 720,"), ("primary 1280x800+0+0", ""),
        ("Virtual-1 connected", "Virtual-1 disconnected"), ("Virtual-2 disconnected", "Virtual-2 connected"),
        ("Virtual-1", "--help"), ("Screen 0:", ""), ("+0+0", "+0+01"),
    ]
    old, new = change[case]
    try:
        return int(guest.display_mode(report.replace(old, new)) == ("Virtual-1", (1280, 800)))
    except ValueError:
        return 0


def transition(case):
    mode = "800x600" if case == 13 else "1280x800"
    commands, entered = [], []

    def run(argv, **kwargs):
        nonlocal mode
        if not (kwargs["text"] and kwargs["check"] and kwargs["timeout"] == 15
                and kwargs["stdin"] == subprocess.DEVNULL and kwargs["stdout"] == subprocess.PIPE
                and kwargs["env"]["LC_ALL"] == "C"):
            raise AssertionError("Read the guest display report as text without consuming serial input")
        if argv == ["xrandr", "--current"]:
            report = display_report(mode)
            if case == 17 and mode == "800x600":
                report = report.replace("Virtual-1", "Virtual-3")
            return subprocess.CompletedProcess(argv, 0, report)
        if argv[:-1] != ["xrandr", "--output", "Virtual-1", "--mode"]:
            raise AssertionError("Unexpected display command")
        requested = argv[-1]
        commands.append(requested)
        if (case == 14 and requested == "800x600") or (case == 16 and requested == "1280x800"):
            raise subprocess.CalledProcessError(1, argv)
        if case != 15 and not (case == 18 and requested == "1280x800"):
            mode = requested
        return subprocess.CompletedProcess(argv, 0, "")

    def interact():
        entered.append(mode)
        if case in (19, 20) and len(entered) == case - 18:
            raise RuntimeError("No input")

    try:
        guest.resize_check(run, interact)
    except (ValueError, RuntimeError, subprocess.CalledProcessError):
        if case == 19:
            return int(mode == "1280x800" and commands == ["800x600", "1280x800"] and entered == ["800x600"])
        return 0
    return int(case != 19 and commands == entered == ["800x600", "1280x800"])


def screen_check(path, case):
    pixels = bytes(range(256)) * 9
    if case == 24:
        pixels = bytes(len(pixels))
    if case == 25:
        pixels = pixels[:-1]
    frame = path / "screen.ppm"
    frame.write_bytes(b"P6\n32 24\n255\n" + pixels)
    if case == 26:
        link = path / "redirect.ppm"
        link.symlink_to(frame)
        frame = link
    size = (24, 32) if case == 22 else (32, 24)
    expected = (32, 25) if case == 23 else size
    try:
        devices.check_display(frame, size, expected)
        return 1
    except ValueError:
        return 0


def measure(case):
    if case < 12:
        return mode_check(case)
    if case < 21:
        return transition(case)
    with TemporaryDirectory() as tmp:
        return screen_check(Path(tmp), case)
