"""Invoke the two fixed virtual input actions only after the Desktop probe."""
import base64
import hashlib
import inspect
from pathlib import Path
import re
import subprocess
import time
import uuid

from desktop_devices_guest import input_check, typed_prefix
from hyperv_console import Console, PROMPT
from hyperv_desktop import GUI, WINDOW
from hyperv_exchange import require

CLICK = "click"
TYPE = "type"


VM_PARTS = (b"VMA", b"VMB", b"VMC", b"VMD")
BLOCKS = (b"PARTA", b"PARTB", b"PARTC", b"PARTD", b"PARTE", b"PARTF", b"PARTG", b"PARTH")
VM_STAGES = {label: (label.decode("ascii"), label.decode("ascii") + "-read", label.decode("ascii") + "-prompt")
             for label in (*VM_PARTS, b"VMSOURCE")}
PROGRESS = ("connect", "login", "settle", "mute-send", "mute-read", "mute-prompt",
            "term-send", "term-read", "term-prompt", "SILENT", "silent-read", "silent-prompt",
            "PLATFORM", "OPTICAL", "DISKLESS", "LIVE", "SESSION", "REPORT",
            *(label.decode("ascii") + "-copy" for label in VM_PARTS + BLOCKS), "slot-retry",
            "slot-write", "slot-reply", "slot-tag", "slot-value", "slot-prompt", "slot-damaged",
            *(step for stages in VM_STAGES.values() for step in stages), "WINDOW", "vm-read", "vm-prompt",
            *(part.decode("ascii") for part in BLOCKS), "SOURCE", "window", "pointer", "click",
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


class SlotWriter:
    """Give each program byte extra time to reach the guest UART."""

    def __init__(self, port, wait):
        self.port, self.wait = port, wait

    def write(self, data):
        # PacedPort already waits 10 ms on every serial write. Keep that
        # behavior for commands. Allow 20 ms more for each readback line.
        require(data and self.port.write(data[:1]) == 1, "Short slot write.")
        self.wait(0.020)
        return 1

    def flush(self):
        self.port.flush()


class InputConsole(Console):
    def __init__(self, stream, nonce, status, *, slot_wait=time.sleep):
        super().__init__(stream, nonce)
        self.status = status
        self.slot_sender = Console(SlotWriter(stream, slot_wait), nonce)
        notice(status, "login")

    def confirm_line(self, steps, line, expected):
        def enter(step):
            self.phase = step
            notice(self.status, step)

        enter(steps[0])
        self.send(line)
        enter(steps[1])
        # A bare prompt or a previous acknowledgement cannot confirm this line.
        result = rb"(?:^|[\r\n])(HV_[^\r\n]{0,80})\r?\n|" + PROMPT
        reply = self.expect(result)
        require(reply[1] == expected, "Missing serial response.")
        enter(steps[2])
        require(self.expect(result)[1] is None, "Missing serial prompt.")

    def copy_block(self, label, command):
        # A successful assignment says nothing about lost UART bytes. Read
        # each small, replaceable slot back before appending the entire block.
        require(label in VM_PARTS + BLOCKS, "Unknown program block.")
        prefix = b"blasto_gtk=" if label in (VM_PARTS[0], BLOCKS[0]) else b"blasto_gtk+="
        data = command[len(prefix):]
        bound = 384 if label in VM_PARTS else 640
        require(command.startswith(prefix) and 0 < len(data) <= bound and
                re.fullmatch(rb"[A-Za-z0-9+/]+={0,2}", data), "Unexpected program block.")
        self.phase = label.decode("ascii") + "-copy"
        notice(self.status, self.phase)
        slots = []
        for index, offset in enumerate(range(0, len(data), 128)):
            name = b"blasto_p%d" % index
            piece = data[offset:offset + 128]
            self._copy_slot(label, index, name, piece)
            slots.append(b"$" + name)
        return prefix + b"".join(slots)

    def _copy_slot(self, label, index, name, piece):
        # A retry may only overwrite this slot. Never retry a command,
        # append, digest or GUI event, and never reuse text from the guest.
        for attempt in range(3):
            tag = b"%s%d%d" % (label, index, attempt)
            expected = b"HV_" + tag + b"_" + self.nonce + b":"
            step = "slot-write"
            try:
                self.slot_sender.send(name + b"=" + piece + b"; printf '\\nHV_%s_%s:%s\\n' " +
                                      tag + b" " + self.nonce + b' "$' + name + b'"')
                result = rb"(?:^|[\r\n])(HV_[^\r\n]*)\r?\n|" + PROMPT
                step = "slot-reply"
                line = self.expect(result)[1]
                step = "slot-tag"
                require(line is not None and line.startswith(expected), "Missing slot reply.")
                value = line[len(expected):]
                step = "slot-value"
                require(re.fullmatch(rb"[A-Za-z0-9+/=]{0,128}", value), "Invalid slot reply.")
                step = "slot-prompt"
                require(self.expect(result)[1] is None, "Missing slot prompt.")
            except (OSError, ValueError):
                # Publish only this fixed stage. The response, expected value
                # and exception text could all carry console or session data.
                notice(self.status, step)
                raise
            if value == piece:
                return
            if attempt < 2:
                notice(self.status, "slot-retry")
        notice(self.status, "slot-damaged")
        raise ValueError("Could not confirm program bytes.")

    def check(self, label, command):
        if label in VM_PARTS + BLOCKS:
            command = self.copy_block(label, command)
        if label == b"WINDOW":
            # Run the same VM Check test as the standalone Desktop probe.
            # Avoid pasting a long quoted Python command on a single line.
            require(command == GUI, "Review the VM Check command.")
            payload = transfer(self, WINDOW.encode("ascii"), VM_PARTS, 384, b"VMSOURCE")
            command = payload + b" | timeout 120 python3 -I -"
        if label in VM_STAGES or label == b"WINDOW":
            stages = VM_STAGES.get(label, ("WINDOW", "vm-read", "vm-prompt"))
            line = (b"if " + command + b"; then printf '\\nHV_%s_%s\\n' " + label + b" " +
                    self.nonce + b"; else printf '\\nHV_%s\\n' FAILURE; fi")
            self.confirm_line(stages, line, b"HV_" + label + b"_" + self.nonce)
            return
        if label != b"SILENT":
            notice(self.status, label.decode("ascii"))
            return super().check(label, command)
        require(command == b"stty -echo && export TERM=dumb", "Review the login sequence.")
        # Give the new shell time to finish starting. Avoid an echoed conditional
        # spanning several terminal lines during Desktop startup. Require the
        # same two settings and the full session challenge before probing the VM.
        self.phase = "settle"
        notice(self.status, self.phase)
        time.sleep(5)
        self.confirm_line(("mute-send", "mute-read", "mute-prompt"),
                        b"stty -echo && printf '\\nHV_%s\\n' MUTED", b"HV_MUTED")
        self.confirm_line(("term-send", "term-read", "term-prompt"),
                        b"export TERM=dumb && printf '\\nHV_%s\\n' PLAIN", b"HV_PLAIN")
        self.confirm_line(("SILENT", "silent-read", "silent-prompt"),
                        b"printf '\\nHV_SILENT_%s\\n' " + self.nonce, b"HV_SILENT_" + self.nonce)


def program():
    source = inspect.getsource(typed_prefix) + "\n" + inspect.getsource(input_check) + "\nprint()\ninput_check()\n"
    return source.encode("ascii")


def transfer(console, source, parts, size, final):
    # Confirm short single-line writes before sending more to the virtual UART.
    # Transport only the checked-in test. Never accept a guest-supplied program.
    data = base64.b64encode(source)
    require(0 < len(data) <= len(parts) * size, "Check the program size.")
    for offset in range(0, len(data), size):
        assign = b"blasto_gtk+=" if offset else b"blasto_gtk="
        console.check(parts[offset // size], assign + data[offset:offset + size])
    payload = b'printf "%s" "$blasto_gtk" | base64 -d'
    digest = hashlib.sha256(source).hexdigest().encode("ascii")
    console.check(final, b'got=$(set -o pipefail; ' + payload + b' | sha256sum) && test "$got" = "' + digest + b'  -"')
    return payload


def window(console):
    payload = transfer(console, program(), BLOCKS, 640, b"SOURCE")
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
