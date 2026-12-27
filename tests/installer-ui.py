#!/usr/bin/python3
"""Run the real GTK interface with a fake client. Never open a disk or invoke sudo."""
import os
from pathlib import Path
import runpy
import secrets
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
sys.path.insert(0, str(ROOT / "apps"))
from stack_gate import SERVICES
from product_feed import UNSIGNED, WARNING
ui = runpy.run_path(str(ROOT / "installer/blasto-installer"), run_name="blasto_ui")
ui["home_choice"].POLICY = (str(ROOT / "out/home-action-amd64"),)
ui["owner"].POLICY = (str(ROOT / "out/account-action-amd64"),)
settings = Gtk.Settings.get_default()
settings.set_property("gtk-enable-animations", False)
if os.getenv("BLASTO_UI_LARGE_TEXT"):
    settings.set_property("gtk-font-name", "Sans 16")
advance = Event()
sample = secrets.token_urlsafe(24)
calls = []
engine = False
protected = False
secret = secrets.token_hex(24)
protected_calls = []
docker_calls = []
unsigned = False
alongside = False
complete_catalog = False
development_calls = []
phrase = "INSTALL vda c8454570"


def request(action, confirmation, progress, apps, trial, account=None, docker=False, encrypted=False, unlock=None,
            development=False):
    protected_calls.append(encrypted)
    assert unlock == (secret if encrypted and action == "install" else None)
    development_calls.append(development)
    assert development == (unsigned and action == "install" and bool(apps))
    docker_calls.append(docker)
    if action == "preview":
        assert account is None
    if action == "install":
        assert account == {"mode": "owner", "password": sample}
    calls.append((action, confirmation, apps.copy(), trial))
    if action == "preview" and apps and len(calls) == 2 and not complete_catalog:
        raise RuntimeError("Missing dependency in test media")
    if action == "preview":
        catalogue = {"vibe": "Vibe", "pulse": "Pulse", "bots": "Bots", "node": "Node",
                     "command-center": "Command Center", "core": "Core"}
        available = set(catalogue) if complete_catalog else {"vibe", "pulse", "node", "core"}
        installing = [key for key, choice in apps.items() if choice.startswith("install")]
        downloads = {"services": SERVICES, "bytes": 209715200,
                     "clients": [key for key in installing if key != "core"]} if installing else None
        if downloads and unsigned:
            downloads["development"] = True
        pair = {"windows": {"boot": "/dev/vda5", "system": "/dev/vda6", "capacity": 32768,
                             "start": 51200}} if alongside else {}
        return {**pair, "warning": UNSIGNED if unsigned else "", "downloads": downloads, "home_system_mib": 8192 if protected else None,
                "docker": "26" if engine else None, "products": {
            key: {"label": name, "trial": key in ("vibe", "bots", "pulse"),
                  "version": "1" if key in available else None} for key, name in catalogue.items()},
                "model": "VirtIO", "disk": "vda", "profile": "desktop",
                "size": (128 if alongside else 12 if protected else 8) * 1073741824, "confirmation": phrase}
    if (action, confirmation) != ("install", phrase + (" 68EF-EC01-293D-1ACA" if alongside else " HOME" if encrypted else "")):
        raise ValueError("Wrong confirmation")
    progress({"region": "boot" if alongside else "disk", "percent": 35})
    assert advance.wait(timeout=15)
    progress("Creating a test checkpoint")
    return {"windows": alongside, "checkpoint": "20261225T012345Z-abcdeffedcba"}


def widgets(parent):
    yield parent
    if isinstance(parent, Gtk.Container):
        for child in parent.get_children():
            yield from widgets(child)


def button(window, title):
    for widget in widgets(window):
        if isinstance(widget, Gtk.Button) and widget.get_label() == title:
            return widget
    return None


def within(widget, parent):
    x, y = widget.translate_coordinates(parent, 0, 0)
    width, height = widget.get_allocated_width(), widget.get_allocated_height()
    assert 0 <= x and 0 <= y and width > 0 and height > 0
    assert x + width <= parent.get_allocated_width(), (x, width, parent.get_allocated_width())
    assert y + height <= parent.get_allocated_height(), (y, height, parent.get_allocated_height())


