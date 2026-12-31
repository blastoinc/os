"""A temporary installed server and a diskless live client share one private switch."""
import base64
import inspect
import os
from pathlib import Path
import re
import secrets
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_console import DISKLESS, NAME, OPTICAL, TOKEN, connect
from hyperv_exchange import require
import hyperv_install as setup
import hyperv_link as link
from hyperv_local_live import selection


DRIVER = "hv_netvsc"


def answer(packet, name):
    """Answer just one IPv4 question for the test hostname. Ignore other queries."""
    import struct

    if not 16 <= len(packet) <= 1232:
        return None
    tx, flags, questions, answers, authority, extra = struct.unpack("!6H", packet[:12])
    if flags & ~0x0130 or (questions, answers, authority) != (1, 0, 0) or extra > 1:
        return None
    labels = b"".join(bytes([len(w)]) + w.encode("ascii") for w in name.split(".")) + b"\0"
    end = 12 + len(labels)
    if packet[12:end].lower() != labels or packet[end:end + 4] != b"\0\1\0\1":
        return None
    end += 4
    if extra:
        # A resolver may include an EDNS OPT record. Never reflect option bytes.
        if packet[end:end + 3] != b"\0\0\x29" or len(packet) < end + 11:
            return None
        if int.from_bytes(packet[end + 9:end + 11], "big") != len(packet) - end - 11:
            return None
    elif end != len(packet):
        return None
    head = struct.pack("!6H", tx, 0x8480 | (flags & 0x100), 1, 1, 0, 0)
    record = struct.pack("!HHHIH4B", 0xc00c, 1, 1, 2, 4, 192, 0, 2, 1)
    return head + packet[12:end] + record


def card_name(driver, filesystem):
    import json
    from pathlib import Path
    import re
    import subprocess

    def output(*args):
        return subprocess.check_output(args, timeout=8, text=True).strip()

    devices = sorted(Path("/sys/class/net").iterdir())
    card, = (item for item in devices if item.name != "lo")
    if (len(devices) != 2 or not re.fullmatch(r"e[a-z0-9]{1,14}", card.name) or
            (card / "device/driver").resolve(strict=True).name != driver or
            (card / "carrier").read_text().strip() != "1" or
            output("findmnt", "-n", "-o", "FSTYPE", "/") != filesystem or
            any(json.loads(output("ip", "-j", af, "route", "show", "default")) for af in ("-4", "-6"))):
        raise ValueError("Expected one isolated link in this guest")
    return card.name


def addresses(card):
    import json
    import subprocess

    cmd = ["ip", "-j", "-4", "address", "show", "dev", card, "scope", "global"]
    rows = json.loads(subprocess.check_output(cmd, timeout=8))
    return [a for r in rows for a in r["addr_info"]]


def assigned(entries, client):
    expected = "192.0.2.2" if client else "192.0.2.1"
    return (len(entries) == 1 and entries[0]["local"] == expected and entries[0]["prefixlen"] == 29
            and entries[0].get("dynamic", False) is client)


def private_rule(directory, card):
    """Give networkd read access to this test rule without opening up key files."""
    import os
    import re
    from pathlib import Path

    directory = Path(directory)
    if not re.fullmatch(r"e[a-z0-9]{1,14}", card) or directory.is_symlink():
        raise ValueError("Invalid private link or runtime folder")
    try:
        directory.mkdir(mode=0o755)
    except FileExistsError:
        if not directory.is_dir():
            raise ValueError("Expected a network configuration directory")
    else:
        directory.chmod(0o755)
    rule = directory / "01-blasto-private.network"
    with rule.open("x", encoding="ascii") as stream:
        stream.write("[Match]\nName=" + card + "\n[Network]\nAddress=192.0.2.1/29\n"
                     "DHCPServer=yes\n[DHCPServer]\nPoolOffset=2\nPoolSize=1\nEmitRouter=no\n"
                     "EmitDNS=yes\nDNS=192.0.2.1\nEmitNTP=no\n")
        stream.flush()
        os.fchmod(stream.fileno(), 0o644)


