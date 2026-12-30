"""Exercise the GTK installer on the new disconnected Hyper-V disk."""
import inspect
import re

from hyperv_exchange import require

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
    choices = widgets(gtk.ComboBoxText)
    demand(len(choices) == 6 and all(w.get_active_id() == "skip" for w in choices))
    signup, = widgets(gtk.CheckButton)
    demand(not signup.get_active())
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


def open_window(session, password, *, confirmed=False):
    session.phase = "installer"
    command = b"python3 -I - <<'HVGUI'"
    if confirmed:
        command = session.with_sync(command)
    session.send(command + b" || printf '\\nHV_%s\\n' FAILURE")
    for line in inspect.getsource(guest_setup).splitlines():
        session.send(line.encode("ascii"))
    session.send(b"guest_setup()")
    session.send(b"HVGUI")
    session.expect(rb"(?:^|[\r\n])HV_GUI_OWNER\r?\n")
    session.send(password)
    return session.expect(rb"(?:^|[\r\n])HV_GUI_TARGET (INSTALL sda [0-9a-f]{8})\r?\n")[1]


def install(session, password, untouched, key_pattern):
    require(re.fullmatch(rb"[0-9a-f]{48}", password), "Use the temporary test credential.")
    session.check(b"PREVIEW", REPORT)
    session.check(b"BLANK", untouched)
    first = open_window(session, password)
    session.send(b"cancel")
    session.expect(CANCELLED)
    session.shell("cancelled")
    session.check(b"NOCHANGE", untouched)
    session.check(b"RECHECK", REPORT)
    require(first == open_window(session, password, confirmed=True), "Unexpected target after cancellation.")
    session.send(first)
    key = session.expect(rb"(?:^|[\r\n])HV_GUI_INSTALLED (" + key_pattern + rb")\r?\n")[1]
    session.finish_sync()
    return key