def check_display(window):
    display = window.get_display()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    usable = monitor.get_workarea()
    width, height = window.get_size()
    assert width <= usable.width - 40 and height <= usable.height - 64, (width, height)
    for widget in widgets(window):
        if isinstance(widget, Gtk.Button) and not widget.is_ancestor(window.area):
            within(widget, window)


def tab_through(window, fields):
    # Move with GTK's forward traversal, including combo boxes that delegate
    # focus to an internal button. The viewport should follow each control.
    pending = set(fields)
    window.set_focus(None)
    for _ in range(32):
        if not window.child_focus(Gtk.DirectionType.TAB_FORWARD):
            break
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        focus = window.get_focus()
        if focus:
            for widget in list(pending):
                if focus == widget or focus.is_ancestor(widget):
                    if widget.is_ancestor(window.area):
                        within(widget, window.area.get_child())
                    else:
                        within(widget, window)
                    pending.remove(widget)
        if not pending:
            return
    raise AssertionError([w.get_accessible().get_name() for w in pending])


def wait(window, title):
    end = time.monotonic() + 12
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        btn = button(window, title)
        if btn and btn.get_mapped():
            for _ in range(15):
                time.sleep(0.01)
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
            check_display(window)
            return btn
        time.sleep(0.01)
    raise RuntimeError(f"No visible {title} button")


def picture(window, name):
    if os.getenv("BLASTO_UI_CAPTURE"):
        surface = window.get_window()
        width, height = window.get_size()
        shot = Gdk.pixbuf_get_from_window(surface, 0, 0, width, height)
        shot.savev(str(ROOT / "out" / f"{name}.png"), "png", [], [])


# runpy returns a copy of the execution namespace. Replace only the test client.
Installer = ui["Installer"]
Installer.begin.__globals__["request"] = request
with TemporaryDirectory() as tmp:
    assets = Path(tmp)
    subprocess.run([ROOT / "scripts/brand-assets", assets], check=True)
    (assets / "lockup.png").rename(assets / "lockup-dark.png")
    (assets / "horizon.png").rename(assets / "first-light.png")
    window = Installer(assets)
first = wait(window, "Continue")
picture(window, "setup-review")
settings.set_property("gtk-application-prefer-dark-theme", True)
wait(window, "Continue")
picture(window, "setup-dark")
settings.set_property("gtk-application-prefer-dark-theme", False)
wait(window, "Continue")
assert calls == [("preview", "", {}, False)]
first.clicked()
skip = wait(window, "Skip all")
notice, = [w for w in widgets(window) if isinstance(w, Gtk.Label) and "Links never start a trial." in w.get_text()]
within(notice, window.area.get_child())
picture(window, "setup-products")

def menus():
    return {w.get_accessible().get_name(): w for w in widgets(window) if isinstance(w, Gtk.ComboBoxText)}

