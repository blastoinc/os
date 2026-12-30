"""Keep the disposable Hyper-V guest password in memory across five boots."""
import os
from pathlib import Path
import re
import secrets
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_console import Console, LIVE, NAME, OPTICAL, PLATFORM, connect
from hyperv_exchange import require
from hyperv_local_live import selection

SEQUENCE = ("install", "installed", "unchanged", "recover", "restored")
KEY = rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"
UUID = rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
FAIL = b" || printf '\\nHV_%s\\n' FAILURE"
DISK = (b'rows=$(lsblk -bdnr -o NAME,TYPE,SIZE) && '
        b'test "$(awk \'$2=="disk" { print $1, $3 }\' <<<"$rows")" = "sda 4294967296" && '
        b'test "$(cat /sys/block/sda/queue/logical_block_size)" = 512 && '
        b'test "$(cat /sys/block/sda/removable /sys/block/sda/ro | xargs)" = "0 0"')
SCSI = (b'read -r vendor </sys/block/sda/device/vendor && test "$vendor" = Msft && '
        b'read -r model </sys/block/sda/device/model && test "$model" = "Virtual Disk" && '
        b'p=$(readlink -f /sys/class/block/sda/device) && host=${p%/target*} && '
        b'test "$(readlink -f "$host/../driver")" = /sys/bus/vmbus/drivers/hv_storvsc && '
        b'test "$(cat /sys/class/scsi_host/${host##*/}/proc_name)" = storvsc_host')
UNTOUCHED = (b'test "$(lsblk -nrpo NAME /dev/sda)" = /dev/sda && '
             b"awk 'NF>=15 && $5+$6+$7+$12+$13+$14==0 { ok=1 } END { exit !ok }' /sys/block/sda/stat")
PREVIEW = (b'report=$(blasto-guest) && grep -Fxq "Blasto OS | core | amd64 | VM microsoft" <<<"$report" && '
           b'grep -Fxq "Boot | uefi | optical" <<<"$report" && '
           b'grep -Fxq "Disk | no partitions seen | hv_storvsc | 4096 MiB | 512 byte sectors" <<<"$report" && '
           b'grep -Fq "[preview]" <<<"$report"')
TITLE = b"Blasto OS Core  |  /dev/sda  |  Virtual Disk  |  4096 MiB"
OWNER = (b'test ! -b /dev/sr0 && test ! -e /usr/bin/blasto-install && '
         b'test ! -e /etc/sudoers.d/blasto-live && test ! -e /usr/lib/blasto-live && '
         b'test "$(findmnt -nro SOURCE,FSTYPE -M /)" = "/dev/sda2[/@root] btrfs" && '
         b'test "$(findmnt -nro SOURCE,FSTYPE -M /boot/efi)" = "/dev/sda1 vfat" && '
         b'test "$(findmnt -nro FSROOT -M /home)" = /@home && '
         b'test "$(findmnt -nro FSROOT -M /var/log)" = /@log && '
         b'test -x /usr/sbin/blasto-checkpoint && audit=$(dpkg --audit) && test -z "$audit"')
PERSIST = {
    "installed": (b'test ! -e "$HOME/hv-test" && test ! -e /var/tmp/hv-test && '
                  b'printf saved >"$HOME/hv-test" && printf changed >/var/tmp/hv-test && sync'),
    "unchanged": b'test "$(cat "$HOME/hv-test")" = saved && test "$(cat /var/tmp/hv-test)" = changed',
    "restored": b'test "$(cat "$HOME/hv-test")" = saved && test ! -e /var/tmp/hv-test',
}


# Only these labels may cross the failure reporting channel. Never copy guest
# data or a process error message to the Actions log.
CHECKS = frozenset(("PLATFORM", "DISK", "DRIVER", "DVD", "SOURCE", "OPTICAL", "LIVE",
                    "PREVIEW", "BLANK", "NOCHANGE", "OWNER", "STATE", "SYNC"))
PROMPT = rb"(?:^|[\r\n])(?:\x1b\[\?2004h)?blasto@[a-zA-Z0-9_.-]{1,64}:~\$ "
STEPS = CHECKS | {label + suffix for label in CHECKS for suffix in ("-reply", "-prompt")} | frozenset((
    "connect", "login", "serial", "passphrase", "ready", "prompt", "SILENT", "quiet-reply", "SILENT-prompt",
    "target", "instructions", "confirmation", "cancelled", "cancelled-prompt",
    "password", "repeat", "checkpoint", "finish", "finish-prompt", "sudo",
    "privilege", "privilege-prompt", "checkpoints", "match", "match-prompt", "restore", "challenge",
    "rolled-back", "ack", "guest",
))
SIGNALS = {("BLASTO_STEP " + boot + " " + step).encode("ascii"): boot + " " + step
           for boot in SEQUENCE for step in STEPS}


