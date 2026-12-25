"""Common Apps for the installed LXQt desktop. GTK stays unprivileged."""
from pathlib import Path
import subprocess
from threading import Thread

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

import common_apps as common

CSS = """
#common { font-family: "Geist", "Inter", sans-serif; }
#mast { background: #15141c; padding: 12px 22px; }
#brand { color: #e8e6f2; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#heading { font-family: "Outfit", "Geist", sans-serif; font-size: 24px; font-weight: 700; }
#name { font-size: 14px; font-weight: 700; }
#hint { font-size: 13px; }
#tile, #row { border: 1px solid; border-radius: 10px; padding: 10px 12px;
              background-image: none; box-shadow: none; text-shadow: none; }
#tile { padding: 14px; }
#tile:focus, #go:focus { outline: 2px solid; outline-offset: 2px; }
#go { padding: 8px 18px; border: none; border-radius: 8px; font-weight: bold;
      box-shadow: none; text-shadow: none; background-image: none; }
#go:disabled { opacity: 0.55; }
"""
LIGHT = """
#common { background-color: #f7f7fc; color: #17162b; }
#tile, #row { background-color: #ffffff; border-color: #dedef0; color: #17162b; }
#tile:hover { border-color: #6e40cb; background-color: #f4f0ff; }
#go { background-color: #6634c9; color: white; }
#go:hover { background-color: #5126ac; }
#hint { color: #595771; }
#symbol, #status, #step { color: #6433c1; font-weight: 700; }
#tile:focus, #go:focus { outline-color: #6634c9; }
"""
DARK = """
#common { background-color: #1e1d24; color: #f6f5fa; }
#tile, #row { background-color: #282731; border-color: #46435a; color: #f6f5fa; }
#tile:hover { border-color: #ff9073; background-color: #363346; }
#go { background-color: #ff9073; color: #171420; }
#go:hover { background-color: #ffab8e; }
#hint { color: #c6c4da; }
#symbol, #status, #step { color: #ff9a7d; font-weight: 700; }
#tile:focus, #go:focus { outline-color: #ff9073; }
"""


def label(message, style="hint", width=60):
    widget = Gtk.Label(label=message, xalign=0)
    widget.set_name(style)
    widget.set_line_wrap(True)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    widget.set_max_width_chars(width)
    return widget


def column(gap=6):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)


def button(title, action):
    widget = Gtk.Button.new_with_label(title)
    widget.connect("clicked", lambda _: action())
    return widget


