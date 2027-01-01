"""Exercise the GTK installer on the new disconnected Hyper-V disk."""
import base64
from contextlib import contextmanager
import gzip
import hashlib
import inspect
import re
import time

from hyperv_console import PROMPT
from hyperv_exchange import require
from hyperv_link import EchoPort, LinkPort, UnexpectedEcho

SIZE = 24 * 1024**3
REPORT = (b'report=$(blasto-guest) && grep -Fxq "Blasto OS | desktop | amd64 | VM microsoft" <<<"$report" && '
          b'grep -Fxq "Boot | uefi | optical" <<<"$report" && grep -Fxq "Graphics | hyperv_drm" <<<"$report" && '
          b'grep -Fxq "Disk | no partitions seen | hv_storvsc | 24576 MiB | 512 byte sectors" <<<"$report" && '
          b'grep -Fq "[preview]" <<<"$report"')
INSTALLED = (b'test -x /usr/bin/startlxqt && test -x /usr/bin/blasto-apps && test -x /usr/bin/firefox-esr && '
             b'test ! -e /usr/bin/blasto-installer && test ! -e /usr/bin/blasto-guest && '
             b'test "$(ls /sys/class/net)" = lo && test -z "$(ls /usr/local/share/applications/blasto-*-setup.desktop '
             b'2>/dev/null)" && test ! -e /usr/share/doc/vibe-desktop')
CANCELLED = rb"(?:^|[\r\n])HV_GUI_CANCELLED\r?\n"


def desktop_login(session, command):
    """Finish the first command in small steps on a busy Desktop UART."""
    require(command == b"stty -echo && export TERM=dumb", "Review the login sequence.")
    session.phase = "settle"
    session.stream.enter(session.phase)
    time.sleep(5)
    # As in the diskless input test, avoid a long echoed conditional. Require
    # a fresh prompt after each reply, including the full session challenge.
    result = rb"(?:^|[\r\n])(HV_[^\r\n]{0,80})\r?\n|" + PROMPT
    for stage, line, expected in (
        ("mute", b"stty -echo && printf '\\nHV_%s\\n' MUTED", b"HV_MUTED"),
        ("term", b"export TERM=dumb && printf '\\nHV_%s\\n' PLAIN", b"HV_PLAIN"),
        ("silent", b"printf '\\nHV_SILENT_%s\\n' " + session.nonce, b"HV_SILENT_" + session.nonce),
    ):
        session.phase = stage + "-send"
        session.send(line)
        session.phase = stage + "-read"
        require(session.expect(result)[1] == expected, "Missing setup response.")
        session.phase = stage + "-prompt"
        require(session.expect(result)[1] is None, "Missing setup prompt.")


def products_skipped(choices, checks):
    """Only proceed through the current offline page with all six products skipped."""
    expected = {"Vibe", "Pulse", "Bots", "Node", "Command Center", "Core"}
    return (not checks and len(choices) == len(expected)
            and {item.get_accessible().get_name() for item in choices} == expected
            and all(item.get_active_id() == "skip" for item in choices))