def notify(status, boot, step):
    require(boot in SEQUENCE and step in STEPS, "Unexpected progress label")
    if status is not None:
        print("BLASTO_STEP", boot, step, file=status, flush=True)


def failure_hint(data):
    for line in reversed(data.splitlines()):
        if line in SIGNALS:
            return "Last installation step " + SIGNALS[line]
    return "No installation step received"


class SerialPort:
    """Leave framing to Console. Pace input to the virtual serial port."""

    def __init__(self, stream, boot, status):
        self.stream, self.boot, self.status = stream, boot, status
        self.last = None
        self.received = False

    def enter(self, step):
        label = step if step in STEPS else "guest"
        if label != self.last:
            notify(self.status, self.boot, label)
            self.last = label

    def read(self, size):
        data = self.stream.read(size)
        if data and not self.received:
            notify(self.status, self.boot, "serial")
            self.received = True
            # The first bytes can contain a failure or only part of a prompt.
            # Keep the active check visible even when there is no further I/O.
            if self.last is not None:
                notify(self.status, self.boot, self.last)
        return data

    def write(self, data):
        # Let the guest drain even a single-byte receive register.
        count = self.stream.write(data[:1])
        require(len(data) > 0 and count == 1, "Short serial write")
        time.sleep(0.010)
        return count

    def flush(self):
        self.stream.flush()


class InstallConsole(Console):
    """Label each check before a write or a search of already buffered data."""

    def send(self, line):
        self.stream.enter(self.phase)
        return super().send(line)

    def expect(self, pattern):
        if self.phase == "SILENT":
            self.phase = "quiet-reply"
        elif self.phase in CHECKS:
            self.phase += "-reply"
        self.stream.enter(self.phase)
        return super().expect(pattern)

    def shell(self, step):
        self.phase = step + "-prompt"
        self.expect(PROMPT)

    def check(self, label, command):
        super().check(label, command)
        # A response identifies the check. Wait for Bash to accept new input.
        self.shell(label.decode("ascii"))

    def recovery_sync(self):
        # The confirmed restore already asked the same shell to sync. Stop
        # on an early prompt or stale reply. Never submit a second restore.
        self.stream.enter("SYNC")
        self.phase = "SYNC"
        result = self.expect(rb"(?:^|[\r\n])HV_SYNC_([^\r\n]*)\r?\n|" + PROMPT)
        require(result[1] == self.nonce, "Missing recovery sync response.")
        self.shell("SYNC")

    def ready(self):
        # The profile prints the banner before Bash finishes login startup.
        # Wait for this account's initial prompt before typing into the UART.
        self.expect(rb"(?:^|[\r\n])BLASTO_CONSOLE_READY\r?\n")
        self.phase = "prompt"
        self.expect(PROMPT)
        self.check(b"SILENT", b"stty -echo && export TERM=dumb")


def optical(session):
    # Keep the diskless probe and the installation trial on the same checks.
    device, readonly, source, backing = OPTICAL.split(b" && ", 3)
    session.check(b"DVD", device + b" && " + readonly)
    session.check(b"SOURCE", source)
    session.check(b"OPTICAL", backing)


def offer(session):
    session.phase = "target"
    session.send(b"blasto-install" + FAIL)
    session.expect(re.escape(TITLE) + rb"\r?\n")
    session.phase = "instructions"
    session.expect(rb"Type the following phrase to begin\. Press Enter to cancel\.\r?\n")
    session.phase = "confirmation"
    return session.expect(rb"^(INSTALL sda [a-f0-9]{8})\r?\n> ")[1]


def install(session, password):
    session.check(b"PREVIEW", PREVIEW)
    session.check(b"BLANK", UNTOUCHED)
    first = offer(session)
    session.send(b"")
    session.phase = "cancelled"
    session.expect(rb"Cancelled\. No changes made\.")
    session.shell("cancelled")
    session.check(b"NOCHANGE", UNTOUCHED)
    require(offer(session) == first, "Target changed after cancellation.")
    session.send(first)
    session.phase = "password"
    session.expect(rb"Local password for blasto \(blank cancels\): ")
    session.send(password)
    session.phase = "repeat"
    session.expect(rb"Repeat the local password: ")
    session.send(password)
    session.phase = "checkpoint"
    key = session.expect(rb"Installed on /dev/sda\. Read-only checkpoint (" + KEY + rb")\.")[1]
    session.phase = "finish"
    session.expect(rb"eject the ISO and start the VM from its virtual disk\.")
    session.shell("finish")
    return key


