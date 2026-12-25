#!/usr/bin/python3
"""Run the real GTK interface with a fake client. Never open a disk or invoke sudo."""
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
ui = runpy.run_path(str(ROOT / "installer/blasto-installer"), run_name="blasto_ui")
calls = []
phrase = "INSTALL vda c8454570"


def request(action, confirmation, progress):
    calls.append((action, confirmation))
    if action == "preview":
        return {"model": "VirtIO", "disk": "vda", "profile": "desktop",
                "size": 8 * 1073741824, "confirmation": phrase}
    if (action, confirmation) != ("install", phrase):
        raise ValueError("Wrong confirmation")
    progress("Creating a test checkpoint")
    return {"checkpoint": "20261225T012345Z-abcdeffedcba"}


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
settings = Gtk.Settings.get_default()
settings.set_property("gtk-application-prefer-dark-theme", True)
wait(window, "Continue")
picture(window, "setup-dark")
settings.set_property("gtk-application-prefer-dark-theme", False)
wait(window, "Continue")
assert calls == [("preview", "")]
first.clicked()
confirm = wait(window, "Install Blasto OS")
picture(window, "setup-confirm")
entry, = (widget for widget in widgets(window) if isinstance(widget, Gtk.Entry))
assert not confirm.get_sensitive()
entry.set_text("INSTALL vda WRONG")
assert not confirm.get_sensitive() and len(calls) == 1
entry.set_text(phrase)
assert confirm.get_sensitive()
confirm.clicked()
assert window.busy
wait(window, "Close")
assert not window.busy and calls == [("preview", ""), ("install", phrase)]
picture(window, "setup-complete")
print("GTK preview, incorrect and correct confirmation, progress and completion passed")