def serve(driver, nonce):
    """Run under the disposable owner's sudo session on the installed VM."""
    import base64
    import os
    from pathlib import Path
    from select import select
    import socket
    import ssl
    import subprocess
    import tempfile
    import time

    os.umask(0o077)
    card = card_name(driver, "btrfs")
    if addresses(card) or os.geteuid() != 0:
        raise ValueError("Unexpected server state")
    private_rule("/run/systemd/network", card)
    subprocess.run(["networkctl", "reload"], check=True, timeout=12)
    subprocess.run(["networkctl", "reconfigure", card], check=True, timeout=12)
    for _ in range(40):
        if assigned(addresses(card), False):
            break
        time.sleep(0.5)
    else:
        raise TimeoutError("Private address unavailable")
    name = "check-" + nonce + ".test"
    with tempfile.TemporaryDirectory(dir="/run") as temp:
        key, cert = Path(temp) / "server.key", Path(temp) / "server.pem"
        subprocess.run(["openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-noenc", "-x509", "-days", "1", "-subj", "/CN=" + name,
                        "-addext", "subjectAltName=DNS:" + name, "-out", cert, "-keyout", key],
                       check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        key.unlink()
        public = base64.b64encode(ssl.PEM_cert_to_DER_cert(cert.read_text())).decode("ascii")
    with socket.socket(type=socket.SOCK_DGRAM) as dns, socket.socket() as https:
        for sock, port in ((dns, 53), (https, 8443)):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, card.encode() + b"\0")
            sock.bind(("192.0.2.1", port))
        https.listen(2)
        print("\nHV_CERT_" + nonce, public, flush=True)
        resolved = rejected = False
        deadline = time.monotonic() + 510
        while time.monotonic() < deadline:
            ready, _, _ = select([dns, https], [], [], 2)
            if dns in ready:
                packet, peer = dns.recvfrom(1233)
                reply = answer(packet, name)
                if reply and peer[0] == "192.0.2.2":
                    dns.sendto(reply, peer)
                    resolved = True
            if https not in ready:
                continue
            sock, peer = https.accept()
            with sock:
                sock.settimeout(10)
                if peer[0] != "192.0.2.2" or not resolved:
                    raise ValueError("Unexpected HTTPS client")
                try:
                    stream = context.wrap_socket(sock, server_side=True)
                except ssl.SSLError as exc:
                    if rejected or exc.reason != "TLSV1_ALERT_UNKNOWN_CA":
                        raise
                    rejected = True
                    continue
                with stream:
                    data = b""
                    while len(data) < 2048 and b"\r\n\r\n" not in data:
                        part = stream.recv(512)
                        if not part:
                            break
                        data += part
                    if (not rejected or not data.startswith(b"GET /check HTTP/1.1\r\n") or
                            b"\r\nHost: " + name.encode() + b":8443\r\n" not in data or
                            not data.endswith(b"\r\n\r\n")):
                        raise ValueError("Unexpected HTTPS request")
                    stream.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 32\r\nConnection: close\r\n\r\n" +
                                   nonce.encode("ascii"))
                    break
        else:
            raise TimeoutError("Missing HTTPS response")
    if card_name(driver, "btrfs") != card or not assigned(addresses(card), False):
        raise ValueError("Server link changed")
    print("\nHV_SERVED_" + nonce, flush=True)


def request(driver, nonce, public):
    """Leave DNS and CA settings intact. Use the test certificate for one curl request."""
    import base64
    import os
    from pathlib import Path
    import ssl
    import subprocess
    import tempfile
    import time

    card = card_name(driver, "overlay")
    if os.geteuid() == 0:
        raise ValueError("Use the live user for HTTPS")
    for _ in range(75):
        if assigned(addresses(card), True):
            dns = subprocess.check_output(["resolvectl", "dns", card], timeout=8, text=True)
            if dns.strip().endswith(": 192.0.2.1"):
                break
        time.sleep(0.5)
    else:
        raise TimeoutError("Missing DHCP lease or DNS setting")
    if card_name(driver, "overlay") != card:
        raise ValueError("Client link changed")
    print("\nHV_LEASE_" + nonce, flush=True)
    name = "check-" + nonce + ".test"
    rows = subprocess.check_output(["getent", "ahostsv4", name], timeout=15, text=True).splitlines()
    if {line.split()[0] for line in rows} != {"192.0.2.1"}:
        raise ValueError("Wrong DNS response")
    print("\nHV_RESOLVED_" + nonce, flush=True)
    cmd = ["curl", "--disable", "--ipv4", "--http1.1", "--fail", "--silent", "--noproxy", "*",
           "--proto", "=https", "--max-time", "15", "https://" + name + ":8443/check"]
    if subprocess.run(cmd, env={}, capture_output=True, timeout=18).returncode != 60:
        raise ValueError("Expected an untrusted test certificate")
    print("\nHV_UNTRUSTED_" + nonce, flush=True)
    with tempfile.TemporaryDirectory() as temp:
        cert = Path(temp) / "peer.pem"
        cert.write_text(ssl.DER_cert_to_PEM_cert(base64.b64decode(public, validate=True)))
        data = subprocess.check_output(cmd + ["--cacert", cert], env={}, timeout=18)
        if data != nonce.encode("ascii"):
            raise ValueError("Wrong HTTPS response")
    if card_name(driver, "overlay") != card or not assigned(addresses(card), True):
        raise ValueError("Client lease changed")
    print("\nHV_HTTPS_" + nonce, flush=True)


PARTS = tuple(b"SVC" + bytes([ch]) for ch in b"ABCDEFGHIJKLMNOPQRST")
UPLOAD = {label.decode("ascii") for label in (*PARTS, b"UNPACK", b"DIGEST")}


