#!/usr/bin/python3
"""Exercise the live VM window with synthetic hardware on a private Xvfb display."""
from dataclasses import replace
import os
import runpy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("installer", "recovery")]
import guest_window
from guest_window import Check, Gdk, GLib, Gtk, style
from guest_report import Snapshot, Storage

settings = Gtk.Settings.get_default()
settings.set_property("gtk-enable-animations", False)
if os.getenv("BLASTO_UI_LARGE_TEXT"):
    settings.set_property("gtk-font-name", "Sans 16")
if os.getenv("BLASTO_UI_DARK"):
    settings.set_property("gtk-application-prefer-dark-theme", True)
style()
clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
clipboard.set_text("untouched", -1)


def wait(complete):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if complete():
            return
        time.sleep(0.01)
    raise AssertionError("VM check did not respond")


def visible(window, page):
    wait(lambda: not window.busy and window.get_mapped())
    # Allow GTK to allocate the new page after the idle callback.
    settled = time.monotonic() + 0.1
    wait(lambda: time.monotonic() > settled)
    display = window.get_display()
    screen = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
    width, height = window.get_size()
    assert width <= screen.width - 40 and height <= screen.height - 64
    for widget in (window.close_button, window.refresh, window.copy):
        x, y = widget.translate_coordinates(window, 0, 0)
        assert min(x, y) >= 0 and x + widget.get_allocated_width() <= width
        assert y + widget.get_allocated_height() <= height
    horizontal = window.scroll.get_hadjustment()
    assert horizontal.get_upper() <= horizontal.get_page_size() + 1
    focus = {w for w in (window.close_button, window.refresh, window.copy) if w.get_sensitive()}
    window.set_focus(None)
    for _ in range(14):
        if not window.child_focus(Gtk.DirectionType.TAB_FORWARD):
            break
        focus.discard(window.get_focus())
        if not focus:
            break
    assert not focus
    if os.getenv("BLASTO_GUEST_SHOTS"):
        directory = Path(os.environ["BLASTO_GUEST_SHOTS"])
        path = directory / (page + ".png")
        assert not path.exists() and not path.is_symlink()
        image = Gdk.pixbuf_get_from_window(window.get_window(), 0, 0, width, height)
        image.savev(str(path), "png", [], [])


def snapshot(mode, vm, cpu, state):
    size = 262144 if mode == "windows" else 32768
    target = "windows" if mode == "windows" else "desktop"
    binary = ROOT / "out/guest-check-amd64"
    advice = subprocess.check_output([binary, cpu, vm, "uefi", "optical", target, state, str(size), "512"],
                                     text=True, timeout=10).strip()
    return Snapshot("desktop", cpu, vm, "uefi", "optical", Storage(state, "nvme", size, 512),
                    "efi-framebuffer", "virtio_net", advice, mode)


def exercise(art):
    normal = snapshot("blank", "parallels", "arm64", "candidate")
    dual = snapshot("windows", "vmware", "amd64", "occupied")
    busy = snapshot("blank", "microsoft", "amd64", "occupied")
    live = replace(snapshot("blank", "none", "amd64", "occupied"), display="amdgpu, i915", network="igc, iwlwifi")
    readings = [normal, OSError("private test value"), dual, busy, live, normal]
    ready = Event()
    called = Event()
    completed = Event()

    def read():
        called.set()
        assert ready.wait(timeout=12)
        value = readings.pop(0)
        completed.set()
        if isinstance(value, OSError):
            raise value
        return value

    window = Check(read, art)
    window.show_all()
    wait(called.is_set)
    assert not window.copy.get_sensitive() and not window.refresh.get_sensitive()
    assert window.close_button.get_sensitive()
    window.reload()
    ready.set()
    visible(window, "standard")
    assert window.latest == normal and window.heading.get_text() == "Preview the installation"
    assert clipboard.wait_for_text() == "untouched"
    window.copy.clicked()
    assert clipboard.wait_for_text() == normal.text()
    ready.clear()
    window.refresh.clicked()
    assert window.latest is None and not window.copy.get_sensitive()
    clipboard.set_text("keep", -1)
    window.copy_text()
    ready.set()
    visible(window, "unavailable")
    assert window.heading.get_text() == "VM check unavailable"
    assert not window.copy.get_sensitive() and window.latest is None and clipboard.wait_for_text() == "keep"
    window.refresh.clicked()
    visible(window, "windows")
    assert window.latest == dual and window.heading.get_text() == "Compare the Windows reservation"
    assert "blank" not in dual.text().lower() and clipboard.wait_for_text() == "keep"
    window.copy.clicked()
    assert clipboard.wait_for_text() == dual.text()
    window.refresh.clicked()
    visible(window, "partitions")
    assert window.latest == busy and window.heading.get_text() == "This disk has partitions"
    window.refresh.clicked()
    visible(window, "live")
    assert window.latest == live and window.heading.get_text() == "Live session only"
    assert clipboard.wait_for_text() == dual.text()
    window.copy.clicked()
    assert clipboard.wait_for_text() == live.text()
    called.clear()
    completed.clear()
    ready.clear()
    window.refresh.clicked()
    wait(called.is_set)
    window.close_button.clicked()
    ready.set()
    wait(completed.is_set)
    assert window.closed and window.latest is None
    assert not readings and clipboard.wait_for_text() == live.text()


def launcher(art):
    sample = snapshot("blank", "qemu", "amd64", "candidate")
    windows = []
    expired = []

    def create():
        window = Check(lambda: sample, art)
        windows.append(window)
        end = time.monotonic() + 8

        def close():
            if time.monotonic() >= end:
                expired.append(True)
                window.destroy()
                return False
            if window.busy or not window.get_mapped():
                return True
            event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
            event.keyval = Gdk.KEY_Escape
            window.emit("key-press-event", event)
            return False

        GLib.timeout_add(20, close)
        return window

    path = str(ROOT / "installer/blasto-guest")
    with patch.object(guest_window, "Check", create), patch.object(sys, "argv", [path, "--gui"]):
        try:
            runpy.run_path(path, run_name="__main__")
        except SystemExit as status:
            assert status.code == 0
        else:
            raise AssertionError("The window did not exit through the launcher")
    assert not expired and len(windows) == 1 and windows[0].closed


with TemporaryDirectory() as tmp:
    assets = Path(tmp)
    subprocess.run([ROOT / "scripts/brand-assets", assets], check=True)
    (assets / "lockup.png").rename(assets / "lockup-dark.png")
    exercise(assets)
    launcher(assets)
    print("VM check pages, layout, keyboard, clipboard, refresh, errors and close passed.")