fields = menus()
assert len(fields) == 6 and all(f.get_active_id() == "skip" for f in fields.values())
signup, = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)]
tab_through(window, [*fields.values(), signup, skip, button(window, "Back"), button(window, "Continue")])
assert all(f.get_active_id() == "skip" for f in fields.values()) and not signup.get_active()
assert not fields["Command Center"].set_active_id("install")
assert not fields["Command Center"].set_active_id("install-link")
assert not fields["Bots"].set_active_id("install-link")
assert fields["Node"].set_active_id("install")
assert fields["Core"].get_active_id() == "required" and not fields["Core"].get_sensitive()
assert fields["Node"].set_active_id("skip")
assert fields["Core"].get_sensitive() and fields["Core"].get_active_id() == "skip"
assert fields["Core"].set_active_id("link")
assert fields["Pulse"].set_active_id("install-link")
assert fields["Core"].get_active_id() == "required" and "link" in fields["Core"].get_active_text()
assert fields["Pulse"].set_active_id("skip")
assert fields["Core"].get_active_id() == "link"
assert fields["Core"].set_active_id("install")
assert fields["Node"].set_active_id("install")
assert fields["Node"].set_active_id("skip")
assert fields["Core"].get_active_id() == "install" and fields["Core"].get_sensitive()
assert not fields["Node"].set_active_id("install-link")
assert fields["Vibe"].set_active_id("install")
skip.clicked()
review = wait(window, "Review setup")
picture(window, "owner-login")
preview, = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)]
assert not preview.get_active()
fields = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
assert len(fields) == 2 and all(not w.get_visibility() for w in fields)
tab_through(window, [*fields, preview, review, button(window, "Cancel"), button(window, "Back")])
fields[0].set_text(sample)
review.clicked()
assert button(window, "Install Blasto OS") is None
fields[1].set_text(sample)
preview.set_active(True)
assert all(not w.get_text() and not w.get_sensitive() for w in fields)
review.clicked()
wait(window, "Install Blasto OS")
assert window.apps == {} and not window.trial
wait(window, "Back").clicked()
wait(window, "Review setup")
wait(window, "Back").clicked()
wait(window, "Skip all")
fields = menus()
assert fields["Vibe"].set_active_id("install-link")
assert fields["Bots"].set_active_id("link")
assert fields["Command Center"].set_active_id("link")
signup, = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)]
assert not signup.get_active()
signup.set_active(True)
wait(window, "Continue")
assert fields["Core"].get_active_id() == "required" and not fields["Core"].get_sensitive()
picture(window, "setup-chosen")
wait(window, "Continue").clicked()
wait(window, "Edit choices").clicked()
wait(window, "Skip all")
assert not window.busy and menus()["Vibe"].get_active_id() == "install-link"
wait(window, "Continue").clicked()
wait(window, "Back").clicked()
wait(window, "Skip all")
assert menus()["Vibe"].get_active_id() == "install-link"
assert menus()["Bots"].get_active_id() == "link"
assert window.trial
wait(window, "Continue").clicked()
review = wait(window, "Review setup")
assert not next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)).get_sensitive()
fields = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
for field in fields:
    field.set_text("tiny")
review.clicked()
assert button(window, "Install Blasto OS") is None
for field in fields:
    field.set_text(sample)
review.clicked()
assert all(not field.get_text() for field in fields)
confirm = wait(window, "Install Blasto OS")
assert all(sample not in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
assert any("Install and add trial links for Vibe" in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
assert any("Blasto Core required." in w.get_text() and SERVICES in w.get_text()
           and "asks separately" in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
picture(window, "setup-confirm")
entry, = (widget for widget in widgets(window) if isinstance(widget, Gtk.Entry))
assert not confirm.get_sensitive()
entry.set_text("INSTALL vda WRONG")
assert not confirm.get_sensitive() and all(c[0] == "preview" for c in calls)
tab_through(window, [entry, button(window, "Cancel"), button(window, "Back")])
entry.set_text(phrase)
assert confirm.get_sensitive()
tab_through(window, [entry, confirm])
confirm.clicked()
assert window.busy
deadline = time.monotonic() + 10
while time.monotonic() < deadline and not window.meter.get_mapped():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    time.sleep(0.01)
assert window.meter.get_mapped() and window.meter.get_fraction() == 0.35
assert window.activity.get_text() == "Checking the virtual disk · 35%"
assert window.explanation.get_mapped() and not window.spinner.get_mapped()
assert window.explanation.get_text() == "This checks for existing data. Setup continues after 100%."
for dark in (False, True):
    settings.set_property("gtk-application-prefer-dark-theme", dark)
    for _ in range(12):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)
    check_display(window)
    within(window.meter, window.area.get_child())
    within(window.explanation, window.area.get_child())
    picture(window, "setup-scan-dark" if dark else "setup-scan")
settings.set_property("gtk-application-prefer-dark-theme", False)
for region, percent, expected in (("boot", 100, "Checking the Blasto boot partition · 100%"),
                                  ("system", 5, "Checking the Blasto system partition · 5%")):
    window.update_activity(*ui["progress_details"]({"region": region, "percent": percent}))
    assert window.activity.get_text() == expected and window.meter.get_fraction() == percent / 100
    assert window.meter.get_visible() and window.explanation.get_visible() and not window.spinner.get_visible()
window.update_activity("Copying the system", None)
assert not window.meter.get_visible() and not window.explanation.get_visible() and window.spinner.get_visible()
advance.set()
wait(window, "Close")
expected = {"vibe": "install-link", "bots": "link", "command-center": "link"}
assert not window.busy
assert calls == [("preview", "", {}, False)] + 3 * [("preview", "", expected, True)] + [
    ("install", phrase, expected, True)]
picture(window, "setup-complete")
print("GTK geometry, tab order, skip, edit, missing dependency, review, confirmation, progress and completion passed")

assert not any(docker_calls)
# Repeat with developer media and no Blasto products. A separate checkbox on
# the first page must survive Back, default off and disable automatic login.
engine = True
window.start_preview()
first = wait(window, "Continue")
option = button(window, "Install Docker Engine, Compose and Buildx")
assert option is not None and not option.get_active()
option.set_active(True)
picture(window, "setup-docker")
first.clicked()
wait(window, "Back").clicked()
first = wait(window, "Continue")
assert button(window, "Install Docker Engine, Compose and Buildx").get_active()
first.clicked()
wait(window, "Skip Blasto apps").clicked()
review = wait(window, "Review setup")
preview, = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)]
assert not preview.get_active() and not preview.get_sensitive()
for item in widgets(window):
    if isinstance(item, Gtk.Entry):
        item.set_text(sample)
