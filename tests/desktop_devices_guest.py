"""Exercise guest USB events and route two generated tones to the emulated audio card."""
import array
import base64
import hashlib
import json
import math
import os
import re
import stat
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


def verify_framebuffer(*, name, driver, outputs, device, groups, video, props, rw, cards, log):
    """Require the tested EFI fallback and access by a regular local user."""
    tagged = any(line.startswith("CURRENT_TAGS=") and ":uaccess:" in line for line in props.splitlines())
    if (name != "EFI VGA" or driver != "efi-framebuffer" or cards or outputs != ["fb0"]
            or not stat.S_ISCHR(device.st_mode) or device.st_uid != 0 or device.st_mode & 0o007
            or device.st_rdev != os.makedev(29, 0) or device.st_gid != video or video in groups
            or not tagged or not rw or "fbdev(0):" not in log.lower()
            or "systemd-logind: took control of session" not in log):
        raise ValueError("Expected an active EFI framebuffer under logind with no DRM device")


def framebuffer():
    import grp

    node = Path("/dev/fb0")
    fb = Path("/sys/class/graphics/fb0")
    props = subprocess.check_output(["udevadm", "info", "--query=property", "--name=/dev/fb0"],
                                    text=True, timeout=10)
    verify_framebuffer(name=(fb / "name").read_text().strip(),
                       driver=(fb / "device/driver").resolve(strict=True).name,
                       outputs=[p.name for p in fb.parent.glob("fb[0-9]*")],
                       device=node.lstat(), groups={os.getgid(), *os.getgroups()},
                       video=grp.getgrnam("video").gr_gid, props=props,
                       rw=os.access(node, os.R_OK | os.W_OK),
                       cards=list(Path("/sys/class/drm").glob("card[0-9]*")),
                       log=(Path.home() / ".local/share/xorg/Xorg.0.log").read_text(errors="replace"))
    report = subprocess.check_output(["blasto-guest"], text=True, timeout=30)
    if "Graphics | efi-framebuffer" not in report.splitlines():
        raise ValueError("The live VM report did not identify the EFI framebuffer")
    print("BLASTO_EFI_DISPLAY", flush=True)


def typed_prefix(text):
    if not text or not "blasto".startswith(text):
        raise ValueError("Unexpected USB keyboard input")
    return len(text)


def display_mode(report):
    """Read one active X11 output covering the whole screen at the origin."""
    connected = [line for line in report.splitlines() if re.match(r"^\S+ connected\b", line)]
    size = re.search(r"^Screen 0: .*?\bcurrent ([1-9]\d{0,3}) x ([1-9]\d{0,3}),", report)
    if len(connected) != 1 or not size:
        raise ValueError("Need a single connected output with a screen size")
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*) connected (?:primary )?"
                     r"([1-9]\d{0,3})x([1-9]\d{0,3})\+0\+0(?: |$)", connected[0])
    if not match or match.groups()[1:] != size.groups():
        raise ValueError("Active mode does not cover the screen")
    return match[1], (int(match[2]), int(match[3]))


def resize_check(run, interact):
    """Exercise XRandR only in the verified live guest. Always attempt to restore."""
    def command(*args):
        return run(["xrandr", *args], text=True, check=True, timeout=15,
                   env=dict(os.environ, LC_ALL="C"), stdin=subprocess.DEVNULL,
                   stdout=subprocess.PIPE).stdout

    def read():
        return display_mode(command("--current"))

    def change(size):
        command("--output", output, "--mode", f"{size[0]}x{size[1]}")
        if read() != (output, size):
            raise RuntimeError("Guest did not switch to the requested resolution")

    output, original = read()
    if original == (800, 600):
        raise ValueError("Start at a resolution other than 800x600")
    try:
        change((800, 600))
        interact()
    finally:
        change(original)
    interact()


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

    timer = GLib.timeout_add_seconds(60, timeout)
    Gtk.main()
    if entered:
        GLib.source_remove(timer)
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


def receive_video(tty):
    encoded = bytearray()
    while len(encoded) < 44000:
        line = tty.readline(80)
        if line == b".\n":
            clip = base64.b64decode(encoded, validate=True)
            if len(clip) <= 32768 and clip.startswith(b"\x1a\x45\xdf\xa3") and b"V_VP8" in clip:
                return clip
            break
        if len(line) <= 1 or not line.endswith(b"\n"):
            break
        encoded.extend(line[:-1])
    raise ValueError("Expected the generated VP8 test clip")


def video():
    with tempfile.TemporaryDirectory() as directory, open("/dev/tty", "rb") as tty:
        print("BLASTO_VIDEO_READY", flush=True)
        clip = receive_video(tty)
        profile = Path(directory) / "profile"
        profile.mkdir(mode=0o700)
        (profile / "user.js").write_text(
            'user_pref("browser.shell.checkDefaultBrowser", false);\n'
            'user_pref("browser.aboutwelcome.enabled", false);\n'
            'user_pref("browser.startup.homepage_override.mstone", "ignore");\n')
        page = Path(directory) / "playback.html"
        page.write_text(
            '<!DOCTYPE html><meta charset="utf-8"><title>Blasto video test</title>'
            '<style>body{background:#11192c;color:white;text-align:center;font:20px sans-serif}'
            'video{position:absolute;left:10vw;top:15vh;width:80vw;height:70vh;object-fit:fill}</style>'
            '<p>Blasto OS &nbsp; / &nbsp; Offline video test</p>'
            '<video loop muted autoplay playsinline src="data:video/webm;base64,' +
            base64.b64encode(clip).decode("ascii") + '"></video>')
        browser = ["/usr/bin/firefox-esr", "--no-remote", "--profile", profile, "--kiosk", page.as_uri()]
        with subprocess.Popen(browser, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(240):
                    if proc.poll() is not None:
                        raise RuntimeError("The test browser exited")
                    titles = subprocess.check_output(["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                                                     text=True, timeout=5)
                    match = re.search(r"0x[0-9a-f]+", titles)
                    if match:
                        props = subprocess.run(["xprop", "-id", match[0], "_NET_WM_PID", "_NET_WM_NAME"],
                                               timeout=5, text=True, capture_output=True)
                        if (props.returncode == 0 and "Blasto video test" in props.stdout and
                                f"_NET_WM_PID(CARDINAL) = {proc.pid}" in props.stdout.splitlines()):
                            break
                    time.sleep(1)
                else:
                    raise RuntimeError("The Firefox test window did not become active")
                print("BLASTO_VIDEO_WINDOW", hashlib.sha256(clip).hexdigest(), flush=True)
                if tty.readline(16) != b"finished\n" or proc.poll() is not None:
                    raise RuntimeError("Incomplete display check")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise
    print("BLASTO_VIDEO_CLOSED", flush=True)


if __name__ == "__main__":
    verify_guest(sys.argv[1])
    if sys.argv[2:] == ["--ramfb"]:
        framebuffer()
    input_check()
    if sys.argv[2:] == ["--resize"]:
        resize_check(subprocess.run, input_check)
    playback()
    if sys.argv[2:] == ["--video"]:
        video()