def guest_setup():
    """Runs in the live system. All owner and confirmation replies use the private console."""
    import os
    import re
    import runpy
    import subprocess
    import time
    import termios

    def demand(condition):
        if not condition:
            raise ValueError("Unexpected Desktop setup state")

    def read(*args):
        return subprocess.check_output(args, timeout=20, text=True).strip()

    def target():
        demand(os.geteuid() != 0 and read("id", "-un") == "blasto")
        demand(read("systemd-detect-virt", "--vm") == "microsoft" and os.path.isdir("/sys/firmware/efi"))
        demand(read("findmnt", "-nro", "FSTYPE", "-M", "/") == "overlay")
        demand(read("findmnt", "-nro", "SOURCE,FSTYPE", "-M", "/run/live/media") == "/dev/sr0 iso9660")
        demand(os.listdir("/sys/class/net") == ["lo"])
        devices = read("lsblk", "-bdnr", "-o", "NAME,TYPE,SIZE").splitlines()
        demand([row.split() for row in devices if row.split()[1] == "disk"] == [["sda", "disk", "25769803776"]])
        demand(read("lsblk", "-nrpo", "NAME", "/dev/sda") == "/dev/sda")
        demand(read("lsblk", "-ndo", "MODEL", "/dev/sda") == "Virtual Disk")
        demand(read("lsblk", "-ndo", "VENDOR", "/dev/sda") == "Msft")
        demand(read("cat", "/usr/lib/blasto-live/target-kind") == "blank")

    target()
    ui = runpy.run_path("/usr/bin/blasto-installer", run_name="blasto_ui")
    gtk = ui["Gtk"]
    window = ui["Installer"]()

    def children(root):
        yield root
        if isinstance(root, gtk.Container):
            for child in root.get_children():
                yield from children(child)

    def widgets(kind):
        return [w for w in children(window) if isinstance(w, kind)]

    def labels():
        return [w.get_text() for w in widgets(gtk.Label)]

    def show(label):
        limit = time.monotonic() + 840
        while time.monotonic() < limit:
            while gtk.events_pending():
                gtk.main_iteration_do(False)
            demand("SETUP STOPPED" not in labels() and "SETUP PAUSED" not in labels())
            found = [w for w in widgets(gtk.Button) if w.get_label() == label and w.get_mapped()]
            if found:
                button, = found
                return button
            time.sleep(0.05)
        raise TimeoutError("Installer page")

    def reply(message):
        # Require a controlling terminal with echo disabled. Never fall back to stdin.
        with open("/dev/tty", "rb", buffering=0) as tty:
            demand(tty.isatty() and not termios.tcgetattr(tty)[3] & termios.ECHO)
            print("\nHV_GUI_" + message, flush=True)
            data = tty.readline(80)
            demand(data.endswith(b"\n"))
            return data[:-1].decode("ascii")

    review = show("Continue")
    demand("/dev/sda    Virtual Disk    24 GiB" in labels())
    demand(not any(c.get_active() for c in widgets(gtk.CheckButton)))
    review.clicked()
    skip = show("Skip all")
    demand(products_skipped(widgets(gtk.ComboBoxText), widgets(gtk.CheckButton)))
    skip.clicked()
    login = show("Review setup")
    automatic, = widgets(gtk.CheckButton)
    demand(not automatic.get_active())
    entries = {w.get_accessible().get_name(): w for w in widgets(gtk.Entry)}
    demand(set(entries) == {"Password", "Repeat password"} and all(not w.get_visibility() for w in entries.values()))
    secret = reply("OWNER")
    demand(re.fullmatch("[0-9a-f]{48}", secret))
    for field in entries.values():
        field.set_text(secret)
    del secret
    login.clicked()
    confirm = show("Install Blasto OS")
    demand("Skip all optional products.\nLocal administrator with password" in labels())
    phrase, = (t for t in labels() if re.fullmatch("INSTALL sda [0-9a-f]{8}", t))
    entry, = widgets(gtk.Entry)
    demand(not entry.get_text() and not confirm.get_sensitive())
    action = reply("TARGET " + phrase)
    if action == "cancel":
        cancel = show("Cancel")
        cancel.clicked()
        demand(not window.get_mapped() and not window.busy)
        print("\nHV_GUI_CANCELLED", flush=True)
        return
    demand(action == phrase)
    target()
    entry.set_text("INSTALL sda WRONG")
    demand(not confirm.get_sensitive())
    entry.set_text(phrase)
    demand(confirm.get_sensitive())
    confirm.clicked()
    demand(window.busy)
    close = show("Close")
    demand(not window.busy)
    key, = (v for v in labels() if re.fullmatch("[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", v))
    close.clicked()
    demand(not window.get_mapped())
    print("\nHV_GUI_INSTALLED " + key, flush=True)


PARTS = tuple(b"GUI" + bytes([ch]) for ch in b"ABCDEFGH")
CHUNK = 384
START = b'python3 -I - <<<"$blasto_setup"'