review.clicked()
confirm = wait(window, "Install Blasto OS")
assert any("Start Docker at boot" in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
entry, = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
entry.set_text(phrase)
confirm.clicked()
wait(window, "Close")
assert docker_calls[-3:] == [False, True, True]
assert calls[-1] == ("install", phrase, {}, False)
print("Independent GTK Docker opt-in, local owner, selection review and confirmation passed")

protected = True
window.start_preview()
first = wait(window, "Continue")
option = button(window, "Encrypt my home folder with LUKS2")
assert option is not None and not option.get_active()
assert not button(window, "Install Docker Engine, Compose and Buildx").get_active()
option.set_active(True)
tab_through(window, [option, first])
wait(window, "Continue")
picture(window, "setup-encryption")
first.clicked()
wait(window, "Skip Blasto apps")
assert all(field.get_active_id() == "skip" for field in menus().values())
assert menus()["Vibe"].set_active_id("install-link")
wait(window, "Continue").clicked()
review = wait(window, "Review setup")
preview, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
assert not preview.get_active() and not preview.get_sensitive()
hidden = {w.get_accessible().get_name(): w for w in widgets(window) if isinstance(w, Gtk.Entry)}
assert len(hidden) == 4 and all(not w.get_visibility() for w in hidden.values())
tab_through(window, [*hidden.values(), review, button(window, "Back"), button(window, "Cancel")])
for field in hidden.values():
    field.set_text(sample)
review.clicked()
assert button(window, "Install Blasto OS") is None
hidden["Unlock /home"].set_text(secret)
review.clicked()
assert button(window, "Install Blasto OS") is None
hidden["Repeat unlock"].set_text(secret)
review.clicked()
confirm = wait(window, "Install Blasto OS")
assert all(not w.get_text() for w in hidden.values())
labels = [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
assert not any(secret in value or sample in value for value in labels)
assert any("8192 MiB" in value and "LUKS2 protects /home only" in value for value in labels)
entry, = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
entry.set_text(phrase)
assert not confirm.get_sensitive()
entry.set_text(phrase + " HOME")
assert confirm.get_sensitive()
confirm.clicked()
wait(window, "Close")
assert protected_calls[-3:] == [False, True, True] and not docker_calls[-1]
assert calls[-1] == ("install", phrase + " HOME", {"vibe": "install-link"}, False)
print("Optional LUKS2 home, independent credentials, Vibe trial selection and consent passed")

protected = False
# Revisiting the product screen must invalidate the previous download plan
# even when Skip all or an empty selection takes the no-request shortcut.
engine = False
for skip_all in (True, False):
    window.start_preview()
    wait(window, "Continue").clicked()
    wait(window, "Skip all")
    assert menus()["Vibe"].set_active_id("install")
    wait(window, "Continue").clicked()
    wait(window, "Review setup")
    assert not next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)).get_sensitive()
    wait(window, "Back").clicked()
    skip = wait(window, "Skip all")
    assert menus()["Vibe"].get_active_id() == "install"
    if skip_all:
        skip.clicked()
    else:
        assert menus()["Vibe"].set_active_id("skip")
        wait(window, "Continue").clicked()
    review = wait(window, "Review setup")
    preview, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
    assert preview.get_sensitive() and not window.apps
    assert all("Blasto products require" not in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
    preview.set_active(True)
    review.clicked()
    wait(window, "Install Blasto OS")
    labels = [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
    assert any("Skip all optional products" in line for line in labels)
    assert all("Stack Installer" not in line and SERVICES not in line for line in labels)
print("Back then skip or deselect clears the password requirement and product download review")

assert not any(development_calls)
engine, unsigned = False, True
window.start_preview()
wait(window, "Continue").clicked()
wait(window, "Skip all")
assert menus()["Vibe"].set_active_id("install")
for attempt in range(3):
    wait(window, "Continue").clicked()
    allow = wait(window, "Allow unsigned build")
    labels = [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
    assert UNSIGNED in labels and WARNING in labels
    risk, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
    assert not risk.get_active() and not allow.get_sensitive() and not window.development
    if attempt == 0:
        picture(window, "unsigned-development")
        settings.set_property("gtk-application-prefer-dark-theme", True)
        wait(window, "Allow unsigned build")
        picture(window, "unsigned-development-dark")
        settings.set_property("gtk-application-prefer-dark-theme", False)
        wait(window, "Back").clicked()
        wait(window, "Skip all")
        assert menus()["Vibe"].get_active_id() == "install"
        continue
    risk.set_active(True)
    assert allow.get_sensitive()
    risk.set_active(False)
    assert not allow.get_sensitive()
    risk.set_active(True)
    tab_through(window, [risk, allow, button(window, "Back"), button(window, "Cancel")])
    allow.clicked()
    review = wait(window, "Review setup")
    assert window.development
    if attempt == 1:
        wait(window, "Back").clicked()
        wait(window, "Skip all").clicked()
        wait(window, "Review setup")
        assert not window.development
        assert next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)).get_sensitive()
        wait(window, "Back").clicked()
        wait(window, "Skip all")
        assert menus()["Vibe"].set_active_id("install")

for field in widgets(window):
    if isinstance(field, Gtk.Entry):
        field.set_text(sample)
review.clicked()
confirm = wait(window, "Install Blasto OS")
assert UNSIGNED in [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
entry, = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
entry.set_text(phrase)
confirm.clicked()
wait(window, "Close")
assert development_calls.count(True) == 1 and development_calls[-1]
print("Unsigned development warning, explicit consent, Back, offline skip and confirmation passed")

unsigned = engine = False
alongside = True
calls.clear()
window.start_preview()
go = wait(window, "Continue")
labels = [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
assert UNSIGNED in labels and "Install alongside Windows" in labels and any("Format only /dev/vda5" in s for s in labels)
assert not any("new partition table" in s for s in labels)
picture(window, "dual-review")
go.clicked()
wait(window, "Skip all").clicked()
review = wait(window, "Review setup")
preview, = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)]
assert not preview.get_sensitive() and not preview.get_active()
for field in widgets(window):
    if isinstance(field, Gtk.Entry):
        field.set_text(sample)
review.clicked()
confirm = wait(window, "Install Blasto OS")
entry, = [w for w in widgets(window) if isinstance(w, Gtk.Entry)]
assert any(w.get_text() == UNSIGNED for w in widgets(window) if isinstance(w, Gtk.Label))
picture(window, "dual-confirm")
for answer in (phrase, "68EF-EC01-293D-1ACA", phrase + " 68EF-EC01-293D-1AC"):
    entry.set_text(answer)
    assert not confirm.get_sensitive()
entry.set_text(phrase + " 68EF-EC01-293D-1ACA")
assert confirm.get_sensitive()
confirm.clicked()
wait(window, "Close")
assert any("10 seconds for Windows" in w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label))
print("Dual-boot layout, local owner, Windows confirmation and startup choice passed")

