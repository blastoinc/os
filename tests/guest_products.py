"""QEMU HTTPS delivery fixture using only the restricted user-mode network."""
from contextlib import contextmanager
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
from product_feed import Catalog
from stack import checksum, regular, require

HOST = "10.0.2.100:9443"
URL = "https://" + HOST + "/test"


def prepare(arch):
    source = ROOT / "out" / ("fixture-tls-" + arch)
    source.mkdir()
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", source / "server.key", "-out", source / "server.pem",
                    "-days", "2", "-subj", "/CN=Isolated OS test only",
                    "-addext", "subjectAltName=IP:10.0.2.100"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   check=True, timeout=60)


def devices(reader):
    require(re.fullmatch(r"/tmp/blasto-apps-[a-z0-9_]+/serve\.py", str(reader)),
            "Unexpected download test server")
    return ["-netdev", "user,id=products,ipv6=off,restrict=on,"
            f"guestfwd=tcp:{HOST}-cmd:/usr/bin/python3 -IS {reader}", "-device",
            "virtio-net-pci,netdev=products,romfile=,mac=52:54:00:ba:57:11"]


@contextmanager
def service(arch):
    """Use a private socket per connection. No forwarding to the host or internet."""
    public = ROOT / "out" / ("delivery-" + arch)
    tls = ROOT / "out" / ("fixture-tls-" + arch)
    approved = Catalog.load(public / "products.json", arch)
    require(approved.url == URL, "Use the isolated fixture address.")
    with TemporaryDirectory(dir="/tmp", prefix="blasto-apps-") as tmp:
        root = Path(tmp)
        (root / "downloads").mkdir()
        for name in ("server.pem", "server.key"):
            shutil.copyfile(regular(tls / name), root / name)
            (root / name).chmod(0o600)
        for pin in approved.entries.values():
            name = pin.digest + ".deb"
            file = public / "downloads" / name
            require(pin.size <= 4 * 1024**2 and checksum(file) == pin.digest, "Changed fixture package.")
            shutil.copyfile(file, root / "downloads" / name)
        shutil.copyfile(ROOT / "tests/product_https.py", root / "serve.py")
        yield Fixture(root, approved)