def program():
    return (inspect.getsource(products_skipped) + "\n" + inspect.getsource(guest_setup) + "guest_setup()\n").encode("ascii")


def blocks(source):
    data = base64.b64encode(gzip.compress(source, compresslevel=6, mtime=0))
    require(0 < len(data) <= CHUNK * len(PARTS), "Review the graphical setup transfer size.")
    for start in range(0, len(data), CHUNK):
        assign = b"blasto_zip+=" if start else b"blasto_zip="
        yield PARTS[start // CHUNK], assign + data[start:start + CHUNK]


def verify_program(session, confirmed):
    # Send only the test source. No password, device selection or confirmation
    # travels in these blocks. A second launch must use the same verified text.
    source = program()
    if not confirmed:
        for label, assign in blocks(source):
            session.check(label, assign)
        # Bash removes the final newline during command substitution. Both
        # sha256sum and the interpreter get it back via the same here-string.
        session.check(b"GUICOPY", b'blasto_setup=$(set -o pipefail; printf %s "$blasto_zip" | base64 -d | gzip -dc) '
                                  b'&& unset blasto_zip && readonly blasto_setup')
    digest = hashlib.sha256(source).hexdigest().encode("ascii")
    session.check(b"GUIRECHECK" if confirmed else b"GUIHASH",
                  b'got=$(sha256sum <<<"$blasto_setup") && test "$got" = "' + digest + b'  -"')


class CheckedKeys(EchoPort):
    """Accept one echo per printable key, only for public setup checks."""

    def __init__(self, session):
        self.session = session
        self.previous = session.stream
        super().__init__(LinkPort(self.previous.stream))

    def enter(self, step):
        self.previous.enter(step)

    def empty(self):
        if self.session.buffer:
            self.enter("setup-pending")
            raise ValueError("Unexpected data after the setup prompt.")

    def write(self, data):
        self.empty()
        try:
            return super().write(data)
        except UnexpectedEcho as error:
            self.enter("setup-" + error.reason)
            raise
        except OSError:
            self.enter("setup-pipe")
            raise
        except ValueError:
            self.enter("setup-send")
            raise


ARM = {(b"KEYS", b"PRIVATE"): b"ARMGUI",
       (b"REKEYS", b"REPRIVATE"): b"ARMRETRY",
       (b"CANCELKEYS", b"CANCELQUIET"): b"ARMCANCEL",
       (b"CONFIRMKEYS", b"CONFIRMQUIET"): b"ARMCONFIRM",
       (b"DISKKEYS", b"DISKQUIET"): b"ARMDISK"}


def enable_echo(session, enable, disable):
    """Keep the first blind line short. Confirm the mode over the checked link."""
    tag = ARM.get((enable, disable))
    require(tag is not None, "Unexpected terminal handoff.")
    session.phase = tag.decode("ascii")
    # No conditional block, quoted format string or challenge on this line.
    # Escaping V keeps the reply out of the command itself.
    session.send(b"set +o emacs +o vi +H && stty icanon echo && echo && echo H\\V_" + tag)
    session.expect(rb"(?:^|[\r\n])HV_" + tag + rb"\r?\n")
    session.shell(tag.decode("ascii"))


@contextmanager
def public_checks(session, enable, disable):
    """Echo public commands one byte at a time. Abort before any private response on failure."""
    # Keep the credential and confirmation outside this function. Bash must
    # leave line editing off so that the terminal echoes exactly one key.
    enable_echo(session, enable, disable)
    keys = CheckedKeys(session)
    session.stream = keys
    try:
        # Even a correct short reply is insufficient. Check every input byte
        # and require the original challenge, a valid mode and a new prompt.
        session.check(enable, b"[[ ! -o emacs && ! -o vi && ! -o histexpand ]] && "
                      b"python3 -IS -c 'import sys,termios as t; mask=t.ICANON|t.ECHO; "
                      b"sys.exit(t.tcgetattr(0)[3] & mask != mask)'")
        keys.empty()
        yield
        # Require an acknowledged setting change, verify it on this terminal
        # and wait for the prompt before the caller can start the installer.
        session.check(disable, b"stty -echo -echonl && python3 -IS -c 'import sys,termios as t; "
                      b"sys.exit(t.tcgetattr(0)[3] & (t.ICANON | t.ECHO | t.ECHONL) != t.ICANON)'")
        keys.empty()
    finally:
        session.stream = keys.previous


def prepare_window(session, confirmed):
    pair = (b"REKEYS", b"REPRIVATE") if confirmed else (b"KEYS", b"PRIVATE")
    with public_checks(session, *pair):
        if confirmed:
            check_disk(session, b"NOCHANGE")
            session.check(b"RECHECK", REPORT)
        else:
            session.check(b"PREVIEW", REPORT)
            check_disk(session, b"BLANK")
        verify_program(session, confirmed)


def open_window(session, password, *, confirmed=False):
    prepare_window(session, confirmed)
    session.phase = "installer"
    command = START
    if confirmed:
        command = session.with_sync(command)
    session.send(command + b" || printf '\\nHV_%s\\n' FAILURE")
    session.expect(rb"(?:^|[\r\n])HV_GUI_OWNER\r?\n")
    session.send(password)
    return session.expect(rb"(?:^|[\r\n])HV_GUI_TARGET (INSTALL sda [0-9a-f]{8})\r?\n")[1]


def check_disk(session, label):
    """Check the partition list and the kernel counters separately."""
    require(label in (b"BLANK", b"NOCHANGE"), "Unexpected disk check")
    session.check(label, b'layout=$(lsblk -nrpo NAME /dev/sda) && test "$layout" = /dev/sda')
    tag = b"BEFOREIO" if label == b"BLANK" else b"AFTERIO"
    stage = session.phase = tag.decode("ascii")
    # A dropped digit must not turn a nonzero counter into a zero.
    session.send(b'counts=$(cat /sys/block/sda/stat) && sum=$(sha256sum <<<"$counts") && '
                 b"printf '\\nHV_%s_%s %s %s\\n' " + tag + b" " + session.nonce +
                 b" \"${sum%% *}\" \"$counts\" || printf '\\nHV_%s\\n' FAILURE")
    response = rb"(?:^|[\r\n])(HV_[^\r\n]{0,512})\r?\n|" + PROMPT
    line = session.expect(response)[1]
    prefix = b"HV_" + tag + b"_" + session.nonce + b" "
    require(line is not None and line.startswith(prefix), "Missing disk reply")
    digest, separator, raw = line[len(prefix):].partition(b" ")
    if not separator or digest != hashlib.sha256(raw + b"\n").hexdigest().encode("ascii"):
        session.stream.enter(stage + "-checksum")
        raise ValueError("Damaged disk reply")
    if not re.fullmatch(rb"[ \t]*[0-9]{1,20}(?:[ \t]+[0-9]{1,20}){16}[ \t]*", raw):
        session.stream.enter(stage + "-format")
        raise ValueError("Unexpected disk counters")
    values = [int(field) for field in raw.split()]
    if max(values) >= 2**64:
        session.stream.enter(stage + "-format")
        raise ValueError("Invalid disk counter")
    # Linux block stat fields 5-8 count writes and 12-15 count discards.
    for kind, counters in (("writes", values[4:8]), ("discards", values[11:15])):
        if any(counters):
            session.stream.enter(stage + "-" + kind)
            raise ValueError("Unexpected disk activity")
    session.phase = stage + "-prompt"
    require(session.expect(response)[1] is None, "Missing disk prompt")


def install(session, password, key_pattern):
    require(re.fullmatch(rb"[0-9a-f]{48}", password), "Use the temporary test credential.")
    first = open_window(session, password)
    session.send(b"cancel")
    session.expect(CANCELLED)
    session.shell("cancelled")
    require(first == open_window(session, password, confirmed=True), "Unexpected target after cancellation.")
    session.send(first)
    key = session.expect(rb"(?:^|[\r\n])HV_GUI_INSTALLED (" + key_pattern + rb")\r?\n")[1]
    session.finish_sync()
    return key
