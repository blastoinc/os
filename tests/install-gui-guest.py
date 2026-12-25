"""Activate a real GTK installer on the disposable QEMU fixture only."""
import os
import re
import runpy
import subprocess
import time

assert os.geteuid() != 0
assert subprocess.check_output(["systemd-detect-virt", "--vm"]).strip() in (b"qemu", b"kvm")
assert subprocess.check_output(["lsblk", "-ndo", "SERIAL", "/dev/vda"]).strip() == b"BLASTO-TARGET"
assert subprocess.check_output(["lsblk", "-bdno", "SIZE", "/dev/vda"]).strip() == b"8589934592"
ui = runpy.run_path("/usr/bin/blasto-installer", run_name="blasto_ui")
Gtk = ui["Gtk"]
window = ui["Installer"]()


def widgets(parent):
    yield parent
    if isinstance(parent, Gtk.Container):
        for child in parent.get_children():
            yield from widgets(child)


def labels():
    return [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]


def show(button, stage):
    start = time.monotonic()
    ready = None
    previous = ""
    while time.monotonic() - start < 2850:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        now = labels()
        if "SETUP STOPPED" in now:
            raise RuntimeError(now)
        if window.busy and now[-1] != previous:
            previous = now[-1]
            print("BLASTO_GUI_PROGRESS", previous, flush=True)
        for candidate in widgets(window):
            if (isinstance(candidate, Gtk.Button) and candidate.get_label() == button and
                    candidate.get_mapped()):
                ready = ready or time.monotonic()
                if time.monotonic() - ready > 2:
                    print("BLASTO_GUI_SHOW", stage, flush=True)
                    with open("/dev/tty") as tty:
                        if tty.readline().strip() != stage:
                            raise RuntimeError("Host did not verify the displayed stage")
                    return candidate
        time.sleep(0.1)
    raise RuntimeError("No install button", button, labels())


first = show("Continue", "review")
assert any("/dev/vda" in label and "8 GiB" in label for label in labels())
first.clicked()
confirm = show("Install Blasto OS", "confirm")
entry, = (w for w in widgets(window) if isinstance(w, Gtk.Entry))
phrase, = (value for value in labels() if re.fullmatch(r"INSTALL vda [0-9a-f]{8}", value))
assert not confirm.get_sensitive()
entry.set_text("INSTALL vda WRONG")
assert not confirm.get_sensitive()
entry.set_text(phrase)
assert confirm.get_sensitive()
confirm.clicked()
assert window.busy
finish = show("Close", "complete")
assert not window.busy
key, = (value for value in labels() if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", value))
print("BLASTO_GUI_CHECKPOINT", key, flush=True)