class Fixture:
    def __init__(self, root, catalog):
        self.root = root
        self.catalog = catalog
        self.reader = root / "serve.py"
        self.initial = [*catalog.entries["core"].libraries, "core"]
        self.selected = ["vibe"] if catalog.arch == "amd64" else ["vibe", "pulse"]

    def check(self, names):
        requests = self.root / "requests"
        actual = requests.read_text().splitlines() if requests.exists() else []
        expected = [self.catalog.entries[n].digest + ".deb" for n in names]
        require(actual == expected, f"Unexpected product traffic. Expected {len(names)}, got {len(actual)}.")

    def before(self, console, failure):
        # A preview and a shortcut must not contact the download host.
        console.send(b"blasto-install --preview --app vibe | grep -Fq 'Blasto Core required.' && "
                     b"blasto-install --preview --link vibe | grep -Fq 'product information link' && "
                     b"printf 'BLASTO_%s_OK\\n' PREVIEW" + failure)
        console.wait(b"BLASTO_PREVIEW_OK")
        self.check([])
        print("Offline preview and product links made no requests", flush=True)

    def login(self, console, phase, failure):
        command = b"sudo -n /usr/bin/blasto-products"
        finish = b" && printf 'BLASTO_%s_OK\\n' CLIENTS" + failure
        clients = b"test ! -e /usr/share/doc/vibe-desktop/fixture && test ! -e /usr/share/doc/pulse-desktop/fixture"
        console.send(clients + b" && blasto-products --review | grep -qF 'Command Center' && "
                     b"test -x /usr/bin/blasto-stack && test -r /usr/local/share/applications/blasto-products.desktop && "
                     b"printf 'BLASTO_%s_OK\\n' DEFERRED" + failure)
        console.wait(b"BLASTO_DEFERRED_OK")
        if phase == "installed":
            self.check(self.initial)
            # Decline the service stack. The test CLI must never start.
            console.send(command + finish)
            if self.catalog.development:
                console.wait(b"UNSIGNED DEVELOPMENT BUILD")
            console.wait(b"Full service stack")
            console.wait(b"SET UP SERVICES to start Stack Installer > ")
            console.send(b"")
            console.wait(b"Cancelled. No services or desktop apps started.")
            console.wait(b"BLASTO_CLIENTS_OK")
            self.check(self.initial)
            # A cancellation in Stack Installer must not unlock any client.
            console.send(b"! " + command + finish)
            console.wait(b"SET UP SERVICES to start Stack Installer > ")
            console.send(b"SET UP SERVICES")
            console.wait(b"BLASTO_TEST_STACK_PROMPT")
            console.send(b"cancel")
            console.wait(b"No clients downloaded")
            console.wait(b"BLASTO_CLIENTS_OK")
            self.check(self.initial)
            print("Separate consent and upstream cancellation verified", flush=True)
            # A browser handoff can exit successfully without completing Core.
            console.send(b"! " + command + finish)
            console.wait(b"SET UP SERVICES to start Stack Installer > ")
            console.send(b"SET UP SERVICES")
            console.wait(b"BLASTO_TEST_STACK_PROMPT")
            console.send(b"signup-only")
            console.wait(b"BLASTO_TEST_HANDOFF")
            console.wait(b"Core setup pending")
            console.wait(b"No clients downloaded")
            console.wait(b"BLASTO_CLIENTS_OK")
            console.send(b"test ! -e /home/.blasto-service-completed && " + clients +
                         b" && printf 'BLASTO_%s_OK\\n' PENDING" + failure)
            console.wait(b"BLASTO_PENDING_OK")
            self.check(self.initial)
            print("Browser handoff left Core pending without a receipt or client request", flush=True)
            # Simulate a service success followed by one missing client.
            file = self.root / "downloads" / (self.catalog.entries[self.selected[0]].digest + ".deb")
            hidden = self.root / "hidden"
            file.rename(hidden)
            try:
                console.send(b"! " + command + finish)
                console.wait(b"SET UP SERVICES to start Stack Installer > ")
                console.send(b"SET UP SERVICES")
                console.wait(b"BLASTO_TEST_STACK_PROMPT")
                console.send(b"fixture-only")
                console.wait(b"BLASTO_TEST_STACK_OK")
                console.wait(b"Download failed")
                console.wait(b"BLASTO_CLIENTS_OK")
            finally:
                hidden.rename(file)
            self.check(self.initial + self.selected[:1])
            print("Client failure kept service completion for retry", flush=True)
        # Reopening setup after a failed download or rollback must never
        # silently repeat the provisioning process.
        console.send(command + finish)
        console.wait(b"INSTALL APPS to resume the selected downloads > ")
        console.send(b"INSTALL APPS")
        console.wait(rb"Blasto checkpoint [0-9]{8}T[0-9]{6}Z-[a-f0-9]{12} verified")
        console.wait(b"BLASTO_CLIENTS_OK")
        repeats = 1 if phase == "installed" else 2
        expected = self.initial + self.selected[:1] + self.selected * repeats
        self.check(expected)
        # Another retry should recognize every installed client in the guest
        # database without redeploying services or fetching anything.
        console.send(command + finish)
        console.wait(b"INSTALL APPS to resume the selected downloads > ")
        console.send(b"INSTALL APPS")
        console.wait(b"Blasto setup finished.")
        console.wait(b"BLASTO_CLIENTS_OK")
        self.check(expected)
        if phase == "installed":
            # Reproduce a saved result with no OS receipt on this disposable guest only.
            receipt = b"/home/.blasto-service-completed"
            backup = b"/home/.blasto-test-completed"
            console.send(b'test -d "$HOME/.blasto-test-result" && test -f ' + receipt + b" && test ! -e " + backup +
                         b" && sudo -n mv -n " + receipt + b" " + backup + b" && test ! -e " + receipt +
                         b" && printf 'BLASTO_%s_OK\\n' INTERRUPTED" + failure)
            console.wait(b"BLASTO_INTERRUPTED_OK")
            for response in (b"", b"USE SAVED SETUP"):
                console.send(command + finish)
                console.wait(b"SET UP SERVICES to start Stack Installer > ")
                console.send(b"SET UP SERVICES")
                console.wait(b"USE SAVED SETUP to continue with the selections above > ")
                console.send(response)
                console.wait(b"Blasto setup finished." if response else b"Cancelled. No services or desktop apps started.")
                console.wait(b"BLASTO_CLIENTS_OK")
                self.check(expected)
                check = b"sudo -n cmp -s " + receipt + b" " + backup if response else b"test ! -e " + receipt
                console.send(check + b" && printf 'BLASTO_%s_OK\\n' SAVED" + failure)
                console.wait(b"BLASTO_SAVED_OK")
            print("Saved setup required consent and recovered without a second installation", flush=True)
        require(b"BLASTO_FIXTURE_PRIVATE" not in console.log.getvalue() and
                b"BLASTO_FIXTURE_DIAGNOSTIC" not in console.log.getvalue(),
                "Stack Installer result output reached the console")
        print(phase, "verified service consent, selected HTTPS downloads and a retry with no requests", flush=True)


