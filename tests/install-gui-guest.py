"""Activate a real GTK installer on the disposable QEMU fixture only."""
import getpass
import os
import re
import runpy
import subprocess
import time
import sys

protected = "--encrypt-home" in sys.argv
capacity = 12 if protected else 8
assert os.geteuid() != 0
assert subprocess.check_output(["systemd-detect-virt", "--vm"]).strip() in (b"qemu", b"kvm")
windows = "--windows" in sys.argv
assert not (windows and protected)
disk = "vda"
serial, size = ((b"BLASTO-WINDOWS", 256 << 30) if windows else (b"BLASTO-TARGET", capacity << 30))
controllers = [v.split("=", 1)[1] for v in sys.argv if v.startswith("--controller=")]
cancelling = "--cancel" in sys.argv
if cancelling and sys.argv[1:] != ["--controller=nvme", "--cancel"]:
    raise ValueError("Only cancel the new NVMe test")
if controllers:
    mode, = controllers
    assert set(sys.argv[1:]) == {"--cancel" if cancelling else "--owner", "--controller=" + mode}
    assert subprocess.check_output(["systemd-detect-virt", "--vm"]).strip() == b"qemu"
    disk, serial = {"virtio": ("vda", b"BLASTO-TARGET"), "nvme": ("nvme0n1", b"BST-TARGET-NVME"),
                    "sata": ("sda", b"BST-TARGET-SATA"), "scsi": ("sda", b"BST-TARGET-SCSI")}[mode]
    size = 24 << 30
device = "/dev/" + disk
assert subprocess.check_output(["lsblk", "-ndo", "SERIAL", device]).strip() == serial
assert int(subprocess.check_output(["lsblk", "-bdno", "SIZE", device])) == size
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
    # The meter checks the target. The following image copy has only a
    # spinner. Give it one fixed interval, inside the host's boot deadline.
    idle_limit = 2850
    started = last_progress = time.monotonic()
    high = {"boot": 0, "system": 0} if windows else {"disk": 0}
    copy_deadline = 0
    ready = None
    previous = ""
    captured = False
    while time.monotonic() < max(last_progress + idle_limit, copy_deadline):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        now = labels()
        if "SETUP STOPPED" in now or ("SETUP PAUSED" in now and stage not in ("missing", "changed")):
            raise RuntimeError("Unexpected installer stop or pause")
        if window.busy:
            activity = window.activity.get_text()
            if getattr(window, "meter", None) and window.meter.get_visible():
                percent = int(activity.rsplit(" ", 1)[1].removesuffix("%"))
                assert 0 <= percent <= 100 and window.meter.get_fraction() == percent / 100
                assert window.explanation.get_visible() and not window.spinner.get_visible()
                if stage == "complete" and not copy_deadline and window.meter.get_mapped():
                    # Each partition has a separate scan. A boot frame cannot
                    # resume the first scan once the system meter appears.
                    region = next((name for name in high if activity == ui["progress_details"](
                        {"region": name, "percent": percent})[0]), None)
                    if region == "system":
                        high.pop("boot", None)
                    if region and percent > high[region]:
                        high[region] = percent
                        last_progress = time.monotonic()
                    if not captured and region in ("disk", "system") and 30 <= percent < 90:
                        print("BLASTO_GUI_METER", flush=True)
                        captured = True
            elif (stage == "complete" and not copy_deadline and not cancelling
                  and activity == "Copying Debian and the Blasto tools from the read-only image"
                  and window.spinner.get_visible() and window.spinner.get_mapped()):
                copy_deadline = time.monotonic() + 2 * idle_limit
                print("BLASTO_GUI_COPY_STARTED", flush=True)
            if activity != previous:
                print("BLASTO_GUI_PROGRESS", activity, flush=True)
                previous = activity
        for candidate in widgets(window):
            if (isinstance(candidate, Gtk.Button) and candidate.get_label() == button and
                    candidate.get_mapped()):
                ready = ready or time.monotonic()
                if time.monotonic() - ready > 2:
                    if cancelling:
                        return candidate
                    if stage == "complete" and time.monotonic() - started >= idle_limit:
                        print("BLASTO_GUI_EXTENDED", flush=True)
                    print("BLASTO_GUI_SHOW", stage, flush=True)
                    with open("/dev/tty") as tty:
                        if tty.readline().strip() != stage:
                            raise RuntimeError("Host did not verify the displayed stage")
                    return candidate
        time.sleep(0.1)
    raise TimeoutError("Installer stopped advancing")