# A complete catalog is simulated. No stack or account service is contacted.
alongside = False
complete_catalog = True
calls.clear()
window.start_preview()
wait(window, "Continue").clicked()
wait(window, "Skip all")
fields = menus()
clients = {"Vibe": "vibe", "Pulse": "pulse", "Bots": "bots", "Node": "node",
           "Command Center": "command-center"}
assert set(fields) == set(clients) | {"Core"}
assert all(field.get_active_id() == "skip" for field in fields.values())
signup, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
assert not signup.get_active()
core = fields["Core"]
assert not core.set_active_id("install-link")
assert core.set_active_id("link")
# Check the dependency on every combination. Navigating the menu alone
# must not submit a request, even when every client is selected.
for mask in range(1 << len(clients)):
    for index, label in enumerate(clients):
        assert fields[label].set_active_id("install" if mask & (1 << index) else "skip")
    assert core.get_sensitive() == (mask == 0)
    assert core.get_active_id() == ("required" if mask else "link")
for label in ("Vibe", "Pulse", "Bots"):
    assert fields[label].set_active_id("install-link")
for label in ("Node", "Command Center"):
    assert not fields[label].set_active_id("install-link")
    assert fields[label].get_active_id() == "install"
assert not signup.get_active() and calls == [("preview", "", {}, False)]
signup.set_active(True)
wait(window, "Continue")
picture(window, "setup-catalog")
wait(window, "Continue").clicked()
review = wait(window, "Review setup")
selected = {"vibe": "install-link", "pulse": "install-link", "bots": "install-link",
            "node": "install", "command-center": "install", "core": "link"}