class Guide(Gtk.Window):
    def __init__(self, first, artwork=Path("/usr/share/blasto")):
        super().__init__(title="Common Apps")
        self.set_name("common")
        self.set_icon_name("blasto-os")
        self.set_position(Gtk.WindowPosition.CENTER)
        screen = Gdk.Display.get_default()
        area = (screen.get_primary_monitor() or screen.get_monitor(0)).get_workarea()
        self.set_default_size(min(764, area.width - 32), min(576, area.height - 58))
        self.compact = area.width < 740
        self.busy = False
        self.connect("delete-event", lambda *_: self.busy)
        self.frame = column(0)
        self.add(self.frame)
        mast = Gtk.Box(spacing=12)
        mast.set_name("mast")
        mark = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(artwork / "lockup-dark.png"), 114, -1, True)
        mast.pack_start(Gtk.Image.new_from_pixbuf(mark), False, False, 0)
        caption = "FINAL SETUP   /   COMMON APPS" if first else "COMMON APPS"
        tag = label(caption, "brand")
        tag.set_line_wrap(False)
        mast.pack_end(tag, False, False, 0)
        self.frame.pack_start(mast, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_overlay_scrolling(False)
        self.body = column(10)
        self.body.set_border_width(20)
        self.scroll.add(self.body)
        self.frame.pack_start(self.scroll, True, True, 0)
        self.bar = Gtk.Box(spacing=10)
        self.bar.set_border_width(14)
        self.frame.pack_end(self.bar, False, False, 0)
        self.picks, self.pins = set(), set()
        self.goal = "all"
        self.reload()

    def reload(self):
        try:
            self.apps = common.catalog("desktop")
            self.present = common.installed()
            self.picks.clear()
            self.pins.clear()
            self.start()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            self.error("The local app list is unavailable. Check APT and reopen Common Apps.")

    def page(self, step, heading, message, *, beside_step=None):
        for box in (self.body, self.bar):
            for item in box.get_children():
                item.destroy()
        if step:
            marker = label(step, "step")
            if beside_step is not None:
                line = Gtk.Box(spacing=8)
                line.pack_start(marker, True, True, 0)
                line.pack_end(beside_step, False, False, 0)
                self.body.add(line)
            else:
                self.body.add(marker)
        self.body.add(label(heading, "heading"))
        if message:
            self.body.add(label(message, width=80))
        self.scroll.get_vadjustment().set_value(0)

    def actions(self, title=None, action=None, back=None, close="Skip for now"):
        if back:
            self.bar.pack_start(button("Back", back), False, False, 0)
        if title:
            self.primary = button(title, action)
            self.primary.set_name("go")
            self.bar.pack_end(self.primary, False, False, 0)
        if close:
            self.bar.pack_end(button(close, self.destroy), False, False, 0)
        self.show_all()

    def start(self):
        self.page("", "What would you like to do first?",
                  "Choose a starting point. You can always reopen Common Apps from the menu.")
        grid = Gtk.Grid(column_spacing=10, row_spacing=10, column_homogeneous=True)
        self.body.pack_start(grid, True, True, 3)
        cols = 1 if self.compact else 2
        for index, goal in enumerate(common.activities(self.apps)):
            title, icon = common.GOALS[goal]
            tile = Gtk.Button()
            tile.set_name("tile")
            tile.set_vexpand(True)
            tile.get_accessible().set_name(title)
            tile.connect("clicked", lambda _, g=goal: self.select(g))
            row = Gtk.Box(spacing=12)
            symbol = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            symbol.set_name("symbol")
            row.pack_start(symbol, False, False, 0)
            captions = column(3)
            captions.set_valign(Gtk.Align.CENTER)
            captions.add(label(title, "name", 25))
            samples = ", ".join(a.title for a in common.choices(self.apps, goal)[:2])
            captions.add(label(samples if goal != "all" else "Browse the full list", width=28))
            row.pack_start(captions, True, True, 0)
            tile.add(row)
            grid.attach(tile, index % cols, index // cols, 1, 1)
        if self.picks:
            self.actions("Review selection", self.shortcuts)
        else:
            self.actions()

    def row(self, app, *, shortcut=False):
        box = Gtk.Box(spacing=12)
        box.set_name("row")
        info = column(2)
        info.add(label(app.title, "name", 34))
        detail = app.description
        if not app.launcher:
            detail += " Terminal only."
        info.add(label(detail, width=52))
        box.pack_start(info, True, True, 0)
        if not shortcut and app.package in self.present:
            box.pack_end(label("Installed", "status"), False, False, 0)
        else:
            action = "Add to desktop" if shortcut else "Install"
            check = Gtk.CheckButton.new_with_label(action)
            check.get_accessible().set_name(action + " · " + app.title)
            check.set_active(app.key in (self.pins if shortcut else self.picks))
            check.connect("toggled", self.toggle, app, shortcut)
            box.pack_end(check, False, False, 0)
        self.body.add(box)

    def toggle(self, check, app, shortcut):
        selection = self.pins if shortcut else self.picks
        if check.get_active():
            selection.add(app.key)
        else:
            selection.discard(app.key)
            if not shortcut:
                self.pins.discard(app.key)
        self.update(shortcut)

    def eligible(self):
        return [a for a in self.apps if a.launcher and (a.key in self.picks or a.package in self.present)
                and (a.key in self.picks or a.key in self.pins or self.goal in (a.goal, "all"))]

    def update(self, shortcut):
        count = len(self.picks)
        if shortcut:
            self.primary.set_sensitive(bool(count or self.pins))
        else:
            self.primary.set_sensitive(bool(count or self.eligible()))
            self.primary.set_label("Continue" if not count else f"Continue ({count})")

    def select(self, goal):
        self.goal = goal
        title = "All apps" if goal == "all" else common.GOALS[goal][0]
        # Four footer buttons can force the window off a small screen when the
        # selection count appears. Keep every action available with large text.
        more = button("All apps", lambda: self.select("all")) if goal != "all" else None
        self.page("CHOOSE APPS", title,
                  "Choose what to install. You can also add shortcuts for apps you already have.",
                  beside_step=more if self.compact else None)
        for app in common.choices(self.apps, goal):
            self.row(app)
        self.actions("Continue", self.shortcuts, self.start)
        if more is not None and not self.compact:
            self.bar.pack_start(more, False, False, 0)
            self.bar.show_all()
        self.update(False)

    def shortcuts(self):
        eligible = self.eligible()
        if not eligible:
            self.review()
            return
        self.page("SHORTCUTS", "Add shortcuts to your desktop?",
                  "Pick any you want. Leave the rest unchecked to keep them in the app menu only.")
        for app in eligible:
            self.row(app, shortcut=True)
        self.actions("Review", self.review, lambda: self.select(self.goal))
        self.update(True)

    def review(self):
        plan = common.review(self.apps, self.present, self.picks, self.pins)
        self.page("REVIEW", "Check your choices", "")
        block = column(8)
        block.set_name("row")
        for group in common.describe(plan).split("\n\n"):
            lines = group.split("\n", 1)
            if len(lines) == 2:
                block.add(label(lines[0], "name"))
            block.add(label(lines[-1]))
        self.body.add(block)
        back = self.shortcuts if self.eligible() else lambda: self.select(self.goal)
        self.actions("Install apps" if plan.install else "Add shortcuts", lambda: self.apply(plan), back)

    def apply(self, plan):
        if self.busy:
            return
        self.busy = True
        self.page("", "Setting up your apps", "Keep this window open while setup finishes.")
        message = label("Preparing your choices…")
        self.body.add(message)
        spinner = Gtk.Spinner()
        spinner.start()
        self.body.add(spinner)
        self.actions(close=None)

        def worker():
            try:
                common.apply(plan, True, lambda line: GLib.idle_add(message.set_text, line))
            except common.Problem as exc:
                GLib.idle_add(self.error, str(exc))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                GLib.idle_add(self.error, "Check your installed apps and desktop folder, then try again.")
            else:
                GLib.idle_add(self.finished, plan)
        Thread(target=worker).start()

    def error(self, message):
        self.busy = False
        self.page("", "Setup paused", message)
        self.body.add(label("You can keep using Blasto OS and reopen Common Apps later."))
        self.actions("Choose again", self.reload, close="Close")

    def finished(self, plan):
        self.busy = False
        self.page("", "Your apps are ready", "Open Common Apps from the menu whenever you want to add more.")
        if plan.install:
            self.body.add(label("Installed", "name"))
            self.body.add(label(", ".join(a.title for a in plan.install)))
        if plan.shortcuts:
            self.body.add(label("On your desktop", "name"))
            self.body.add(label(", ".join(a.title for a in plan.shortcuts)))
        self.actions("Done", self.destroy, close=None)
        self.bar.pack_start(button("Choose more", self.reload), False, False, 0)
        self.bar.show_all()


def style():
    settings = Gtk.Settings.get_default()
    dark = (settings.get_property("gtk-application-prefer-dark-theme")
            or "dark" in (settings.get_property("gtk-theme-name") or "").lower())
    provider = Gtk.CssProvider()
    provider.load_from_data((CSS + (DARK if dark else LIGHT)).encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def start(first=False):
    style()
    window = Guide(first)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