def submit(attempt):
    selecting = bool(attempt or "--fixture-apps" in sys.argv)
    development = selecting and "--development" in sys.argv
    first = show("Continue", "review")
    assert any(device in label and f"{size >> 30} GiB" in label for label in labels())
    if windows:
        assert "UNSIGNED DEVELOPMENT BUILD" in labels() and "Install alongside Windows" in labels()
        assert any("Format only /dev/vda5" in label and "/dev/vda6" in label for label in labels())
    if protected:
        option, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton) and "LUKS2" in w.get_label())
        assert not option.get_active() and any("protects /home only" in label for label in labels())
        option.set_active(True)
    engine = "--install-docker" in sys.argv
    if engine:
        option, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton) and "Docker Engine" in w.get_label())
        assert not option.get_active() and "Docker Engine" in option.get_label()
        option.set_active(True)
    first.clicked()
    skip = show("Skip Blasto apps" if engine or protected else "Skip all", "products")
    fields = {w.get_accessible().get_name(): w for w in widgets(window) if isinstance(w, Gtk.ComboBoxText)}
    assert len(fields) == 6 and not any(isinstance(w, Gtk.CheckButton) for w in widgets(window))
    assert all(field.get_active_id() == "skip" for field in fields.values())
    if selecting:
        assert fields["Vibe"].set_active_id("install")
    if "--fixture-apps" in sys.argv:
        if os.uname().machine == "aarch64":
            assert fields["Pulse"].set_active_id("install")
        assert fields["Bots"].set_active_id("link")
        assert fields["Command Center"].set_active_id("link")
        assert fields["Node"].set_active_id("install")
        assert fields["Node"].set_active_id("skip")
    if selecting:
        assert fields["Core"].get_active_id() == "required" and not fields["Core"].get_sensitive()
        button, = (w for w in widgets(window) if isinstance(w, Gtk.Button) and w.get_label() == "Continue")
        button.clicked()
    else:
        skip.clicked()
    if development:
        proceed = show("Allow unsigned build", "warning")
        assert "UNSIGNED DEVELOPMENT BUILD" in labels() and any("publisher signature" in line for line in labels())
        risk, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
        assert not risk.get_active() and not proceed.get_sensitive()
        risk.set_active(True)
        assert proceed.get_sensitive()
        proceed.clicked()
    login = show("Review setup", "login")
    preview, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
    assert not preview.get_active() and preview.get_sensitive() != (windows or protected or engine or selecting)
    hidden = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
    assert len(hidden) == (4 if protected else 2) and all(not w.get_visibility() for w in hidden)
    if "--owner" in sys.argv:
        password = getpass.getpass("BLASTO_GUI_SECRET ")
        entries = {w.get_accessible().get_name(): w for w in hidden}
        for name in ("Password", "Repeat password"):
            entries[name].set_text(password)
        del password
        if protected:
            unlock = getpass.getpass("BLASTO_GUI_UNLOCK ")
            for name in ("Unlock /home", "Repeat unlock"):
                entries[name].set_text(unlock)
            del unlock
    else:
        preview.set_active(True)
    login.clicked()
    confirm = show("Install Blasto OS", "confirm")
    assert ("UNSIGNED DEVELOPMENT BUILD" in labels()) == (windows or development)
    if selecting:
        assert any("Blasto Core required." in label and "Command Center" in label for label in labels())
    assert any("Start Docker at boot" in label for label in labels()) == engine
    entry, = (w for w in widgets(window) if isinstance(w, Gtk.Entry))
    suffix = " HOME" if protected else ""
    phrase, = (value for value in labels() if re.fullmatch("INSTALL " + disk + " [0-9a-f]{8}" + suffix, value))
    if protected:
        assert any("LUKS2 protects /home only" in label and "8192 MiB" in label for label in labels())
    assert not confirm.get_sensitive()
    if cancelling:
        assert not entry.get_text()
        cancel, = (button for button in widgets(window) if isinstance(button, Gtk.Button)
                   and button.get_label() == "Cancel" and button.get_mapped() and button.get_sensitive())
        closed = []
        window.connect("destroy", lambda *_: closed.append(True))
        cancel.clicked()
        if closed != [True] or window.busy:
            raise RuntimeError("Setup did not close after cancellation")
        print("BLASTO_CANCEL_OK", flush=True)
        sys.exit(0)
    entry.set_text("INSTALL " + disk + " WRONG")
    assert not confirm.get_sensitive()
    entry.set_text(phrase)
    if windows:
        assert not confirm.get_sensitive()
        code = getpass.getpass("BLASTO_GUI_CODE ")
        entry.set_text(phrase + " " + code)
    assert confirm.get_sensitive()
    confirm.clicked()
    assert window.busy


if "--fixture-outage" in sys.argv:
    assert not windows and "--fixture-apps" not in sys.argv and "--install-docker" not in sys.argv
    for attempt, message in (("missing", "Download failed"), ("changed", "Product checksum mismatch")):
        submit(attempt)
        again = show("Review setup again", attempt)
        assert not window.busy and "SETUP PAUSED" in labels() and "Setup options unavailable" in labels()
        assert any(message in line and "Disk unchanged." in line for line in labels())
        with open("/sys/block/vda/stat") as counters:
            stats = list(map(int, counters.read().split()))
        assert len(stats) >= 14 and not any(stats[index] for index in (4, 6, 11, 13))
        assert not os.path.exists("/dev/vda1")
        again.clicked()
        assert not window.development and not window.apps

submit(None)
finish = show("Close", "complete")
assert not window.busy
key, = (value for value in labels() if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", value))
print("BLASTO_GUI_CHECKPOINT", key, flush=True)