def recover(session, key):
    require(re.fullmatch(KEY, key), "Unexpected checkpoint.")
    session.phase = "checkpoints"
    session.send(b"blasto-install --checkpoints" + FAIL)
    disk = session.expect(rb"Offline disk /dev/sda \| (" + UUID + rb")\r?\n")[1]
    session.phase = "match"
    session.expect(rb"(?:^|[\r\n])" + key + rb"  [0-9]")
    session.shell("match")
    answer = b"RESTORE " + disk + b" " + key
    for response in (b"", answer):
        session.phase = "restore"
        command = b"blasto-install --restore " + key
        if response:
            # Queue the flush before entering the installer. No serial
            # command is needed between rollback and the sync response.
            command += b" && sync && printf '\\nHV_%s_%s\\n' SYNC " + session.nonce
        session.send(command + FAIL)
        session.expect(rb"Type the following phrase to restore\. Press Enter to cancel\.\r?\n")
        session.phase = "challenge"
        session.expect(rb"^" + re.escape(answer) + rb"\r?\n> ")
        session.send(response)
        if not response:
            session.phase = "cancelled"
            session.expect(rb"Cancelled\. No changes made\.")
            session.shell("cancelled")
    session.phase = "rolled-back"
    session.expect(rb"previous root is retained as @failed-" + KEY)
    session.phase = "finish"
    session.expect(rb"eject the ISO and verify the restored system\.")
    session.recovery_sync()


def owner(session, password, phase):
    session.check(b"OWNER", OWNER)
    session.phase = "sudo"
    session.send(b"sudo -k && ! sudo -n true 2>/dev/null && sudo -p 'HV_AUTH ' -v && "
                 b"sudo -n true && printf '\\nHV_%s_%s\\n' ADMIN " + session.nonce + FAIL)
    session.expect(rb"HV_AUTH ")
    session.send(password)
    session.phase = "privilege"
    session.expect(rb"[\r\n]HV_ADMIN_" + session.nonce + rb"\r?\n")
    session.shell("privilege")
    session.check(b"STATE", PERSIST[phase])


def trial(session, phase, password, key):
    require(phase in SEQUENCE and (key is None if phase == "install" else re.fullmatch(KEY, key or b"")),
            "Missing checkpoint or unexpected phase.")
    if phase in PERSIST:
        session.expect(rb"blasto login: ")
        session.send(b"blasto")
        session.phase = "passphrase"
        session.expect(rb"Password: ")
        session.send(password)
    session.phase = "ready"
    session.ready()
    session.check(b"PLATFORM", PLATFORM)
    session.check(b"DISK", DISK)
    session.check(b"DRIVER", SCSI)
    if phase in PERSIST:
        owner(session, password, phase)
    else:
        optical(session)
        session.check(b"LIVE", LIVE)
        if phase == "install":
            key = install(session, password)
        else:
            recover(session, key)
    if phase != "recover":
        session.check(b"SYNC", b"sync")
    return key


def drive(name, requests, results, *, status=None):
    password = secrets.token_hex(24).encode()
    checkpoint = None
    for phase in SEQUENCE:
        require(requests.readline() == phase + "\n", "Unexpected session request.")
        notify(status, phase, "connect")
        with connect(name) as stream:
            port = SerialPort(stream, phase, status)
            session = InstallConsole(port, secrets.token_hex(16).encode())
            try:
                checkpoint = trial(session, phase, password, checkpoint)
            except (OSError, ValueError):
                raise ValueError("The guest did not complete the installation check.") from None
        notify(status, phase, "ack")
        print("verified " + phase, file=results, flush=True)


if __name__ == "__main__":
    try:
        ctx = selection(os.environ)
        require(os.name == "nt" and ctx["trial"] == "core-install" and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", os.environ.get("BLASTO_LOCAL_FOLDER", "")) and
                len(sys.argv) == 2 and NAME.fullmatch(sys.argv[1]),
                "Use the manual Core installation job.")
        drive(sys.argv[1], sys.stdin, sys.stdout, status=sys.stderr)
    except (OSError, ValueError) as exc:
        sys.exit("Core installation check failed. " +
                 (str(exc) if isinstance(exc, ValueError) else type(exc).__name__))
