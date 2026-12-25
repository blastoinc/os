#!/usr/bin/python3
"""Exercise the GTK guide and native policy with a fake package manager and desktop."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
from common_gui import Gdk, Gtk, Guide, style
import common_apps as apps

settings = Gtk.Settings.get_default()
settings.set_property("gtk-enable-animations", False)
if os.getenv("BLASTO_UI_LARGE_TEXT"):
    settings.set_property("gtk-font-name", "Sans 16")
if os.getenv("BLASTO_UI_DARK"):
    settings.set_property("gtk-application-prefer-dark-theme", True)
style()
calls = []
ready = Event()
present = {"firefox-esr", "qterminal"}
catalog = apps.catalog("desktop", (str(ROOT / "out/common-app-amd64"),))
assert len(catalog) == 18


def apply(plan, graphical, progress):
    assert graphical
    calls.append(([a.key for a in plan.install], [a.key for a in plan.shortcuts]))
    progress("Testing package setup…")
    assert ready.wait(timeout=15)
    if len(calls) == 2:
        raise apps.Problem("Could not refresh Debian’s signed package lists. Check your connection and try again.")
    present.update(a.package for a in plan.install)


apps.catalog = lambda edition: catalog
apps.installed = lambda: present.copy()
apps.apply = apply


def widgets(parent):
    yield parent
    if isinstance(parent, Gtk.Container):
        for child in parent.get_children():
            yield from widgets(child)


def drain():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def control(name):
    for widget in widgets(window):
        if isinstance(widget, Gtk.Button) and widget.get_accessible().get_name() == name:
            return widget
    raise AssertionError(name)


def click(name):
    btn = control(name)
    assert btn.is_sensitive(), name
    btn.clicked()
    drain()


def show(heading, picture=None):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        drain()
        if any(isinstance(w, Gtk.Label) and w.get_text() == heading for w in widgets(window)):
            break
        time.sleep(0.01)
    else:
        raise AssertionError(heading)
    for _ in range(10):
        time.sleep(0.01)
        drain()
    display = window.get_display()
    area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
    width, height = window.get_size()
    assert width <= area.width - 24 and height <= area.height - 48, (heading, width, height)
    for w in widgets(window):
        if isinstance(w, Gtk.Button):
            outer = window.body if w.is_ancestor(window.scroll) else window
            x, y = w.translate_coordinates(outer, 0, 0)
            assert 0 <= x and x + w.get_allocated_width() <= outer.get_allocated_width()
            assert 0 <= y and y + w.get_allocated_height() <= outer.get_allocated_height()
    if picture and os.getenv("BLASTO_UI_CAPTURE"):
        target = Path(os.environ["BLASTO_UI_CAPTURE"])
        target.mkdir(parents=True, exist_ok=True)
        shot = Gdk.pixbuf_get_from_window(window.get_window(), 0, 0, width, height)
        shot.savev(str(target / (picture + ".png")), "png", [], [])


def empty():
    assert not any(w.get_active() for w in widgets(window) if isinstance(w, Gtk.CheckButton))
    assert not window.picks and not window.pins


def keyboard():
    pending = {w for w in widgets(window) if isinstance(w, Gtk.Button) and w.is_sensitive()}
    window.set_focus(None)
    for _ in range(32):
        if not window.child_focus(Gtk.DirectionType.TAB_FORWARD):
            break
        drain()
        focus = window.get_focus()
        if focus:
            pending.discard(focus)
        if not pending:
            return
    raise AssertionError([w.get_accessible().get_name() for w in pending])


question = "What would you like to do first?"
with TemporaryDirectory() as tmp:
    assets = Path(tmp)
    subprocess.run([ROOT / "scripts/brand-assets", assets], check=True)
    (assets / "lockup.png").rename(assets / "lockup-dark.png")
    window = Guide(True, assets)
    show(question, "01-activities")
    keyboard()
    for key in apps.activities(catalog):
        title = apps.GOALS[key][0]
        click(title)
        show("All apps" if key == "all" else title, "apps-" + key)
        if key != "all":
            nav = control("All apps")
            assert nav.is_ancestor(window.body if window.compact else window.bar)
        empty()
        keyboard()
        click("Back")
    # Two digits make the action wider than a fresh category. Check every
    # activity again with all 16 optional apps selected, without installing.
    click("See all apps")
    for app in catalog:
        if app.package not in present:
            click("Install · " + app.title)
    show("All apps")
    assert control("Continue (16)").is_sensitive()
    click("Back")
    click("Work and study")
    show("Work and study")
    keyboard()
    click("All apps")
    show("All apps")
    assert control("Continue (16)").is_sensitive() and not window.pins
    assert not calls
    click("Skip for now")
    assert not window.get_visible() and not calls
    window = Guide(False, assets)
    show(question, "02-reopen")
    click("Browse the web")
    click("Continue")
    show("Add shortcuts to your desktop?", "03-existing")
    empty()
    assert not control("Review").is_sensitive()
    click("Add to desktop · Firefox ESR")
    click("Review")
    show("Check your choices", "04-offline")
    ready.set()
    click("Add shortcuts")
    show("Your apps are ready", "05-offline-done")
    assert calls == [([], ["firefox"])]
    click("Choose more")
    click("Browse the web")
    click("Install · Chromium")
    click("Continue (1)")
    click("Add to desktop · Chromium")
    click("Back")
    click("Install · Chromium")
    empty()
    click("Install · GNOME Web")
    click("All apps")
    click("Install · VLC")
    click("Back")
    click("Work and study")
    click("Install · LibreOffice Writer")
    show("Work and study", "06-selection")
    click("Continue (3)")
    show("Add shortcuts to your desktop?")
    assert not window.pins
    click("Add to desktop · GNOME Web")
    click("Add to desktop · VLC")
    show("Add shortcuts to your desktop?", "07-shortcuts")
    click("Review")
    show("Check your choices", "08-review")
    click("Back")
    click("Add to desktop · GNOME Web")
    click("Review")
    assert len(calls) == 1
    ready.clear()
    click("Install apps")
    show("Setting up your apps", "09-progress")
    assert window.busy and not window.bar.get_children()
    ready.set()
    show("Setup paused", "10-retry")
    assert calls[-1] == (["web", "writer", "vlc"], ["vlc"])
    click("Choose again")
    empty()
    click("Browse the web")
    click("Install · Chromium")
    show("Browse the web", "11-browser")
    click("Continue (1)")
    click("Add to desktop · Chromium")
    show("Add shortcuts to your desktop?", "12-browser-shortcut")
    click("Review")
    show("Check your choices", "13-browser-review")
    click("Install apps")
    show("Your apps are ready", "14-done")
    assert calls[-1] == (["chromium"], ["chromium"])
    click("Choose more")
    empty()
    click("Browse the web")
    assert not any(w.get_accessible().get_name() == "Install · Chromium" for w in widgets(window))
    click("Skip for now")
    apps.installed = lambda: (_ for _ in ()).throw(OSError())
    window = Guide(True, assets)
    show("Setup paused")
    click("Close")
    assert not window.get_visible() and len(calls) == 3
print("Common Apps passed activity, selection, keyboard, shortcut, review, cancellation and retry checks.")
