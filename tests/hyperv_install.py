"""Keep the disposable Hyper-V guest password in memory across five boots."""
import os
from pathlib import Path
import re
import secrets
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_console import Console, LIVE, NAME, OPTICAL, PLATFORM, PROMPT, PacedPort, connect
from hyperv_exchange import require
from hyperv_local_live import selection
from hyperv_session import PICKER

SEQUENCE = ("install", "installed", "unchanged", "recover", "restored")
KEY = rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"
UUID = rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
FAIL = b" || printf '\\nHV_%s\\n' FAILURE"
DISK = (b'rows=$(lsblk -bdnr -o NAME,TYPE,SIZE) && '
        b'test "$(awk \'$2=="disk" { print $1, $3 }\' <<<"$rows")" = "sda %d" && '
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
SYSTEM = (b'test ! -e /usr/bin/blasto-install && '
         b'test ! -e /etc/sudoers.d/blasto-live && test ! -e /usr/lib/blasto-live && '
         b'test "$(findmnt -nro SOURCE,FSTYPE -M /)" = "/dev/sda2[/@root] btrfs" && '
         b'test "$(findmnt -nro SOURCE,FSTYPE -M /boot/efi)" = "/dev/sda1 vfat" && '
         b'test "$(findmnt -nro FSROOT -M /home)" = /@home && '
         b'test "$(findmnt -nro FSROOT -M /var/log)" = /@log && '
         b'test -x /usr/sbin/blasto-checkpoint && audit=$(dpkg --audit) && test -z "$audit"')
OWNER = b'test ! -b /dev/sr0 && ' + SYSTEM
PERSIST = {
    "installed": (b'test ! -e "$HOME/hv-test" && test ! -e /var/tmp/hv-test && '
                  b'printf saved >"$HOME/hv-test" && printf changed >/var/tmp/hv-test && sync'),
    "unchanged": b'test "$(cat "$HOME/hv-test")" = saved && test "$(cat /var/tmp/hv-test)" = changed',
    "restored": b'test "$(cat "$HOME/hv-test")" = saved && test ! -e /var/tmp/hv-test',
}


# Only these labels may cross the failure reporting channel. Never copy guest
# data or a process error message to the Actions log.
GUI_UPLOAD = frozenset("GUI" + part for part in "ABCDEFGH") | {"GUICOPY", "GUIHASH", "GUIRECHECK"}
DISK_IO = frozenset(("BEFOREIO", "AFTERIO"))
LAYOUT = frozenset(("ARMGUI", "ARMRETRY", "ARMCANCEL", "ARMCONFIRM", "KEYS", "REKEYS",
                    "PREVIEW", "BLANK", "NOCHANGE", "RECHECK", "PRIVATE", "REPRIVATE"))
LAYOUT_SEND = {tag + "-send" for tag in LAYOUT}
RESTORE_CHECKS = frozenset(("CANCELKEYS", "WAITDISK", "HOLDKEY", "CANCELQUIET",
                            "CONFIRMKEYS", "WAITAGAIN", "VERIFYKEY", "CONFIRMQUIET"))
LAYOUT_WAIT = {tag + suffix for tag in LAYOUT | RESTORE_CHECKS for suffix in ("-reply", "-prompt")}
# Only a fresh reply and the following shell prompt can authorize a key.
TTY_CHECKS = frozenset(("TTYNAME", "TTYPASS"))
LAYOUT_WAIT |= {tag + suffix for tag in TTY_CHECKS | {"LXQT"} for suffix in ("-reply", "-prompt")}
LAYOUT_ORDER = {phase + "-order" for phase in LAYOUT_WAIT}
DISK_RESULTS = {name + "-" + action for name in DISK_IO for action in ("format", "checksum", "writes", "discards")}
RESTORE_STEPS = frozenset("restore-" + attempt + suffix for attempt in ("cancel", "confirm")
                          for suffix in ("", "-disk", "-key", "-instructions", "-challenge"))
# Terminal handoffs, restore replies and the initial LXQt check can coincide
# with a busy guest. The pipe cannot acknowledge individual keys.
OWNER_WRITES = frozenset(("welcome", "welcome-prompt", "browser"))
SLOW_WRITES = TTY_CHECKS | frozenset(("LXQT", "ARMGUI-send", "ARMRETRY-send", "ARMCANCEL-send", "ARMCONFIRM-send",
                        "restore-cancel", "restore-confirm", "restore-cancel-challenge", "restore-confirm-challenge"))
# Both the Core package test and the Desktop shortcut test drive Common Apps.
# Pace their verification commands, choices and confirmation keys alike.
APP_CHECKS = frozenset(("ORIGINAL", "DISC", "SELECT", "ABSENT", "CANCELLED", "PRESENT",
                        "DETACH", "RESTORED", "SHORTCUT", "FINAL"))
APP_MENUS = set(PICKER) | {action + "-" + step for action, steps in PICKER.items() for step in steps}
APP_SEND = {"app-" + tag for tag in APP_CHECKS | APP_MENUS}
APP_WAIT = {tag + suffix for tag in APP_CHECKS for suffix in ("-reply", "-prompt")} | {"apps-prompt"}
CHECKS = LAYOUT | RESTORE_CHECKS | DISK_IO | GUI_UPLOAD | APP_CHECKS | TTY_CHECKS | frozenset(("PLATFORM", "DISK", "DRIVER", "DVD", "SOURCE", "OPTICAL", "LIVE",
                    "PREVIEW", "BLANK", "NOCHANGE", "OWNER", "STATE", "SYNC",
                    "SESSION", "RECHECK", "DESKTOP", "LXQT"))
QUIET_STEPS = frozenset(action + "-" + step for action in ("mute", "term", "silent")
                        for step in ("send", "read", "prompt"))
STEPS = {"setup-" + kind for kind in ("pending", "closed", "line", "bracket", "escape", "control",
                                      "extended", "echo", "pipe", "send")}
STEPS |= {tag + "-pending" for tag in TTY_CHECKS}
STEPS |= APP_SEND | APP_MENUS | {phase + "-order" for phase in APP_WAIT | APP_MENUS}
STEPS |= LAYOUT_SEND | LAYOUT_ORDER | RESTORE_STEPS | DISK_RESULTS | QUIET_STEPS | {"settle"} | CHECKS
STEPS |= {label + suffix for label in CHECKS for suffix in ("-reply", "-prompt")} | frozenset((
    "connect", "login", "serial", "passphrase", "ready", "prompt", "SILENT", "quiet-reply", "SILENT-prompt",
    "target", "instructions", "confirmation", "cancelled", "cancelled-prompt",
    "password", "repeat", "checkpoint", "finish", "finish-prompt", "sudo",
    "listing-start", "listing-limit", "listing-notice", "listing-rescue", "listing-volume",
    "listing-read", "listing-format", "listing-clock", "listing-disk", "listing-entry",
    "privilege", "privilege-prompt", "checkpoints", "match", "match-prompt", "restore", "challenge",
    "installer", "LXQT-settle", "browser", "browser-prompt", "welcome", "welcome-prompt", "apps-prompt",
    "rolled-back", "ack", "guest",
))
# A subsequent write can change the active step before CheckedKeys notices
# leftover data. Keep only the name of the last public prompt. Never log
# any part of the guest buffer, including its first byte or its length.
PENDING = {tag + "-prompt": tag + "-pending"
           for tag in LAYOUT | RESTORE_CHECKS | DISK_IO | GUI_UPLOAD}
STEPS |= set(PENDING.values())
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


class SerialPort(PacedPort):
    """Leave framing to Console. Pace input to the virtual serial port."""

    def __init__(self, stream, boot, status):
        super().__init__(stream)
        self.boot, self.status = boot, status
        self.last = None
        self.received = False
        self.pending = "setup-pending"

    def enter(self, step):
        label = step if step in STEPS else "guest"
        if label.endswith("-prompt") or label == "guest":
            self.pending = PENDING.get(label, "setup-pending")
        elif label == "setup-pending":
            label = self.pending
        if label != self.last:
            notify(self.status, self.boot, label)
            self.last = label

    def write(self, data):
        written = super().write(data)
        if self.last in SLOW_WRITES or self.last in APP_SEND:
            # PacedPort already waited 10 ms. Leave 100 ms in total per byte.
            time.sleep(0.090)
        elif (self.last in GUI_UPLOAD or self.last in QUIET_STEPS or self.last in DISK_IO or
                self.last in OWNER_WRITES or
                self.last in LAYOUT_SEND or self.last in RESTORE_CHECKS or self.last in RESTORE_STEPS):
            # Allow the guest UART the same extra time as the input window test.
            time.sleep(0.020)
        return written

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


class InstallConsole(Console):
    """Label each check before a write or a search of already buffered data."""

    desktop = False
    apps = False

    def check(self, label, command):
        if self.desktop and label == b"SILENT":
            from hyperv_setup import desktop_login
            return desktop_login(self, command)
        if self.desktop and label == b"LXQT":
            # The virtual keyboard has just submitted the owner's password on tty1.
            # Keep the serial port idle during startup. The normal panel, window
            # manager, display and prompt checks still have to finish on time.
            self.stream.enter("LXQT-settle")
            time.sleep(15)
        super().check(label, command)

    def send(self, line):
        step = self.phase + "-send" if self.desktop and self.phase in LAYOUT else self.phase
        if (self.apps or self.desktop) and "app-" + self.phase in APP_SEND:
            step = "app-" + self.phase
        self.stream.enter(step)
        return super().send(line)

    def expect(self, pattern):
        if self.phase == "SILENT":
            self.phase = "quiet-reply"
        elif self.phase in CHECKS:
            self.phase += "-reply"
        self.stream.enter(self.phase)
        if (self.apps or self.desktop) and self.phase in APP_MENUS:
            # A menu match can begin at byte zero and span several lines.
            # Check everything consumed, including any text before a match.
            # Keep the original capture groups and leave later replies alone.
            conflict = PROMPT + rb"|(?:^|[\r\n])(?:HV_|> )|HV_FAILURE|Kernel panic|UEFI Interactive Shell"
            result = super().expect(pattern + b"|" + conflict)
            if re.search(conflict, result.string[:result.end()]):
                self.stream.enter(self.phase + "-order")
                raise ValueError("Unexpected app menu response.")
            return result
        app_wait = (self.apps or self.desktop) and self.phase in APP_WAIT
        if (self.desktop and self.phase in LAYOUT_WAIT) or app_wait:
            # Stop at the first response or shell prompt. Never skip a stale
            # nonce or a continuation prompt to accept a later valid reply.
            # Start a competing reply at its first byte so HV_FAILURE
            # still wins the generic failure check after a leading newline.
            # A damaged app reply can contain an extra CR. If a read
            # ends at CR, wait for one more byte before ruling out CRLF.
            end = rb"(?:\r?\n|\r(?=[^\n]))" if app_wait else rb"\r?\n"
            other = rb"(?:^|(?<=[\r\n]))(?:HV_[^\r\n]*" + end + rb"|> )"
            result = super().expect(rb"(" + pattern + rb")|" + PROMPT + b"|" + other)
            if result[1] is None:
                self.stream.enter(self.phase + "-order")
                if app_wait:
                    raise ValueError("Unexpected app check response.")
                raise ValueError("Unexpected Desktop setup response.")
            return result
        return super().expect(pattern)

    def with_sync(self, command):
        # Only queue this for the second, confirmed operation. No new input
        # should be necessary after the installer releases the terminal.
        return command + b" && sync && printf '\\nHV_%s_%s\\n' SYNC " + self.nonce

    def finish_sync(self):
        # An early shell prompt or a stale response cannot confirm a flush.
        self.stream.enter("SYNC")
        self.phase = "SYNC"
        result = self.expect(rb"(?:^|[\r\n])HV_SYNC_([^\r\n]*)\r?\n|" + PROMPT)
        require(result[1] == self.nonce, "Missing disk sync response.")
        self.shell("SYNC")


def optical(session):
    # Keep the diskless probe and the installation trial on the same checks.
    device, readonly, source, backing = OPTICAL.split(b" && ", 3)
    session.check(b"DVD", device + b" && " + readonly)
    session.check(b"SOURCE", source)
    session.check(b"OPTICAL", backing)


def offer(session, *, confirmed=False):
    session.phase = "target"
    command = b"blasto-install"
    session.send((session.with_sync(command) if confirmed else command) + FAIL)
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
    require(offer(session, confirmed=True) == first, "Target changed after cancellation.")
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
    session.finish_sync()
    return key


def checkpoint_row(session, *, enter=False):
    """Read one bounded listing row without searching for a later match."""
    from hyperv_link import CLOCK_NOTICE

    # The printable keys were checked individually. The final Enter can
    # leave a line ending. Two terminal layers may each insert a CR.
    while True:
        try:
            result = session.expect(rb"^> |" + PROMPT + rb"|^([^\n]{0,256}\n)|^[^\n]{257}")
        except (OSError, ValueError):
            session.stream.enter("listing-read")
            raise
        line = result[1]
        row = line and re.fullmatch(rb"([^\r\n]*)\r{0,2}\n", line)
        if not row:
            session.stream.enter("listing-format")
            raise ValueError("Expected a complete checkpoint row.")
        if enter and not row[1]:
            enter = False
            continue
        # Share the existing per-transaction limit with the key echo reader.
        # Only its two exact skipped clock measurements can interrupt a row boundary.
        if CLOCK_NOTICE.fullmatch(row[1] + b"\n"):
            if session.stream.clock_lines >= 16:
                session.stream.enter("listing-clock")
                raise ValueError("Too many timekeeping messages.")
            session.stream.clock_lines += 1
            continue
        return row[1]


# During the scan Linux can report loop setup and Btrfs discovery on the
# serial console. These messages do not come from the installer. Allow only
# bounded, complete notices before the tool's output has been released.
LOG_START = rb"\[ {0,4}[0-9]{1,10}\.[0-9]{6}\] "
LOOP = rb"loop[0-9]{1,4}"
VOLUME = rb"(?:" + LOOP + rb"p2|sda2)"
MOUNT_NOTICE = re.compile(
    LOG_START + rb"(?:"
    + LOOP + rb": detected capacity change from 0 to [1-9][0-9]{0,19}| "
    + LOOP + rb": p1 p2|"
    rb"BTRFS: device (?:fsid " + UUID + rb"|label BLASTO_SYSTEM) devid 1 transid [0-9]{1,20} /dev/"
    + VOLUME + rb" \([0-9]{1,5}:[0-9]{1,5}\) scanned by [a-zA-Z0-9_().-]{1,32} \([0-9]{1,8}\)|"
    rb"BTRFS info \(device " + VOLUME + rb"\): [a-z0-9][A-Za-z0-9., /:()=+_-]{0,185})"
)
UNEXPECTED = re.compile(rb"HV_|Offline disk |RESTORE |" + KEY + rb"|\b(?:warning|error|failed)\b", re.I)


# On Linux 6.12 rescue=nologreplay prevents all transactions. Btrfs sets
# fs_error to -EROFS and prints "state E" even for a healthy read-only scan.
# Never discard the state or accept arbitrary messages carrying it.
RESCUE_NOTICE = re.compile(
    LOG_START + rb"BTRFS info \(device " + LOOP + rb"p2 state E\): "
    rb"(?:disabling log replay at mount time|turning on async discard|"
    rb"enabling free space tree|last unmount of filesystem " + UUID + rb")"
)


def rescue_volume(notices):
    """Bind rescue messages to a complete read-only scan of one loop partition."""
    if not any(RESCUE_NOTICE.fullmatch(line) for line in notices):
        return None
    # Every notice already matched one of the two complete formats. Clock
    # messages have a separate allowance and never count as disk evidence.
    rows = [line.split(b"] ", 1)[1] for line in notices]
    capacity = rows.pop(0) if rows[0].startswith(b"loop") else None
    require(len(rows) in (7, 8), "Incomplete recovery scan.")
    scan, device, first, checksum, *options = rows
    match = re.fullmatch(rb" (" + LOOP + rb"): p1 p2", scan)
    require(match and (not capacity or capacity.startswith(match[1] + b": detected capacity change ")),
            "Unexpected recovery partitions.")
    part = match[1] + b"p2"
    info = b"BTRFS info (device " + part
    opened = re.fullmatch(re.escape(info + b"): first mount of filesystem ") + rb"(" + UUID + rb")", first)
    require(opened, "Missing first Btrfs mount.")
    volume = opened[1]
    require(device.startswith((b"BTRFS: device label BLASTO_SYSTEM devid 1 ",
                               b"BTRFS: device fsid " + volume + b" devid 1 ")) and
            b" /dev/" + part + b" (" in device, "Unexpected Btrfs device.")
    require(re.fullmatch(re.escape(info + b"): using crc32c ") +
                         rb"\(crc32c[a-zA-Z0-9_.+-]{0,26}\) checksum algorithm", checksum),
            "Unexpected Btrfs checksum algorithm.")
    prefix = info + b" state E): "
    expected = [prefix + b"disabling log replay at mount time",
                prefix + b"enabling free space tree",
                prefix + b"last unmount of filesystem " + volume]
    if len(options) == 4:
        expected.insert(1, prefix + b"turning on async discard")
    require(options == expected, "Unexpected Btrfs rescue sequence.")
    return volume


def listing_command(token):
    # Send one public line with checked echo. Collect only the unprivileged
    # CLI's output, including errors, in a pipe. Close on overflow. Never
    # release a partial or unsuccessful listing, even if its first rows match.
    return (b"python3 -IS -c 'import subprocess as s,sys; "
            b"p=s.Popen(sys.argv[2:],stdin=s.DEVNULL,stdout=s.PIPE,stderr=s.STDOUT); "
            b"d=p.stdout.read(4097); p.stdout.close(); "
            b"p.wait()==0 and 0<len(d)<=4096 and d.endswith(b\"\\n\") or sys.exit(1); "
            b"sys.stdout.buffer.write(b\"HV_ROWS_\"+sys.argv[1].encode()+b\"\\n\"+d)' "
            + token + b" blasto-install --checkpoints" + FAIL)


def listing_start(session):
    session.send(listing_command(session.nonce))
    line = checkpoint_row(session, enter=True)
    notices = []
    while line != b"HV_ROWS_" + session.nonce:
        if UNEXPECTED.search(line) or not (MOUNT_NOTICE.fullmatch(line) or RESCUE_NOTICE.fullmatch(line)):
            session.stream.enter("listing-notice" if line.startswith(b"[") else "listing-start")
            raise ValueError("Expected the checkpoint listing boundary.")
        notices.append(line)
        if len(notices) > 32:
            session.stream.enter("listing-limit")
            raise ValueError("Too many disk notices.")
        line = checkpoint_row(session)
    try:
        return rescue_volume(notices)
    except ValueError:
        session.stream.enter("listing-rescue")
        raise


def desktop_checkpoint(session, key):
    """Check public keystrokes before reading the offline disk for the first time."""
    from hyperv_setup import public_checks

    with public_checks(session, b"CANCELKEYS", b"CANCELQUIET"):
        session.phase = "checkpoints"
        volume = listing_start(session)
        line = checkpoint_row(session)
        disk = re.fullmatch(rb"Offline disk /dev/sda \| (" + UUID + rb")", line)
        if not disk:
            session.stream.enter("listing-disk")
            raise ValueError("Unexpected offline disk.")
        if volume is not None and volume != disk[1]:
            session.stream.enter("listing-volume")
            raise ValueError("Recovery volume changed.")
        session.phase = "match"
        line = checkpoint_row(session)
        match = re.fullmatch(re.escape(key) + rb"  ([0-9][A-Za-z0-9.+_~-]*)", line)
        if not match:
            session.stream.enter("listing-entry")
            raise ValueError("Expected one valid installed checkpoint.")
        session.phase = "match-prompt"
        prompt = session.expect(rb"^(" + PROMPT + rb")|^[^\r\n]*\r?\n|^> ")
        require(prompt[1], "Expected a prompt after one checkpoint.")
        # Wait for udev after the scan, without another blind echo switch.
        session.check(b"WAITDISK", b"udevadm settle --timeout=30")
        session.check(b"HOLDKEY", b"readonly restore_key=" + key + b' && test "$restore_key" = ' + key)
    return disk[1], match[1]


def desktop_restore_offer(session, disk, key, kernel, confirm):
    """Verify both invocations on the fresh, single-checkpoint Desktop disk."""
    from hyperv_setup import public_checks

    step = "restore-confirm" if confirm else "restore-cancel"
    if confirm:
        with public_checks(session, b"CONFIRMKEYS", b"CONFIRMQUIET"):
            session.check(b"WAITAGAIN", b"udevadm settle --timeout=30")
            session.check(b"VERIFYKEY", b'test "$restore_key" = ' + key)
    session.phase = step
    command = b'blasto-install --restore "$restore_key"'
    session.send((session.with_sync(command) if confirm else command) + FAIL)
    session.phase = step + "-disk"
    # Do not search past a different disk, an early challenge or a shell prompt.
    row = session.expect(rb"(?:^|[\r\n])Offline disk ([^\r\n]*)\r?\n|(?:^|[\r\n])> |" + PROMPT)
    require(row[1] == b"/dev/sda | " + disk, "Unexpected recovery disk.")
    session.phase = step + "-key"
    row = session.expect(rb"^([^\r\n]*)\r?\n|^> |" + PROMPT)
    require(row[1] == key + b"  " + kernel, "Unexpected recovery checkpoint or kernel.")
    session.phase = step + "-instructions"
    result = session.expect(rb"(?:^|[\r\n])(Type the following phrase to restore\. Press Enter to cancel\.)\r?\n"
                            rb"|(?:^|[\r\n])(?:Offline disk |RESTORE |> |[0-9]{8}T[0-9]{6}Z-)|" + PROMPT)
    require(result[1], "Expected the restore instructions.")
    session.phase = step + "-challenge"


def recover(session, key):
    require(re.fullmatch(KEY, key), "Unexpected checkpoint.")
    if session.desktop:
        disk, kernel = desktop_checkpoint(session, key)
    else:
        session.phase = "checkpoints"
        session.send(b"blasto-install --checkpoints" + FAIL)
        disk = session.expect(rb"Offline disk /dev/sda \| (" + UUID + rb")\r?\n")[1]
        session.phase = "match"
        session.expect(rb"(?:^|[\r\n])" + key + rb"  [0-9]")
        session.shell("match")
    answer = b"RESTORE " + disk + b" " + key
    for response in (b"", answer):
        if session.desktop:
            desktop_restore_offer(session, disk, key, kernel, bool(response))
        else:
            session.phase = "restore"
            command = b"blasto-install --restore " + key
            session.send((session.with_sync(command) if response else command) + FAIL)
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
    session.finish_sync()


def authorize(session, password, *, app_disc=False):
    session.check(b"OWNER", SYSTEM if app_disc else OWNER)
    session.phase = "sudo"
    session.send(b"sudo -k && ! sudo -n true 2>/dev/null && sudo -p 'HV_AUTH ' -v && "
                 b"sudo -n true && printf '\\nHV_%s_%s\\n' ADMIN " + session.nonce + FAIL)
    session.expect(rb"HV_AUTH ")
    session.send(password)
    session.phase = "privilege"
    session.expect(rb"[\r\n]HV_ADMIN_" + session.nonce + rb"\r?\n")
    session.shell("privilege")


def owner(session, password, phase, *, app_key=None):
    authorize(session, password, app_disc=app_key is not None and phase == "installed")
    if app_key is not None:
        import hyperv_apps
        app_key = hyperv_apps.verify(session, phase, app_key)
    session.check(b"STATE", PERSIST[phase])
    return app_key


def trial(session, phase, password, key, desktop=False, type_keys=None, *, apps=False):
    require(type(apps) is bool and not (apps and desktop), "The package test requires Core.")
    require(type_keys is None or (desktop and callable(type_keys)), "Only the installed Desktop accepts input.")
    require(phase in SEQUENCE and (key is None if phase == "install" else re.fullmatch(KEY, key or b"")),
            "Missing checkpoint or unexpected phase.")
    if phase in PERSIST:
        session.expect(rb"blasto login: ")
        session.send(b"blasto")
        session.phase = "passphrase"
        session.expect(rb"Password: ")
        session.send(password)
    session.phase = "ready"
    session.desktop = desktop
    session.apps = apps
    session.ready()
    session.check(b"PLATFORM", PLATFORM)
    if desktop:
        import hyperv_desktop as gui
        import hyperv_setup as setup
    session.check(b"DISK", DISK % (setup.SIZE if desktop else 4 * 1024**3))
    session.check(b"DRIVER", SCSI)
    if phase in PERSIST:
        if apps:
            key = owner(session, password, phase, app_key=key)
        else:
            owner(session, password, phase)
        if desktop:
            session.check(b"DESKTOP", setup.INSTALLED)
            if type_keys is not None:
                import hyperv_session
                hyperv_session.verify(session, phase, password, type_keys)
    else:
        optical(session)
        session.check(b"LIVE", gui.LIVE if desktop else LIVE)
        if desktop:
            session.check(b"SESSION", gui.SESSION)
        if phase == "install":
            key = setup.install(session, password, KEY) if desktop else install(session, password)
        else:
            recover(session, key)
    if phase in PERSIST:
        session.check(b"SYNC", b"sync")
    return key


def drive(name, requests, results, desktop=False, type_keys=None, *, status=None, apps=False):
    password = secrets.token_hex(24).encode()
    checkpoint = None
    for phase in SEQUENCE:
        require(requests.readline() == phase + "\n", "Unexpected session request.")
        notify(status, phase, "connect")
        with connect(name) as stream:
            port = SerialPort(stream, phase, status)
            session = InstallConsole(port, secrets.token_hex(16).encode())
            try:
                checkpoint = trial(session, phase, password, checkpoint, desktop, type_keys, apps=apps)
            except (OSError, ValueError):
                raise ValueError("The guest did not complete the installation check.") from None
        notify(status, phase, "ack")
        done = "desktop " if type_keys is not None and phase in PERSIST else "verified "
        if apps and phase in PERSIST:
            done = "app "
        print(done + phase, file=results, flush=True)


if __name__ == "__main__":
    try:
        ctx = selection(os.environ)
        stage = ctx["trial"]
        login = stage == "desktop-session"
        require(os.name == "nt" and stage in ("core-install", "core-app", "desktop-install", "desktop-session") and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", os.environ.get("BLASTO_LOCAL_FOLDER", "")) and
                len(sys.argv) == (4 if login else 2) and NAME.fullmatch(sys.argv[1]),
                "Use the manual Linux installation job.")
        type_keys = None
        if login:
            import hyperv_session
            from functools import partial

            type_keys = partial(hyperv_session.keyboard, *sys.argv[1:])
        drive(sys.argv[1], sys.stdin, sys.stdout, stage.startswith("desktop-"), type_keys,
              status=sys.stderr, apps=stage == "core-app")
    except (OSError, ValueError) as exc:
        sys.exit("Linux installation check failed. " +
                 (str(exc) if isinstance(exc, ValueError) else type(exc).__name__))