class Outage:
    """Fail two real preflights, then install just the OS on the same virtual disk."""

    def __init__(self, fixture, password, gui):
        self.catalog = fixture.catalog
        self.gui = gui
        self.fixture = fixture
        self.reader = fixture.reader
        self.password = password

    def before(self, console, failure):
        fixture = self.fixture
        fixture.before(console, failure)
        pin = fixture.catalog.entries["core"]
        # Only modify disposable copies inside the isolated fixture service.
        self.installer = fixture.root / "downloads" / (pin.digest + ".deb")
        self.installer.rename(fixture.root / "held-back")
        if not self.gui:
            self.reject(console, failure, b"Download failed")
            self.refused("missing")
            self.reject(console, failure, b"Product checksum mismatch")
            self.refused("changed")

    def refused(self, reason):
        if reason == "missing":
            self.fixture.check(self.fixture.initial)
            self.installer.write_bytes(b"x" * self.catalog.entries["core"].size)
            print("Missing Stack Installer refused. Retrying with an altered test copy.", flush=True)
        else:
            assert reason == "changed"
            self.fixture.check(self.fixture.initial * 2)
            self.reader = None  # All subsequent boots must have no network device.
            print("Altered Stack Installer refused. Continuing with the offline base.", flush=True)

    def reject(self, console, failure, message):
        console.send(b"! blasto-install --app vibe && printf 'BLASTO_%s_OK\\n' REFUSED" + failure)
        console.wait(b"Blasto Core required.")
        if self.fixture.catalog.development:
            console.wait(b"UNSIGNED DEVELOPMENT BUILD")
            console.wait(b"Type DEV to allow unsigned development packages")
            console.send(b"DEV")
        phrase = console.wait(rb"(?:^|[\r\n])(INSTALL vda [0-9a-f]{8})\r?\n").group(1)
        console.send(phrase)
        console.wait(rb"Local password for blasto .*: ")
        console.send(self.password)
        console.wait(b"Repeat the local password: ")
        console.send(self.password)
        console.wait(message)
        console.wait(b"Disk unchanged.")
        console.wait(b"BLASTO_REFUSED_OK")
        # Check completed writes, sectors written, discard counts and discarded
        # sectors since this VM booted. The test disk is new and dedicated.
        console.send(b"test ! -e /dev/vda1 && awk 'NF >= 14 && !$5 && !$7 && !$12 && !$14 "
                     b"{ok=1} END {exit !ok}' /sys/block/vda/stat && "
                     b"blasto-install --preview >/dev/null && printf 'BLASTO_%s_OK\\n' UNTOUCHED" + failure)
        console.wait(b"BLASTO_UNTOUCHED_OK")

    def login(self, console, phase, failure):
        self.fixture.check(self.fixture.initial * 2)
        console.send(b'test "$(ls /sys/class/net)" = lo && test ! -e /usr/bin/blasto-stack && '
                     b'test ! -e /usr/bin/blasto-products && test ! -e /usr/lib/blasto-products && '
                     b'test ! -e /usr/local/share/applications/blasto-products.desktop && '
                     b'test ! -e /home/.blasto-service-completed && '
                     b"printf 'BLASTO_%s_OK\\n' BASE" + failure)
        console.wait(b"BLASTO_BASE_OK")
        print(phase, "offline base without product tools or pending services", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("amd64", "arm64") or os.geteuid() == 0:
        sys.exit("Use a regular account and one CPU.")
    os.umask(0o077)
    prepare(sys.argv[1])
