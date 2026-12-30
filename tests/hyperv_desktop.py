"""Desktop checks through the live guest's local console. No display capture."""
import shlex

LIVE = (b'test "$(cat /usr/lib/blasto-live/target-kind)" = blank && test -x /usr/bin/blasto-install && '
        b'test -x /usr/bin/blasto-guest && test -x /usr/bin/blasto-installer && '
        b'audit=$(dpkg --audit) && test -z "$audit" && '
        b'grep -Fxq "Exec=/usr/bin/blasto-guest --gui" /usr/local/share/applications/blasto-guest.desktop')
SESSION = (b'export DISPLAY=:0; for i in {1..240}; do pgrep -x lxqt-panel >/dev/null && '
           b'pgrep -x pcmanfm-qt >/dev/null && pgrep -x openbox >/dev/null && '
           b'xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q "window id" && break; sleep 1; done; '
           b'pgrep -x lxqt-panel && pgrep -x pcmanfm-qt && pgrep -x openbox && '
           b'xprop -root _NET_SUPPORTING_WM_CHECK | grep -q "window id" && '
           b'xrandr --current | grep -Eq " connected (primary )?[0-9]+x[0-9]+[+]"')
REPORT = (b'report=$(blasto-guest) && grep -Fxq "Blasto OS | desktop | amd64 | VM microsoft" <<<"$report" && '
          b'grep -Fxq "Boot | uefi | optical" <<<"$report" && grep -qF "[absent]" <<<"$report" && '
          b'grep -Fxq "Graphics | hyperv_drm" <<<"$report"')

# Run the installed GTK window against the real guest devices. Wait until mapped
# and idle, compare with a new CLI report, click Refresh and check it again.
WAIT = ("GLib.timeout_add(100,lambda: (w.busy or not w.get_mapped()) or Gtk.main_quit()); "
        "Gtk.main(); assert w.get_mapped() and w.latest and w.copy.get_sensitive() and w.refresh.get_sensitive(); "
        "assert w.heading.get_text()=='No virtual disk found'; "
        "assert w.latest.text()+'\\n'==subprocess.check_output(['/usr/bin/blasto-guest'],text=True,timeout=35); ")
WINDOW = ("import sys,subprocess; sys.path.insert(0,'/usr/lib/blasto-live'); "
          "from guest_window import Check,GLib,Gtk,style; style(); w=Check(); w.show_all(); " +
          WAIT + "old=w.latest; w.refresh.clicked(); assert w.busy and w.latest is None; " +
          WAIT + "assert old is not w.latest; w.close_button.clicked(); assert not w.get_mapped()")
GUI = shlex.join(["timeout", "120", "python3", "-I", "-c", WINDOW]).encode("ascii")


def desktop_checks(console):
    for label, command in ((b"LIVE", LIVE), (b"SESSION", SESSION), (b"REPORT", REPORT), (b"WINDOW", GUI)):
        console.check(label, command)
