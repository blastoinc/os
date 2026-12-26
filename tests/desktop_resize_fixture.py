"""Exercise the live X11 display checks without changing the host display."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
    # Include enough color in the middle that the basic nonblank test alone would pass.
    pixels = bytearray(bytes(range(256)) * 15)
    header = b"P6\n40 32\n255\n"
    good = header + pixels
    baseline = None
    if 31 <= case <= 36:
        baseline = path / "original.ppm"
        baseline.write_bytes(good if case != 36 else header + bytes(len(pixels)))
    if case == 24:
        pixels = bytes(len(pixels))
    if case == 25:
        pixels = pixels[:-1]
    if case in (27, 28, 29, 30, 37):
        for y in range(32):
            if case != 28:
                c = y % 7 if case == 37 else 0
                pixels[y*120:y*120+30] = bytes([c]) * 30
            if case not in (27, 37):
                pixels[y*120+90:y*120+120] = b"\xff" * 30
    if case in (31, 33, 34, 35):
        for y in range(4, 4 + {31: 24, 33: 24, 34: 8, 35: 9}[case]):
            pixels[y*120:y*120+30] = bytes([y]) * 30
    target = path / "screen.ppm"
    target.write_bytes(b"previous result")
    size = (32, 40) if case == 22 else (40, 32)
    expected = (40, 33) if case == 23 else size
    calls = 0

    def draw(request):
        nonlocal calls
        calls += 1
        frame = Path(request["arguments"]["filename"])
        assert request["execute"] == "screendump" and frame.parent.parent == path.resolve()
        if case == 26:
            frame.symlink_to(target)
        elif case in (30, 33) and calls == 2:
            frame.write_bytes(good)
        else:
            frame.write_bytes(header + pixels)

    with patch("desktop_frame.time.sleep") as delay:
        try:
            devices.capture_display(draw, target, size, expected, original=baseline)
        except (ValueError, RuntimeError):
            assert target.read_bytes() == b"previous result"
            assert calls == (0 if case in (23, 36) else 16)
            return 0
        finally:
            assert delay.call_count == max(0, calls - 1)
    assert calls == (2 if case in (30, 33) else 1)
    assert target.read_bytes() == (good if calls == 2 else header + pixels)
    return 1


def measure(case):
    if case < 12:
        return mode_check(case)
    if case < 21:
        return transition(case)
    with TemporaryDirectory() as tmp:
        return screen_check(Path(tmp), case)