class ServicePort(setup.SerialPort):
    """Give both guest UARTs extra time for the checked transfer."""

    upload = False

    def enter(self, step):
        self.upload = step in UPLOAD
        super().enter(step)

    def write(self, data):
        count = super().write(data)
        if self.upload:
            time.sleep(0.020)
        return count


def program(driver, nonce, public=None):
    require(driver == DRIVER and TOKEN.fullmatch(nonce), "Invalid network test")
    server = public is None
    if not server:
        require(re.fullmatch(rb"[A-Za-z0-9+/]{400,1550}={0,2}", public) and
                base64.b64encode(base64.b64decode(public, validate=True)) == public, "Invalid test certificate")
    functions = [card_name, addresses, assigned] + ([private_rule, answer, serve] if server else [request])
    source = "".join(inspect.getsource(func) for func in functions)
    args = (driver, nonce.decode("ascii"))
    if server:
        call = "serve(*" + repr(args) + ")"
    else:
        call = "request(*" + repr((*args, public.decode("ascii"))) + ")"
    return (source + call + "\n").encode("ascii")


def launch(console, driver, nonce, public=None):
    # Check all the bytes as the ordinary user before any elevated command.
    # The certificate is public. The private key stays on the server.
    source = program(driver, nonce, public)
    link.transfer(console, source, PARTS)
    server = public is None
    console.phase = "serve" if server else "request"
    command = b"sudo -n timeout 570" if server else b"timeout 175"
    console.send(command + b" python3 -I - <<<\"$pair_code\" || printf '\\nHV_%s\\n' FAILURE")


def begin(server, driver):
    nonce = secrets.token_hex(16).encode("ascii")
    launch(server, driver, nonce)
    # sudo can add a second terminal to the serial console. Either or
    # both terminals can turn a line feed into a carriage return and line feed.
    cert = server.expect(rb"(?:^|[\r\n])HV_CERT_" + nonce + rb" ([A-Za-z0-9+/=]{400,1552})\r{0,2}\n")[1]
    return nonce, cert


def finish(server, client, driver, nonce, cert):
    require(server is not client, "Two guests required")
    launch(client, driver, nonce, cert)
    for stage in (b"LEASE", b"RESOLVED", b"UNTRUSTED", b"HTTPS"):
        client.expect(rb"(?:^|[\r\n])HV_" + stage + b"_" + nonce + rb"\r?\n")
    server.expect(rb"(?:^|[\r\n])HV_SERVED_" + nonce + rb"\r{0,2}\n")
    client.expect(setup.PROMPT)
    server.expect(setup.PROMPT)
    server.check(b"ISOLATED", setup.OWNER + b" && sudo -k && ! sudo -n true 2>/dev/null && sync")
    client.check(b"ISOLATED", DISKLESS + b" && ! sudo -n true 2>/dev/null")


def login(server, password):
    server.expect(rb"blasto login: ")
    server.send(b"blasto")
    server.expect(rb"Password: ")
    server.send(password)
    server.ready()
    server.check(b"PLATFORM", link.PLATFORM)
    server.check(b"DISK", setup.DISK % (4 * 1024**3))
    server.check(b"DRIVER", setup.SCSI)
    setup.owner(server, password, "installed")


def check_client(client):
    client.ready()
    client.check(b"PLATFORM", link.PLATFORM)
    client.check(b"OPTICAL", OPTICAL)
    client.check(b"DISKLESS", DISKLESS)
    link.live_checks(client)
    client.check(b"LIMITED", b"test -x /usr/lib/blasto-live/action && ! sudo -n true 2>/dev/null")


def console(port, boot):
    return setup.InstallConsole(ServicePort(port, boot, None), secrets.token_hex(16).encode("ascii"))


def drive(first, second, commands, responses):
    """Only fixed stage names cross the supervisor pipes. Keep credentials here."""
    require(first != second and NAME.fullmatch(first) and NAME.fullmatch(second), "Select two new VMs.")
    secret = secrets.token_hex(24).encode("ascii")
    require(commands.readline() == "install\n", "Expected the isolated installer")
    with connect(first) as disk:
        setup.trial(console(disk, "install"), "install", secret, None)
    print("verified install", file=responses, flush=True)
    require(commands.readline() == "server\n", "Expected an installed owner")
    with connect(first) as port:
        server = console(port, "installed")
        login(server, secret)
        nonce, cert = begin(server, DRIVER)
        print("verified server", file=responses, flush=True)
        require(commands.readline() == "client\n", "Start the live guest after the server")
        with connect(second) as live:
            client = console(live, "install")
            check_client(client)
            finish(server, client, DRIVER, nonce, cert)
    print("verified client", file=responses, flush=True)


if __name__ == "__main__":
    try:
        require(os.name == "nt" and selection(os.environ)["trial"] == "core-services" and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", os.environ.get("BLASTO_LOCAL_FOLDER", "")) and
                len(sys.argv) == 3, "Select the local services job")
        drive(sys.argv[1], sys.argv[2], sys.stdin, sys.stdout)
    except (OSError, ValueError):
        sys.exit("Incomplete private guest service check.")