assert window.apps == selected and calls[-1] == ("preview", "", selected, True)
preview, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
assert not preview.get_sensitive()
for field in widgets(window):
    if isinstance(field, Gtk.Entry):
        field.set_text(sample)
review.clicked()
confirm = wait(window, "Install Blasto OS")
summary, = (w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)
            and "Blasto Core required." in w.get_text())
assert "Install Node, Command Center" in summary
assert "Install and add trial links for Vibe, Pulse, Bots" in summary
assert "Add links for Core" in summary and "Add the general Blasto trial signup link" in summary
assert SERVICES in summary and "asks separately" in summary and "Core setup succeeds" in summary
assert not confirm.get_sensitive() and sample not in summary

wait(window, "Back").clicked()
wait(window, "Review setup")
wait(window, "Back").clicked()
wait(window, "Skip all")
fields = menus()
signup, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
assert signup.get_active() and fields["Core"].get_active_id() == "required"
assert all(fields[label].get_active_id() == selected[key] for label, key in clients.items())
assert fields["Pulse"].set_active_id("skip")
signup.set_active(False)
wait(window, "Continue").clicked()
wait(window, "Review setup")
remaining = {key: value for key, value in selected.items() if key != "pulse"}
assert calls[-1] == ("preview", "", remaining, False) and window.apps == remaining
wait(window, "Back").clicked()
wait(window, "Skip all")
fields = menus()
for label in ("Command Center", "Node", "Vibe", "Bots"):
    assert not fields["Core"].get_sensitive()
    assert fields[label].set_active_id("skip")
assert fields["Core"].get_sensitive() and fields["Core"].get_active_id() == "link"
wait(window, "Continue").clicked()
review = wait(window, "Review setup")
assert calls[-1] == ("preview", "", {"core": "link"}, False)
preview, = (w for w in widgets(window) if isinstance(w, Gtk.CheckButton))
assert preview.get_sensitive()
preview.set_active(True)
review.clicked()
wait(window, "Install Blasto OS")
labels = [w.get_text() for w in widgets(window) if isinstance(w, Gtk.Label)]
assert any("Add links for Core" in msg for msg in labels)
assert all("Stack Installer" not in msg and SERVICES not in msg and "trial signup" not in msg for msg in labels)
assert len(calls) == 4 and all(call[0] == "preview" for call in calls)
print("32 desktop app combinations, signup links, separate stack review and link-only return passed")
