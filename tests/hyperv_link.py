"""Exercise exactly two new diskless guests on their own Hyper-V private switch."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import inspect
from ipaddress import IPv6Address, IPv6Network
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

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


def execute(console, mode, nonce, local="", peer=""):
    require(TOKEN.fullmatch(nonce) and mode in ("address", "listen", "dial"), "Invalid link operation")
    if mode == "address":
        require(not local and not peer, "Unexpected guest arguments")
    else:
        require(address(local) != address(peer), "The two guests must differ")
    # Use only the embedded test program, fixed verbs and validated literals.
    console.phase = mode
    console.send(b"timeout 185 python3 -I - <<'HVLINK' || printf '\\nHV_%s\\n' FAILURE")
    for line in inspect.getsource(guest_link).splitlines():
        console.send(line.encode("ascii"))
    args = (DRIVER, mode, nonce.decode("ascii"), local, peer)
    console.send(("guest_link(*" + repr(args) + ")").encode("ascii"))
    console.send(b"HVLINK")


def prepare(console):
    console.ready()
    for label, test in ((b"PLATFORM", PLATFORM), (b"OPTICAL", OPTICAL), (b"DISKLESS", DISKLESS), (b"LIVE", LIVE)):
        console.check(label, test)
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
            guests = [Console(PacedPort(stack.enter_context(connect(name))), secrets.token_hex(16).encode())
                      for name in args[1:]]
            verify(*guests)
    else:
        subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), "worker", *args[1:]],
                       stdin=subprocess.DEVNULL, timeout=900, check=True)
        print(RESULT)


if __name__ == "__main__":
    try:
        run(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit("Private link test failed. " + type(exc).__name__)
