"""Exercise guest USB events and route two generated tones to the emulated audio card."""
import array
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave


def verify_guest(arch):
    def check(*args):
        return subprocess.check_output(args, text=True, timeout=10).strip()

    if (os.getuid() == 0 or check("id", "-un") != "blasto" or
            check("systemd-detect-virt", "--vm") != "qemu" or
            check("dpkg", "--print-architecture") != arch or
            check("findmnt", "-no", "FSTYPE", "-M", "/") != "overlay" or
            {p.name for p in Path("/sys/class/net").iterdir()} != {"lo"}):
        raise RuntimeError("Use an offline live QEMU desktop")
    devices = Path("/proc/bus/input/devices").read_text()
    if not all(label in devices for label in ("QEMU USB Keyboard", "QEMU USB Tablet")):
        raise RuntimeError("Missing virtual USB input device")
    runtime = "/run/user/" + str(os.getuid())
    os.environ.update(DISPLAY=":0", XDG_RUNTIME_DIR=runtime,
                      DBUS_SESSION_BUS_ADDRESS="unix:path=" + runtime + "/bus")


def typed_prefix(text):
    if not text or not "blasto".startswith(text):
        raise ValueError("Unexpected USB keyboard input")
    return len(text)


def input_check():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    clicked = entered = False
    window = Gtk.Window(title="Blasto input test")
    window.set_position(Gtk.WindowPosition.CENTER)
    window.set_default_size(360, 64)
    window.set_border_width(10)
    entry = Gtk.Entry()
    window.add(entry)

    def ready():
        surface = window.get_window()
        screen = window.get_screen().get_root_window()
        _, x, y = surface.get_origin()
        w, h = entry.get_allocated_width(), entry.get_allocated_height()
        dx, dy = entry.translate_coordinates(window, w // 2, h // 2)
        print("BLASTO_POINTER", screen.get_width(), screen.get_height(), x + dx, y + dy, flush=True)
        return False

    def click(_, event):
        nonlocal clicked
        if event.button == 1 and entry.has_focus():
            clicked = True
            print("BLASTO_USB_CLICK", flush=True)
        return False

    def changed(field):
        try:
            length = typed_prefix(field.get_text())
        except ValueError:
            print("Unexpected input length", field.get_text_length(), flush=True)
            Gtk.main_quit()
            return
        print("BLASTO_USB_KEY", length, flush=True)

    def received(field):
        nonlocal entered
        entered = clicked and field.get_text() == "blasto"
        Gtk.main_quit()

    entry.connect("button-release-event", click)
    entry.connect("changed", changed)
    entry.connect("activate", received)
    window.show_all()
    window.present()
    GLib.timeout_add(1800, ready)

    def timeout():
        seat = window.get_display().get_default_seat()
        _, px, py = seat.get_pointer().get_position()
        print("Input timeout at", px, py, flush=True)
        Gtk.main_quit()
        return False

    GLib.timeout_add_seconds(60, timeout)
    Gtk.main()
    window.destroy()
    if not entered:
        raise RuntimeError("Expected a USB click followed by the test word")
    print("BLASTO_INPUT_OK", flush=True)


def playback():
    # Check the real session's output nodes. A dummy sink cannot drive
    # QEMU's HDA codec and will never satisfy the host waveform check.
    for _ in range(60):
        result = subprocess.run(["pw-dump"], capture_output=True, timeout=10, text=True)
        if result.returncode == 0:
            nodes = [item["info"]["props"] for item in json.loads(result.stdout)
                     if item.get("type") == "PipeWire:Interface:Node" and item.get("info", {}).get("props")]
            sinks = [props["node.name"] for props in nodes if props.get("media.class") == "Audio/Sink"
                     and props.get("node.name", "").startswith("alsa_output.")]
            if len(sinks) == 1:
                break
            if len(sinks) > 1:
                raise RuntimeError("Expected just one physical playback node")
        time.sleep(1)
    else:
        raise RuntimeError("No PipeWire ALSA sink")
    print("BLASTO_HDA_READY", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "signal.wav"
        with wave.open(str(file), "wb") as stream:
            stream.setparams((2, 2, 48000, 0, "NONE", ""))
            for frequency in (440, 880):
                # Repeat a complete 100 ms period for two seconds.
                block = array.array("h", (round(12000 * math.sin(2 * math.pi * frequency * i / 48000))
                                           for i in range(4800) for _ in range(2)))
                if sys.byteorder != "little":
                    block.byteswap()
                stream.writeframes(block.tobytes() * 20)
        subprocess.run(["pw-play", "--target", sinks[0], file], timeout=120, check=True,
                       stdin=subprocess.DEVNULL)
    print("BLASTO_AUDIO_SENT", flush=True)


if __name__ == "__main__":
    verify_guest(sys.argv[1])
    input_check()
    playback()
