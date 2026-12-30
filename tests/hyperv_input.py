"""Invoke the two fixed virtual input actions only after the Desktop probe."""
import base64
import hashlib
import inspect
from pathlib import Path
import re
import subprocess
import uuid

from desktop_devices_guest import input_check, typed_prefix
from hyperv_console import Console
from hyperv_exchange import require

CLICK = "click"
TYPE = "type"


BLOCKS = (b"PARTA", b"PARTB", b"PARTC", b"PARTD", b"PARTE", b"PARTF", b"PARTG", b"PARTH")
PROGRESS = ("connect", "login", "SILENT", "PLATFORM", "OPTICAL", "DISKLESS", "LIVE", "SESSION", "REPORT",
            "WINDOW", *(part.decode("ascii") for part in BLOCKS), "SOURCE", "window", "pointer", "click",
            "typing", "key1", "key2", "key3", "key4", "key5", "key6", "return", "prompt", "INPUT", "done")
STEPS = {("BLASTO_INPUT_STEP " + s).encode("ascii"): s for s in PROGRESS}


def notice(status, step):
    require(step in PROGRESS, "Unexpected virtual input stage.")
    if status is not None:
        print("BLASTO_INPUT_STEP", step, file=status, flush=True)


def failure_hint(stderr):
    # Never relay arbitrary host, console, window, device or PowerShell output.
    for line in reversed(stderr.splitlines()):
        if line in STEPS:
            return "Last virtual input step " + STEPS[line]
    return "No virtual input step received"


class InputConsole(Console):
    def __init__(self, stream, nonce, status):
        super().__init__(stream, nonce)
        self.status = status
        notice(status, "login")

    def check(self, label, command):
        notice(self.status, label.decode("ascii"))
        super().check(label, command)


def program():
    source = inspect.getsource(typed_prefix) + "\n" + inspect.getsource(input_check) + "\nprint()\ninput_check()\n"
    return source.encode("ascii")


def window(console):
    # Confirm short single-line writes before sending more to the virtual UART.
    # Transport only the checked-in test. Never accept a guest-supplied program.
    source = program()
    data = base64.b64encode(source)
    require(0 < len(data) <= len(BLOCKS) * 640, "Check the input test size.")
    for offset in range(0, len(data), 640):
        assign = b"blasto_gtk+=" if offset else b"blasto_gtk="
        console.check(BLOCKS[offset // 640], assign + data[offset:offset + 640])
    payload = b'printf "%s" "$blasto_gtk" | base64 -d'
    digest = hashlib.sha256(source).hexdigest().encode("ascii")
    console.check(b"SOURCE", b'got=$(' + payload + b' | sha256sum) && test "$got" = "' + digest + b'  -"')
    notice(getattr(console, "status", None), "window")
    console.send(payload + b" | timeout 100 python3 -Iu - || printf '\\nHV_%s\\n' FAILURE")


def identifier(text):
    value = uuid.UUID(text)
    require(str(value) == text.lower() and value.int, "Expected a VM identifier.")
    return str(value)


def target(width, height, x, y):
    require(640 <= width <= 4096 and 400 <= height <= 2160 and
            abs(width // 2 - x) <= 100 and abs(height // 2 - y) <= 100,
            "Expected a centered entry.")
    return [str(x), str(y)]


def interact(console, send):
    # Share the GTK event handlers with the QEMU test. Their USB message
    # names are internal. Hyper-V supplies synthetic devices over VMBus.
    status = getattr(console, "status", None)
    console.phase = "input window"
    window(console)
    m = console.expect(rb"(?:^|[\r\n])BLASTO_POINTER ([0-9]{3,4}) ([0-9]{3,4}) ([0-9]{2,4}) ([0-9]{2,4})\r?\n")
    console.phase = "mouse"
    notice(status, "pointer")
    send(CLICK, *target(*map(int, m.groups())))

    def event(expected):
        received = console.expect(rb"(?:^|[\r\n])BLASTO_((?:USB_|INPUT_|POINTER)[^\r\n]{0,64})\r?\n")
        require(received[1] == expected, "Unexpected guest input event.")

    notice(status, "click")
    event(b"USB_CLICK")
    console.phase = "keyboard"
    notice(status, "typing")
    send(TYPE)
    for i in range(1, 7):
        notice(status, "key" + str(i))
        event(b"USB_KEY " + str(i).encode())
    notice(status, "return")
    event(b"INPUT_OK")
    notice(status, "prompt")
    console.shell("keyboard")
    console.check(b"INPUT", b'devices=$(lsblk -dnro TYPE) && ! grep -qx disk <<<"$devices"')


def check(console, name, guest_id):
    guid = identifier(guest_id)
    script = Path(__file__).resolve().parent / "windows" / "hyperv-input.ps1"

    def send(action, *coordinates):
        subprocess.run(["pwsh", "-NoLogo", "-NonInteractive", "-NoProfile", "-File", str(script),
                        name, guid, action, *coordinates], timeout=24, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    interact(console, send)
    notice(getattr(console, "status", None), "done")
