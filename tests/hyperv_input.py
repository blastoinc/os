"""Invoke the two fixed virtual input actions only after the Desktop probe."""
import inspect
from pathlib import Path
import re
import subprocess
import uuid

from desktop_devices_guest import input_check, typed_prefix
from hyperv_exchange import require

CLICK = "click"
TYPE = "type"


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
    program = inspect.getsource(typed_prefix) + "\n" + inspect.getsource(input_check) + "\nprint()\ninput_check()"
    console.phase = "input window"
    console.send(b"python3 -I - <<'HVINPUT' || printf '\\nHV_%s\\n' FAILURE")
    for line in program.splitlines():
        console.send(line.encode("ascii"))
    console.send(b"HVINPUT")
    m = console.expect(rb"(?:^|[\r\n])BLASTO_POINTER ([0-9]{3,4}) ([0-9]{3,4}) ([0-9]{2,4}) ([0-9]{2,4})\r?\n")
    console.phase = "mouse"
    send(CLICK, *target(*map(int, m.groups())))

    def event(expected):
        received = console.expect(rb"(?:^|[\r\n])BLASTO_((?:USB_|INPUT_|POINTER)[^\r\n]{0,64})\r?\n")
        require(received[1] == expected, "Unexpected guest input event.")

    event(b"USB_CLICK")
    console.phase = "keyboard"
    send(TYPE)
    for i in range(1, 7):
        event(b"USB_KEY " + str(i).encode())
    event(b"INPUT_OK")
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
