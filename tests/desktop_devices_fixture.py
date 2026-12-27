"""Run the real QEMU launcher with a recorder, then test QMP events and PCM evidence."""
import array
import math
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import wave

import desktop_devices as devices
import desktop_devices_guest as guest

ROOT = Path(__file__).resolve().parents[1]


def launch(root, arch, case):
    (root / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/vm", root / "scripts/vm")
    for path in ("OVMF/OVMF_VARS_4M.fd", "AAVMF/AAVMF_VARS.fd"):
        (root / path).parent.mkdir()
        (root / path).write_bytes(b"test-vars")
    program = root / ("qemu-system-x86_64" if arch == "amd64" else "qemu-system-aarch64")
    program.write_text('#!/bin/bash\nprintf "%s\\0" "$@"\n')
    program.chmod(0o700)
    profile = "core" if case == 1 else "desktop"
    mode = "live" if case == 7 else "live-devices"
    location = Path("out", arch if profile == "core" else profile + "-" + arch)
    folder = root / location
    folder.mkdir(parents=True)
    image = folder / f"blasto-{profile}-{arch}.iso"
    if case != 6:
        image.write_bytes(b"media")
    name = "devices-0123456789abcdef"
    if case == 4:
        name += "/../other"
    if case == 5:
        (folder / name).mkdir()
    env = dict(PATH=f"{root}:{os.environ['PATH']}", QEMU_SHARE=str(root),
               BLASTO_PROFILE=profile, BLASTO_DISPLAY="none")
    if case != 2:
        env["BLASTO_QMP_FD"] = "7" if case != 3 else "invalid"
    # Only the USB and sound test takes a capture directory and optional fixed display.
    command = ["scripts/vm", arch, mode]
    if mode == "live-devices":
        command.append(name)
        command.extend({41: ["ramfb"], 42: ["bochs-display"], 43: ["ramfb", "extra"], 44: [""]}.get(case, []))
    result = subprocess.run(command, cwd=root, env=env,
                            timeout=10, capture_output=True)
    if result.returncode:
        assert not result.stdout
        return 0
    args = result.stdout.decode().split("\0")[:-1]
    assert "-nodefaults" in args and "-netdev" not in args and "-nic" not in args
    assert args[args.index("-display") + 1] == "none"
    drives = [args[i+1] for i, s in enumerate(args) if s == "-drive" and "if=pflash" not in args[i+1]]
    assert drives == ["if=none,id=cd,format=raw,readonly=on,media=cdrom,file=" + str(image.relative_to(root))]
    attached = [args[i+1] for i, s in enumerate(args) if s == "-device"]
    assert [a for a in attached if a in ("ramfb", "virtio-gpu-pci")] == [
        "ramfb" if case == 41 else "virtio-gpu-pci"]
    if "-audiodev" not in args:
        assert args[args.index("-cpu")+1] == "max" and not (folder / name).exists()
        assert {"virtio-keyboard-pci", "virtio-tablet-pci"}.issubset(attached)
        return 2
    assert args[args.index("-audiodev")+1] == f"wav,id=output,path={location}/{name}/playback.wav"
    assert {"qemu-xhci,id=usb", "usb-kbd,bus=usb.0", "usb-tablet,bus=usb.0",
            "intel-hda,id=sound", "hda-output,bus=sound.0,audiodev=output"}.issubset(attached)
    assert not {"virtio-keyboard-pci", "virtio-tablet-pci"}.intersection(attached)
    assert (folder / name).stat().st_mode & 0o777 == 0o700
    return 1


def input_events(case):
    try:
        if case <= 14:
            point = [(800, 600, 400, 300), (2, 2, 1, 1), (1024, 768, -1, 240),
                     (1024, 768, 512, 768), (1, 10, 1, 3), (4096, 0, 1, 1),
                     (16385, 128, 1024, 10)][case - 8]
            pair = devices.pointer(*point)
            assert [e["data"]["axis"] for e in pair] == ["x", "y"]
            assert all(e["type"] == "abs" and 0 <= e["data"]["value"] <= 32767 for e in pair)
            assert [e["data"]["value"] for e in pair] == ([16404, 16411] if case == 8 else [32767, 32767])
        else:
            letter = ["left", "ret", "b", "alt", "right"][case - 15]
            pair = devices.press(letter)
            assert [e["data"]["down"] for e in pair] == [True, False]
            assert all(e["type"] == ("btn" if letter == "left" else "key") for e in pair)
    except ValueError:
        return 0
    return 1


def audio(file, case):
    rate = {21: 48000, 30: 22050}.get(case, 44100)
    channels = 1 if case == 29 else 2
    width = 1 if case == 28 else 2
    pitches = {22: [880, 440], 23: [440], 24: [880], 25: [4410, 8820], 26: [0, 0]}.get(case, [440, 880])
    amplitude = 12 if case == 31 else 5000
    nblocks = 3 if case == 32 else 4
    with wave.open(str(file), "wb") as stream:
        stream.setparams((channels, width, rate, 0, "NONE", ""))
        for pitch in pitches:
            samples = array.array("h")
            for n in range(rate // 20):
                value = round(amplitude * math.sin(2 * math.pi * pitch * n / rate + 0.4))
                if pitch == 0:
                    value = 0
                samples.append(value)
                if channels == 2:
                    samples.append(0 if case == 27 else -value)
            if sys.byteorder != "little":
                samples.byteswap()
            stream.writeframes(samples.tobytes() * nblocks)
    if case == 33:
        file.write_bytes(file.read_bytes()[:-2])
    try:
        return int(devices.verify_recording(file) == (440, 880))
    except ValueError:
        return 0


def framebuffer(case):
    if not 45 <= case <= 63:
        raise ValueError("Unknown device case")
    mode = {53: stat.S_IFLNK, 54: stat.S_IFREG}.get(case, stat.S_IFCHR)
    device = SimpleNamespace(st_mode=mode | (0o666 if case == 55 else 0o660),
                             st_uid=1000 if case == 56 else 0, st_gid=123 if case == 57 else 44,
                             st_rdev=os.makedev(29, 1 if case == 58 else 0))
    props = {50: "TAGS=:uaccess:", 51: "CURRENT_TAGS=:uaccess-fake:"}
    log = []
    if case != 60:
        log.append("(II) systemd-logind: took control of session /org/freedesktop/login1/session/_31")
    if case != 61:
        log.append("(II) FBDEV(0): using default device")
    try:
        guest.verify_framebuffer(
            name="VESA VGA" if case == 46 else "EFI VGA",
            driver="simple-framebuffer" if case == 47 else "efi-framebuffer",
            outputs={48: ["fb0", "fb1"], 62: [], 63: ["fb1"]}.get(case, ["fb0"]),
            cards=["card0"] if case == 49 else [], device=device, video=44,
            groups={1000, 44} if case == 59 else {1000},
            props=props.get(case, "CURRENT_TAGS=:seat:uaccess:"), rw=case != 52,
            log="\n".join(log))
    except ValueError:
        return 0
    return 1


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        if case >= 45:
            return framebuffer(case)
        if case < 8 or 41 <= case <= 44:
            return launch(Path(tmp), arch, case)
        if case < 20:
            return input_events(case)
        if case < 34:
            return audio(Path(tmp) / "sound.wav", case)
        word = ("b", "blas", "blasto", "", "bb", "bxa", "blastoo")[case - 34]
        try:
            return int(guest.typed_prefix(word) == len(word))
        except ValueError:
            return 0
