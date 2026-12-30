"""Talk only to COM1 on the temporary Hyper-V guest. Never emit console text."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_exchange import context, MEDIA, require

PROMPT = rb"(?:^|[\r\n])(?:\x1b\[\?2004h)?blasto@[a-zA-Z0-9_.-]{1,64}:~\$ "
MAX_LOG = 2 * 1024**2
NAME = re.compile(r"blasto-core-[0-9a-f]{32}")
TOKEN = re.compile(rb"[0-9a-f]{32}")
PLATFORM = (b'test "$(systemd-detect-virt --vm)" = microsoft && test -d /sys/firmware/efi && '
            b'test "$(dpkg --print-architecture)" = amd64 && test "$(tty)" = /dev/ttyS0 && '
            b'test "$(ls /sys/class/net)" = lo && test "$(id -un)" = blasto && '
            b'grep -qx IMAGE_ID=blasto-os /etc/os-release')
OPTICAL = (b'test -b /dev/sr0 && test "$(cat /sys/class/block/sr0/ro)" = 1 && '
           b'test "$(findmnt -nro SOURCE,FSTYPE -M /run/live/media)" = "/dev/sr0 iso9660" && '
           b'test "$(findmnt -nro FSTYPE -M /)" = overlay && '
           b'p=$(readlink -f /sys/class/block/sr0/device) && h=${p%/target*} && '
           b'test "$(readlink -f "$h/../driver")" = /sys/bus/vmbus/drivers/hv_storvsc && '
           b'test "$(cat /sys/class/scsi_host/${h##*/}/proc_name)" = storvsc_host')
DISKLESS = (b'devices=$(lsblk -dnro TYPE) && grep -qx rom <<<"$devices" && '
            b'! grep -qx disk <<<"$devices"')
LIVE = (b'test "$(cat /usr/lib/blasto-live/target-kind)" = blank && test -x /usr/bin/blasto-install && '
        b'test -x /usr/bin/blasto-guest && test ! -e /usr/bin/blasto-installer && '
        b'audit=$(dpkg --audit) && test -z "$audit" && '
        b'blasto-status | grep -Fxq "Current sample | live session, installed disk use unavailable"')


class PacedPort:
    """Pace one virtual UART byte at a time. Keep the underlying pipe unbuffered."""

    def __init__(self, stream):
        self.stream = stream

    def read(self, size):
        return self.stream.read(size)

    def write(self, data):
        # Let the guest drain even a single-byte receive register.
        count = self.stream.write(data[:1])
        require(len(data) > 0 and count == 1, "Short serial write")
        time.sleep(0.010)
        return count

    def flush(self):
        self.stream.flush()


class Console:
    def __init__(self, stream, nonce):
        require(TOKEN.fullmatch(nonce), "Bad test identity.")
        self.stream = stream
        self.nonce = nonce
        self.buffer = b""
        self.total = 0
        self.phase = 'login'

    def send(self, line):
        require(len(line) <= 2048 and re.fullmatch(rb"[ -~]*", line), "Invalid command.")
        data = line + b"\n"
        while data:
            n = self.stream.write(data)
            require(n is not None and 0 < n <= len(data), "Short write.")
            data = data[n:]
        self.stream.flush()

    def expect(self, pattern):
        # A separate supervising process bounds the whole session, including
        # a blocked named-pipe read. Consume the transcript strictly in order.
        while True:
            result = re.search(pattern, self.buffer)
            failure = re.search(rb"HV_FAILURE|Kernel panic|UEFI Interactive Shell", self.buffer)
            if failure and (result is None or failure.start() <= result.start()):
                raise ValueError("Guest check failed.")
            if result:
                self.buffer = self.buffer[result.end():]
                return result
            chunk = self.stream.read(4096)
            require(chunk, "Guest disconnected.")
            self.total += len(chunk)
            require(self.total <= MAX_LOG, "Unexpected output size.")
            self.buffer += chunk
            if len(self.buffer) > 65536:
                self.buffer = self.buffer[-65536:]

    def check(self, label, command):
        # The response never occurs in the echoed command.
        require(re.fullmatch(rb"[A-Z]+", label), "Invalid stage name.")
        self.phase = label.decode("ascii")
        self.send(b"if " + command + b"; then printf '\\nHV_%s_%s\\n' " + label + b" " + self.nonce +
                  b"; else printf '\\nHV_%s\\n' FAILURE; fi")
        self.expect(rb"(?:^|[\r\n])HV_" + label + b"_" + self.nonce + rb"\r?\n")
        # The reply identifies this step. The next prompt permits input.
        self.shell(label.decode("ascii"))

    def shell(self, step):
        self.phase = step + "-prompt"
        self.expect(PROMPT)

    def ready(self):
        # The profile prints the banner before Bash finishes login startup.
        # Wait for this account's initial prompt before typing into the UART.
        self.expect(rb"(?:^|[\r\n])BLASTO_CONSOLE_READY\r?\n")
        self.phase = "prompt"
        self.expect(PROMPT)
        self.check(b"SILENT", b"stty -echo && export TERM=dumb")


def probe(console, desktop=False):
    console.ready()
    console.check(b"PLATFORM", PLATFORM)
    console.check(b"OPTICAL", OPTICAL)
    console.check(b"DISKLESS", DISKLESS)
    if desktop:
        from hyperv_desktop import desktop_checks
        desktop_checks(console)
    else:
        console.check(b"LIVE", LIVE)


def connect(name):
    require(NAME.fullmatch(name), "Unexpected guest name.")
    limit = time.monotonic() + 25
    while time.monotonic() < limit:
        try:
            return open(r"\\.\pipe" + "\\" + name, "r+b", buffering=0)
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (2, 231) and exc.errno not in (2, 16):
                raise
            time.sleep(0.25)
    raise ValueError("No serial connection.")


def allowed(env):
    if env.get("GITHUB_JOB") == "probe":
        from hyperv_local_live import selection
        choice = selection(env)["trial"]
        require(choice in (MEDIA, "desktop-live", "desktop-input"), "Expected a local diskless trial.")
        require(re.fullmatch("blasto-local-[a-z0-9_]{8}", env.get("BLASTO_LOCAL_FOLDER", "")),
                "Expected the local Linux job.")
        return choice
    else:
        trial = context(env, "Windows", "open")
        require(trial["trial"] == MEDIA and env.get("GITHUB_JOB") == "recipient" and
                "BLASTO_LOCAL_FOLDER" not in env and "BLASTO_WINDOWS_CHECK" not in env,
                "Expected the receiving job.")
        return MEDIA


def run(args):
    choice = allowed(os.environ)
    desktop = choice in ("desktop-live", "desktop-input")
    test_input = choice == "desktop-input"
    require(os.name == "nt" and len(args) == (3 if test_input else 2)
            and args[0] in ("probe", "worker") and NAME.fullmatch(args[1]),
            "Use the manual Windows job.")
    action, name, *identity = args
    if test_input:
        import hyperv_input
        hyperv_input.identifier(identity[0])
    if action == "worker":
        if test_input:
            hyperv_input.notice(sys.stderr, "connect")
        with connect(name) as stream:
            port, token = PacedPort(stream), secrets.token_hex(16).encode()
            session = hyperv_input.InputConsole(port, token, sys.stderr) if test_input else Console(port, token)
            try:
                probe(session, desktop)
                if test_input:
                    hyperv_input.check(session, name, identity[0])
            except (OSError, ValueError, subprocess.SubprocessError):
                sys.exit("Stopped during the " + session.phase + " check.")
    else:
        subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), "worker", name, *identity],
                       stdin=subprocess.DEVNULL, timeout=540 if desktop else 300, check=True)
        if desktop:
            print("Verified diskless Desktop, UEFI, Hyper-V DVD and graphics, LXQt and the VM Check window.")
            if test_input:
                print("The guest received a virtual mouse click, six keystrokes and Return.")
        else:
            print("Verified the live Core console, UEFI, Hyper-V optical driver and diskless guest.")


if __name__ == "__main__":
    try:
        run(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit("Linux console check failed. " + type(exc).__name__)
