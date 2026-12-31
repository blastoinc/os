"""Exercise exactly two new diskless guests on their own Hyper-V private switch."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import base64
import gzip
import hashlib
import inspect
from ipaddress import IPv6Address, IPv6Network
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_console import Console, DISKLESS, LIVE, NAME, OPTICAL, TOKEN, PacedPort, connect
from hyperv_exchange import require
from hyperv_local_live import selection


DRIVER = "hv_netvsc"
PLATFORM = (b'test "$(systemd-detect-virt --vm)" = microsoft && test -d /sys/firmware/efi && '
            b'test "$(dpkg --print-architecture)" = amd64 && test "$(tty)" = /dev/ttyS0 && '
            b'test "$(ls /sys/class/net | wc -l)" = 2 && test "$(id -un)" = blasto && '
            b'grep -qx IMAGE_ID=blasto-os /etc/os-release')
RESULT = "Verified both Hyper-V network drivers and two link-local exchanges."


def guest_link(driver, mode, nonce, local="", peer=""):
    """Run only in a live guest. Send synthetic bytes to its test peer."""
    from ipaddress import IPv6Address, IPv6Network
    import json
    from pathlib import Path
    import socket
    import subprocess
    import time

    def check(value):
        if not value:
            raise ValueError("Unexpected private link")

    def ip(family, *args):
        return json.loads(subprocess.check_output(["ip", "-j", family, *args], timeout=10))

    entries = sorted(Path("/sys/class/net").iterdir())
    card, = (p for p in entries if p.name != "lo")
    check(len(entries) == 2 and card.name.startswith("e"))
    check((card / "device/driver").resolve(strict=True).name == driver)
    index = socket.if_nametoindex(card.name)
    network = IPv6Network("fe80::/64")
    for _ in range(100):
        details = ip("-6", "address", "show", "dev", card.name)
        addresses = [a for item in details for a in item["addr_info"] if a["scope"] == "link"
                     and not a.get("tentative") and not a.get("dadfailed")]
        if addresses and (card / "carrier").read_text().strip() == "1":
            break
        time.sleep(0.5)
    else:
        raise TimeoutError("No usable link")
    address, = addresses
    local_ip = address["local"]
    check(IPv6Address(local_ip) in network and address["prefixlen"] == 64)
    check(not ip("-4", "route", "show", "default") and not ip("-6", "route", "show", "default"))
    if mode == "address":
        report = subprocess.check_output(["blasto-guest"], timeout=30, text=True)
        check(("Network | " + driver) in report.splitlines())
        print("\nHV_ADDRESS_" + nonce, local_ip, flush=True)
        return
    check(mode in ("listen", "dial") and local_ip == local and peer != local and IPv6Address(peer) in network)
    data = bytes.fromhex(nonce) * 2048

    def receive(stream, expected):
        packet = bytearray()
        while len(packet) <= len(expected):
            block = stream.recv(4096)
            if not block:
                break
            packet.extend(block)
        check(packet == expected)

    def send(stream, payload):
        stream.sendall(payload)
        stream.shutdown(socket.SHUT_WR)

    port = 39741
    with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as conn:
        conn.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        conn.settimeout(140 if mode == "listen" else 35)
        conn.bind((local, port if mode == "listen" else 0, 0, index))
        if mode == "listen":
            conn.listen(1)
            print("\nHV_LISTEN_" + nonce, flush=True)
            stream, remote = conn.accept()
            with stream:
                stream.settimeout(20)
                check(remote[0] == peer and remote[3] == index)
                receive(stream, data)
                send(stream, data[::-1])
        else:
            conn.connect((peer, port, 0, index))
            send(conn, data)
            receive(conn, data[::-1])
    print("\nHV_DONE_" + nonce, flush=True)


def address(text):
    value = IPv6Address(text)
    require(str(value) == text and "%" not in text and value in IPv6Network("fe80::/64") and
            int(value) & ((1 << 64) - 1), "Expected a guest link-local address")
    return text


PARTS = tuple(b"PAIR" + bytes([ch]) for ch in b"ABCDEFGH")
CHUNK = 320
CHECKS = ("SILENT", "TYPING", "PLATFORM", "OPTICAL", "DISKLESS", "KIND", "INSTALLER", "REPORT",
          "CORE", "AUDIT", "LIVE", "UNPACK", "DIGEST", "FINAL",
          *(label.decode("ascii") for label in PARTS))
PHASES = {"connect", "login", "prompt", "address-prompt", "complete-prompt", "finished"}
ECHO_ERRORS = ("pending", "closed", "line", "echo", "pipe", "send", "bracket", "escape", "control", "extended")
for step in (*CHECKS, "address", "listen", "dial"):
    PHASES.update((step, step + "-reply"))
    PHASES.update(step + "-" + reason for reason in ECHO_ERRORS)
PHASES.update(step + "-prompt" for step in CHECKS)
PHASES.update(("listen-data", "dial-data"))
NOTES = {f"BLASTO_PAIR_{side} {step}".encode("ascii"): (side, step)
         for side in ("left", "right") for step in PHASES}
CLEANUP = (b"Confirmed the private VMs were removed.",
           b"Verified the private switch has no attached adapters.",
           b"Requested removal of the private switch.")


def notice(status, side, step):
    require(side in ("left", "right") and step in PHASES, "Unknown private test step.")
    # One write per record. The two reader threads share this stream.
    status.write(f"BLASTO_PAIR_{side} {step}\n")
    status.flush()


def failure_hint(stdout, stderr):
    # Report only fixed checkpoints. Cleanup can also run after failed transfers.
    last = {"left": "unknown", "right": "unknown"}
    for line in stderr.splitlines():
        if line in NOTES:
            side, step = NOTES[line]
            last[side] = step
    output = stdout.splitlines()
    if RESULT.encode("ascii") not in output:
        return f"Last private link steps left {last['left']} and right {last['right']}"
    if b"Both private guests shut down normally." not in output:
        return "Last private link step exchanges verified"
    if b"Removed both private guests and their temporary virtual switch." in output:
        return "Last private link step switch removed"
    progress = [line for line in output if line in CLEANUP]
    if tuple(progress) != CLEANUP[:len(progress)]:
        return "Unknown private link cleanup order"
    return "Last private link step " + ("shutdown", "guests removed", "switch empty",
                                       "removal requested")[len(progress)]


class LinkPort(PacedPort):
    """Allow for contention while both guests are active on the same host."""

    def write(self, data):
        count = super().write(data)
        time.sleep(0.020)
        return count


class LinkConsole(Console):
    def __init__(self, port, nonce, side, status):
        super().__init__(port, nonce)
        self.side, self.status = side, status

    def send(self, line):
        notice(self.status, self.side, self.phase)
        super().send(line)
        self.phase += "-reply"

    def expect(self, pattern):
        notice(self.status, self.side, self.phase)
        return super().expect(pattern)


# Only the two informational lines from clocksource.c's skipped read-back
# check can interrupt a key echo. Never discard an unstable clock warning,
# another kernel message, or a partial record. The guest still owes the byte.
CLOCK_NAME = rb"(?:tsc|hpet|acpi_pm|kvm-clock|hyperv_clocksource_(?:tsc_page|msr))"
CLOCK_NOTICE = re.compile(
    rb"\[ {0,4}[0-9]{1,10}\.[0-9]{6}\] clocksource: (?:"
    rb"timekeeping watchdog on CPU[0-9]{1,4}: " + CLOCK_NAME +
    rb" wd-wd read-back delay of [0-9]{1,19}ns|wd-" + CLOCK_NAME +
    rb"-wd read-back delay of [0-9]{1,19}ns, clock-skew test skipped!)\r?\n"
)


class UnexpectedEcho(ValueError):
    """Only publish a fixed failure category. Discard the unexpected byte."""

    def __init__(self, reply):
        super().__init__("Unexpected private serial echo")
        if not reply:
            self.reason = "closed"
        elif reply in (b"\r", b"\n"):
            self.reason = "line"
        elif reply == b"[":
            self.reason = "bracket"
        elif reply == b"\x1b":
            self.reason = "escape"
        elif len(reply) == 1 and (reply < b" " or reply == b"\x7f"):
            self.reason = "control"
        elif len(reply) == 1 and reply > b"\x7f":
            self.reason = "extended"
        else:
            self.reason = "echo"


class EchoPort:
    """Require the terminal to return each printable byte before sending another."""

    def __init__(self, port):
        self.port = port
        # Only printable keys have per-byte flow control. The raw pipe is
        # unbuffered. Keep the original delays for startup and the final LF.
        self.keys = port.stream if isinstance(port, LinkPort) else port
        self.clock_lines = 0

    def expect_echo(self, expected):
        while True:
            first = self.port.read(1)
            if first == expected:
                return
            if first != b"[" or self.clock_lines >= 16:
                raise UnexpectedEcho(first)
            line = bytearray(first)
            while len(line) < 160:
                byte = self.port.read(1)
                if not byte or len(byte) != 1:
                    raise UnexpectedEcho(byte)
                line.extend(byte)
                if byte == b"\n":
                    break
            if not CLOCK_NOTICE.fullmatch(line):
                raise UnexpectedEcho(first)
            self.clock_lines += 1

    def read(self, size):
        return self.port.read(size)

    def flush(self):
        self.port.flush()

    def write(self, data):
        # Console.send allows only printable ASCII followed by a single LF.
        # Until the LF the canonical line discipline keeps it out of Bash.
        first = data[:1]
        require(first and (b" " <= first <= b"~" or data == b"\n"), "Invalid link input")
        output = self.port if first == b"\n" else self.keys
        require(output.write(first) == 1, "Short private serial write")
        output.flush()
        if first != b"\n":
            self.expect_echo(first)
        return 1


class TypedConsole(LinkConsole):
    """Use terminal echo only for the two diskless, synthetic link guests."""

    def ready(self):
        super().ready()
        # Let the tty echo literally. Readline would redraw long input lines.
        self.check(b"TYPING", b"set +o emacs && set +o vi && set +H && stty icanon echo")
        self.stream = EchoPort(self.stream)

    def send(self, line):
        if not isinstance(self.stream, EchoPort):
            return super().send(line)
        if self.buffer:
            notice(self.status, self.side, self.phase + "-pending")
            raise ValueError("Unexpected data after private prompt")
        try:
            super().send(line)
        except UnexpectedEcho as error:
            notice(self.status, self.side, self.phase + "-" + error.reason)
            raise
        except OSError:
            notice(self.status, self.side, self.phase + "-pipe")
            raise
        except ValueError:
            notice(self.status, self.side, self.phase + "-send")
            raise


def program():
    return inspect.getsource(guest_link).encode("ascii") + b"import sys\nguest_link(*sys.argv[1:])\n"


def blocks(source, labels=PARTS):
    data = base64.b64encode(gzip.compress(source, compresslevel=6, mtime=0))
    require(0 < len(data) <= CHUNK * len(labels), "Review the serial transfer size.")
    for i in range(0, len(data), CHUNK):
        name = b"pair_data+=" if i else b"pair_data="
        yield labels[i // CHUNK], name + data[i:i + CHUNK]


def transfer(console, source, labels):
    # Copy only the fixed program once per guest. Bash strips the last newline
    # on assignment. The hash and all three launches use identical here-strings.
    for label, command in blocks(source, labels):
        console.check(label, command)
    console.check(b"UNPACK", b'pair_code=$(set -o pipefail; printf %s "$pair_data" | base64 -d | gzip -dc) '
                             b'&& unset pair_data && readonly pair_code')
    digest = hashlib.sha256(source).hexdigest().encode("ascii")
    console.check(b"DIGEST", b'got=$(sha256sum <<<"$pair_code") && test "$got" = "' + digest + b'  -"')


def stage(console):
    transfer(console, program(), PARTS)


def execute(console, mode, nonce, local="", peer=""):
    require(TOKEN.fullmatch(nonce) and mode in ("address", "listen", "dial"), "Invalid link operation")
    if mode == "address":
        require(not local and not peer, "Unexpected guest arguments")
    else:
        require(address(local) != address(peer), "The two guests must differ")
    # Only validated literal arguments are variable. No interpolation in Python.
    console.phase = mode
    args = [DRIVER, mode, nonce.decode("ascii"), local, peer]
    literal = " ".join("'" + value + "'" for value in args).encode("ascii")
    console.send(b"timeout 185 python3 -I - " + literal +
                 b" <<<\"$pair_code\" || printf '\\nHV_%s\\n' FAILURE")


def live_checks(console):
    """Run the Core live checks separately while both UARTs are busy."""
    kind, install, guest, desktop, audit, clean, sample = LIVE.split(b" && ")
    # Keep the dpkg exit and empty-output tests in one command. Use a
    # different reply for each check, and require a fresh prompt after it.
    console.check(b"KIND", kind)
    console.check(b"INSTALLER", install)
    console.check(b"REPORT", guest)
    console.check(b"CORE", desktop)
    console.check(b"AUDIT", audit + b" && " + clean)
    console.check(b"LIVE", sample)


def prepare(console):
    console.ready()
    for label, test in ((b"PLATFORM", PLATFORM), (b"OPTICAL", OPTICAL), (b"DISKLESS", DISKLESS)):
        console.check(label, test)
    live_checks(console)
    stage(console)
    execute(console, "address", console.nonce)
    text = console.expect(rb"(?:^|[\r\n])HV_ADDRESS_" + console.nonce + rb" ([a-f0-9:]{3,39})\r?\n")[1]
    console.shell("address")
    return address(text.decode("ascii"))


def verify(left, right):
    # Both VMs are already booting. Read each serial pipe during startup
    # so the faster guest can keep writing while its peer starts.
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(prepare, (left, right))
    require(a != b, "The two guests share an address")
    for server, client, here, there in ((left, right, a, b), (right, left, b, a)):
        nonce = secrets.token_hex(16).encode()
        execute(server, "listen", nonce, here, there)
        server.expect(rb"(?:^|[\r\n])HV_LISTEN_" + nonce + rb"\r?\n")
        execute(client, "dial", nonce, there, here)
        for side in (server, client):
            side.phase = "listen-data" if side is server else "dial-data"
            side.expect(rb"(?:^|[\r\n])HV_DONE_" + nonce + rb"\r?\n")
            side.shell("complete")
    for side in (left, right):
        side.check(b"FINAL", DISKLESS)


def run(args):
    env = os.environ
    require(os.name == "nt" and selection(env)["trial"] == "core-link" and
            re.fullmatch("blasto-local-[a-z0-9_]{8}", env.get("BLASTO_LOCAL_FOLDER", "")) and
            len(args) == 3 and args[0] in ("probe", "worker") and args[1] != args[2] and
            all(NAME.fullmatch(n) for n in args[1:]), "Expected two new Core guests")
    if args[0] == "worker":
        with ExitStack() as stack:
            guests = []
            for side, name in zip(("left", "right"), args[1:]):
                notice(sys.stderr, side, "connect")
                port = LinkPort(stack.enter_context(connect(name)))
                guests.append(TypedConsole(port, secrets.token_hex(16).encode(), side, sys.stderr))
            verify(*guests)
            for guest in guests:
                notice(sys.stderr, guest.side, "finished")
    else:
        subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), "worker", *args[1:]],
                       stdin=subprocess.DEVNULL, timeout=900, check=True)
        print(RESULT)


if __name__ == "__main__":
    try:
        run(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit("Private link test failed. " + type(exc).__name__)
