#!/usr/bin/env python3
"""Test a Desktop ISO in QEMU without a network, host audio or a target disk."""
import argparse
import base64
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import time

import desktop_devices as devices
import desktop_video

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def medium(folder, arch):
    name = f"blasto-desktop-{arch}.iso"
    image = folder / name
    if not image.is_file() or image.is_symlink():
        raise ValueError("Use a regular local Desktop ISO")
    with image.open("rb") as stream:
        expected = hashlib.file_digest(stream, "sha256").hexdigest()
    if (folder / (name + ".sha256")).read_text() != f"{expected}  {name}\n":
        raise ValueError("Wrong local Desktop ISO digest")
    return expected


def exercise(console, execute, arch, path, resize, ramfb, clip=None):
    console.wait(b"BLASTO_CONSOLE_READY")
    console.send(b"stty -echo; export TERM=dumb; printf 'BLASTO_%s_READY\\n' SILENT")
    console.wait(b"BLASTO_SILENT_READY")
    failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
    VM["desktop_ready"](console, failure)
    print("LXQt ready", flush=True)
    guest = (ROOT / "tests/desktop_devices_guest.py").read_bytes()
    payload = base64.encodebytes(gzip.compress(guest, mtime=0))
    option = b" --resize" if resize else b" --ramfb" if ramfb else b""
    if clip is not None:
        option = b" --video"
    console.send(b"set -o pipefail; base64 -d <<'BLASTOIO' | gzip -d | python3 -I - " +
                 arch.encode() + option + failure + b"\n" + payload + b"BLASTOIO")
    if ramfb:
        console.wait(b"BLASTO_EFI_DISPLAY")
        print("Xorg using EFI framebuffer for the active local user", flush=True)
    shots = path if resize or ramfb else None
    original = interact(console, execute, shots, "initial")
    if resize:
        interact(console, execute, shots, "small", (800, 600))
        interact(console, execute, shots, "restored", original)
    console.wait(b"BLASTO_HDA_READY")
    print("PipeWire ALSA sink available", flush=True)
    console.wait(b"BLASTO_AUDIO_SENT")
    if clip is not None:
        desktop_video.watch(console, execute, path, original, clip)
    console.send(b"DISPLAY=:0 lxqt-leave --shutdown")
    console.wait()


def interact(console, execute, shots, label, expected=None):
    target = console.wait(rb"BLASTO_POINTER (\d+) (\d+) (\d+) (\d+)\r?\n")
    width, height, x, y = map(int, target.groups())

    if shots:
        screen = shots / f"{label}.ppm"
        original = shots / "initial.ppm" if label == "restored" else None
        devices.capture_display(execute, screen, (width, height), expected or (width, height), original=original)

    def send(events):
        execute({"execute": "input-send-event", "arguments": {"events": events}})

    def press(key):
        # USB HID polls the device state. Preserve the down state across
        # polls so an entire press cannot collapse into one empty report.
        for event in devices.press(key):
            send([event])
            time.sleep(0.12 if key == "left" else 0.08)

    send(devices.pointer(width, height, x, y))
    time.sleep(0.5)
    press("left")
    console.wait(b"BLASTO_USB_CLICK")
    for count, key in enumerate("blasto", 1):
        press(key)
        console.wait(rb"BLASTO_USB_KEY " + str(count).encode() + rb"\r?\n")
    press("ret")
    console.wait(b"BLASTO_INPUT_OK")
    print(f"USB click and typing passed at {width}x{height}", flush=True)
    return width, height


def run(arch, timeout, resize, ramfb=False, video=False):
    if video and (resize or ramfb):
        raise ValueError("Use the default display for the video check")
    if resize and ramfb:
        raise ValueError("Use the EFI framebuffer at its fixed resolution")
    folder = ROOT / "out" / f"desktop-{arch}"
    test = "devices-" + secrets.token_hex(8)
    path = folder / test
    digest = medium(folder, arch)
    clip = desktop_video.make_clip() if video else None
    print(arch, "Desktop", digest, "see", path, flush=True)
    parent, child = socket.socketpair()
    with parent, child:
        env = dict(os.environ, BLASTO_QMP_FD=str(child.fileno()), BLASTO_PROFILE="desktop")
        command = [ROOT / "scripts/vm", arch, "live-devices", test]
        if ramfb:
            command.append("ramfb")
        proc = subprocess.Popen(command, env=env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, pass_fds=(child.fileno(),))
        child.close()
        try:
            # The launcher creates the private directory with the VM lock held.
            with VM["monitor"](parent) as execute, (path / "console.log").open("xb") as log:
                console = VM["Serial"](proc, log, timeout)
                exercise(console, execute, arch, path, resize, ramfb, clip)
            if proc.wait(timeout=60) != 0:
                raise RuntimeError("QEMU did not shut down cleanly")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if medium(folder, arch) != digest:
        raise ValueError("ISO changed during the run")
    matched = devices.verify_recording(path / "playback.wav")
    print(arch, "verified stereo HDA output", *matched, "Hz")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("--timeout", type=int, default=1800)
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--video", action="store_true",
                         help="Check a silent VP8 clip in Firefox using FFmpeg on the host")
    display.add_argument("--ramfb", action="store_true", help="Test the fixed UEFI display without VirtIO GPU")
    display.add_argument("--resize", action="store_true",
                         help="Also check the display and input at 800x600 and after restoring the original mode")
    options = parser.parse_args()
    if os.geteuid() == 0 or not 60 <= options.timeout <= 7200:
        parser.error("Use an ordinary account and a 60–7200 second timeout")
    os.umask(0o077)
    run(options.arch, options.timeout, options.resize, options.ramfb, options.video)
