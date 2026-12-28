"""An unprivileged, read-only view of the current live VM report."""
from pathlib import Path
import subprocess
from threading import Thread

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

import guest_report as guest


CSS = """
#check { font-family: "Geist", "Inter", sans-serif; }
#mast { background-image: none; background-color: #15141c; padding: 12px 20px; }
#section { color: #f0edf8; font-size: 0.87em; font-weight: bold; letter-spacing: 1.2px; }
#heading { font-family: "Outfit", "Geist", sans-serif; font-weight: bold; font-size: 1.48em; }
#summary { border-radius: 10px; padding: 12px 16px; }
#field { font-weight: bold; }
#fields { border: 1px solid; border-radius: 10px; padding: 12px 16px; }
#bar { padding: 12px 20px; border-top: 1px solid; }
#bar button { padding: 6px 14px; border-radius: 7px; font-weight: bold; }
#bar button:focus { outline: 2px solid; outline-offset: 2px; }
#copy { background-image: none; border: none; box-shadow: none; text-shadow: none; }
#copy:disabled { opacity: 0.55; }
"""
LIGHT = """
#check { color: #1c1a2b; background: #f7f7fb; }
#fields, #bar { border-color: #e0deea; background: #fff; }
#summary { background: #eeeafb; }
#symbol { color: #5e30b9; }
#note { color: #545269; }
#copy { color: white; background-color: #6332c7; }
#copy:hover { background-color: #4e259f; }
#bar button:focus { outline-color: #6332c7; }
"""
DARK = """
#check { color: #f5f4ff; background: #1d1c24; }
#fields, #bar { border-color: #46435a; background: #282731; }
#summary { background: #353046; }
#symbol { color: #d4bfff; }
#note { color: #c9c6df; }
#copy { color: #171420; background-color: #ff977a; }
#copy:hover { background-color: #ffb398; }
#bar button:focus { outline-color: #ff977a; }
"""


def style():
    settings = Gtk.Settings.get_default()
    dark = (settings.get_property("gtk-application-prefer-dark-theme")
            or "dark" in (settings.get_property("gtk-theme-name") or "").lower())
    provider = Gtk.CssProvider()
    provider.load_from_data((CSS + (DARK if dark else LIGHT)).encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def label(title, name, *, wrap=True):
    item = Gtk.Label(label=title, xalign=0)
    item.set_name(name)
    if wrap:
        item.set_line_wrap(True)
        item.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        item.set_max_width_chars(64)
    return item


def stack(gap=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)


def observe():
    return guest.collect(kind=guest.media_kind())


class Check(Gtk.Window):
    def __init__(self, read=observe, artwork=Path("/usr/share/blasto")):
        super().__init__(title="Blasto VM Check")
        self.read = read
        self.busy = self.closed = False
        self.latest = None
        self.connect("destroy", self.stop)
        self.connect("key-press-event", self.key)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_name("check")
        self.set_icon_name("blasto-os")
        display = self.get_display()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        self.set_default_size(min(area.width - 40, 696), min(area.height - 64, 500))
        root = stack()
        self.add(root)
        mast = Gtk.Box(spacing=12)
        mast.set_name("mast")
        mark = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(artwork / "lockup-dark.png"), 116, -1, True)
        mast.pack_start(Gtk.Image.new_from_pixbuf(mark), False, False, 0)
        mast.pack_end(label("VM CHECK", "section", wrap=False), False, False, 0)
        root.pack_start(mast, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_overlay_scrolling(False)
        self.body = stack(12)
        self.body.set_border_width(20)
        self.scroll.add(self.body)
        root.pack_start(self.scroll, True, True, 0)
        bar = Gtk.Box(spacing=10)
        bar.set_name("bar")
        root.pack_end(bar, False, False, 0)

        def button(text, action):
            control = Gtk.Button.new_with_mnemonic(text)
            control.connect("clicked", lambda _: action())
            return control

        self.refresh = button("_Refresh", self.reload)
        self.close_button = button("_Close", self.destroy)
        self.copy = button("Co_py report", self.copy_text)
        self.copy.set_name("copy")
        self.copy.set_tooltip_text("Copy the seven lines from blasto-guest. A shared clipboard can reach the host.")
        bar.pack_start(self.refresh, False, False, 0)
        bar.pack_end(self.copy, False, False, 0)
        bar.pack_end(self.close_button, False, False, 0)
        self.reload()

    def stop(self, *_):
        self.closed = True
        self.latest = None

    def key(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def copy_text(self):
        if self.latest is None:
            return
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.latest.text(), -1)
        self.copy.set_label("Co_pied")

    def reload(self):
        if self.closed or self.busy:
            return
        self.busy = True
        self.latest = None
        self.refresh.set_sensitive(False)
        self.copy.set_sensitive(False)
        self.copy.set_label("Co_py report")
        self.show_page("Checking this VM…", "Reading the live session and driver information.")

        def work():
            try:
                result = self.read()
                result.summary()
            except (OSError, ValueError, subprocess.SubprocessError):
                result = None
            GLib.idle_add(self.done, result)

        Thread(target=work, daemon=True).start()

    def done(self, data):
        if self.closed:
            return False
        self.busy = False
        self.refresh.set_sensitive(True)
        if data is None:
            self.show_page("VM check unavailable", "Use the current live ISO and try Refresh. "
                           "You can also run blasto-guest in a terminal.")
        else:
            self.latest = data
            self.show_page(*data.summary())
            self.copy.set_sensitive(True)
        return False

    def show_page(self, title, detail):
        for widget in self.body.get_children():
            widget.destroy()
        summary = stack(5)
        summary.set_name("summary")
        self.heading = label(title, "heading")
        summary.add(self.heading)
        summary.add(label(detail, "detail"))
        self.body.add(summary)
        data = self.latest
        if data is not None:
            grid = Gtk.Grid(column_spacing=12, row_spacing=14)
            grid.set_name("fields")
            icons = ("computer-symbolic", "media-optical-symbolic", "drive-harddisk-symbolic",
                     "video-display-symbolic", "network-wired-symbolic")
            for row, (key, value) in enumerate(data.rows()):
                icon = icons[row]
                image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
                image.set_name("symbol")
                text = label(value, "value")
                text.set_hexpand(True)
                field = label(key, "field", wrap=False)
                field.set_mnemonic_widget(text)
                grid.attach(image, 0, row, 1, 1)
                grid.attach(field, 1, row, 1, 1)
                grid.attach(text, 2, row, 1, 1)
            self.body.add(grid)
            self.body.add(label(data.note, "note"))
        self.body.show_all()
        self.scroll.get_vadjustment().set_value(0)


def start():
    if not Gtk.init_check()[0]:
        raise RuntimeError("A graphical session is required")
    style()
    window = Check()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
