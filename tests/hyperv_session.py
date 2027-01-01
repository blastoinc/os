"""Test a freshly installed, disconnected Desktop with its disposable owner."""
from contextlib import redirect_stdout
import inspect
import io
from pathlib import Path
import re
import subprocess

import common_guest
from hyperv_console import NAME, TOKEN
from hyperv_exchange import require

SCRIPT = Path(__file__).resolve().parent / "windows" / "hyperv-owner.ps1"
ID = re.compile(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}")
FAIL = b" || printf '\\nHV_%s\\n' FAILURE"
PHASES = ("installed", "unchanged", "restored")
ABSENT = b'test ! -e "$HOME/Desktop/firefox-esr.desktop" && test ! -L "$HOME/Desktop/firefox-esr.desktop"'
SHORTCUT = (b'file=$HOME/Desktop/firefox-esr.desktop && test -f "$file" && ! test -L "$file" && '
            b'test -O "$file" && test "$(stat -c %a "$file")" = 700 && '
            b'cmp "$file" /usr/share/applications/firefox-esr.desktop')
SESSION = (b'export DISPLAY=:0; for i in {1..240}; do pgrep -x lxqt-panel >/dev/null && '
           b'pgrep -x pcmanfm-qt >/dev/null && xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null '
           b'| grep -q "window id" && break; sleep 1; done; '
           b'pgrep -x lxqt-panel >/dev/null && pgrep -x pcmanfm-qt >/dev/null && '
           b'pgrep -x openbox >/dev/null && xwininfo -root >/dev/null && sleep 15')
PROMPT = (b'for i in {1..120}; do sudo -n grep -Fq "%s" /dev/vcs1 && break; sleep 1; done; '
          b'sudo -n grep -Fq "%s" /dev/vcs1 && test "$(cat /sys/class/tty/tty0/active)" = tty1')


def keyboard(name, identity, disk, value):
    # Only the fixed owner name or the random credential that drive() created.
    # Pass it to the guest keyboard over stdin. Never put it in process arguments.
    require(NAME.fullmatch(name) and ID.fullmatch(identity) and identity != "00000000-0000-0000-0000-000000000000"
            and re.fullmatch("[a-f0-9]{32}", disk), "Missing VM identity.")
    require(value == b"blasto" or re.fullmatch(rb"[0-9a-f]{48}", value), "Unknown test input.")
    task = ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(SCRIPT),
            "-GuestName", name, "-GuestId", identity, "-Folder", disk]
    try:
        completed = subprocess.run(task, input=value + b"\n", timeout=55, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("The virtual keyboard is unavailable.") from None
    require(completed.returncode == 0, "The guest keyboard test failed.")


def firefox(token):
    """Execute only in the guest. Read a local test page using a new Firefox profile."""
    import os
    from pathlib import Path
    import re
    import subprocess
    import tempfile
    import time

    def demand(condition):
        if not condition:
            raise ValueError("Unexpected browser state")

    demand(os.getuid() != 0 and os.environ.get("DISPLAY") == ":0" and re.fullmatch("[a-f0-9]{32}", token))
    demand([p.name for p in Path("/sys/class/net").iterdir()] == ["lo"])
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        profile = folder / "profile"
        profile.mkdir(mode=0o700)
        (profile / "user.js").write_text(
            'user_pref("browser.shell.checkDefaultBrowser", false);\n'
            'user_pref("browser.aboutwelcome.enabled", false);\n'
            'user_pref("browser.startup.homepage_override.mstone", "ignore");\n')
        page = folder / "offline.html"
        page.write_text('<!doctype html><meta charset="utf-8"><title>Starting</title>'
                        '<h1>Blasto OS</h1><p>Local browser test</p>'
                        '<script>document.title = "Blasto " + "' + token + '"</script>')
        browser = ["/usr/bin/firefox-esr", "--no-remote", "--profile", profile, "--kiosk", page.as_uri()]
        with subprocess.Popen(browser, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(180):
                    demand(proc.poll() is None)
                    titles = subprocess.check_output(["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                                                     text=True, timeout=5)
                    active = re.search(r"0x[0-9a-f]+", titles)
                    if active:
                        reply = subprocess.run(["xprop", "-id", active[0], "_NET_WM_PID", "_NET_WM_NAME"],
                                               timeout=5, text=True, capture_output=True)
                        if (reply.returncode == 0 and "Blasto " + token in reply.stdout and
                                f"_NET_WM_PID(CARDINAL) = {proc.pid}" in reply.stdout.splitlines()):
                            break
                    time.sleep(1)
                else:
                    raise TimeoutError("Local page was not visible")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)
                    raise
    print("\nHV_BROWSER_" + token, flush=True)


class Guide:
    """Use the same menu choices as the offline Linux guest tests."""

    def __init__(self, session):
        self.session = session

    def wait(self, pattern):
        result = self.session.expect(pattern)
        if pattern == b"BLASTO_COMMON_OK":
            self.session.shell("welcome")
        return result

    def send(self, command):
        if command.startswith(b"blasto-apps --cli "):
            require(command == b"blasto-apps --cli || printf 'BLASTO_%s_FAILED\\n' TEST", "Unexpected menu.")
            command = b"blasto-apps --cli" + FAIL
        self.session.send(command)
        if command.startswith((b"blasto-apps --gui ", b"for i in {1..100};")):
            self.session.shell("welcome")


# Waits in common_guest.choose for Browse the web, no packages and one
# existing Firefox launcher. Only the second pass may reach the success line.
QUESTIONS = ("start", "activity", "apps", "shortcut", "confirm")
PICKER = {"decline": (*QUESTIONS, "exit"), "apply": (*QUESTIONS, "success", "exit")}


class ShortcutGuide(Guide):
    """Give each terminal prompt a fixed public name without logging replies."""

    def choose(self, confirm):
        self.action = "apply" if confirm else "decline"
        self.requests = list(PICKER[self.action])
        self.session.phase = self.action
        common_guest.choose(self, b"Browse the web", None, b"Firefox ESR", confirm=confirm)
        require(not self.requests, "Missing shortcut questions.")
        self.session.shell("apps")

    def wait(self, pattern):
        require(self.requests, "Unexpected shortcut question.")
        self.session.phase = self.action + "-" + self.requests.pop(0)
        return super().wait(pattern)


def open_page(session):
    require(TOKEN.fullmatch(session.nonce), "Missing browser check.")
    session.phase = "browser"
    session.send(b"timeout 235 python3 -I - <<'HVPAGE' || printf '\\nHV_%s\\n' FAILURE")
    for line in inspect.getsource(firefox).splitlines():
        session.send(line.encode("ascii"))
    session.send(b"firefox('" + session.nonce + b"')")
    session.send(b"HVPAGE")
    session.expect(rb"(?:^|[\r\n])HV_BROWSER_" + session.nonce + rb"\r?\n")
    session.shell("browser")


def pending(stream):
    """Read the byte count on the unbuffered Windows pipe without consuming data."""
    import _winapi
    import msvcrt

    handle = msvcrt.get_osfhandle(stream.fileno())
    return _winapi.PeekNamedPipe(handle)[0] != 0


def sign_in(session, password, type_keys):
    """Check tty1 separately before each virtual keyboard entry."""
    def empty(label):
        try:
            clear = not session.buffer and not pending(session.stream.stream)
        except (OSError, ValueError):
            clear = False
        if not clear:
            session.stream.enter(label.decode("ascii") + "-pending")
            raise ValueError("Unexpected data at the keyboard check.")

    for label, prompt, reply in ((b"TTYNAME", b"blasto login:", b"blasto"),
                                 (b"TTYPASS", b"Password:", password)):
        empty(label)
        session.check(label, PROMPT % (prompt, prompt))
        empty(label)
        type_keys(reply)


def shortcut(session, phase):
    if phase == "installed":
        session.check(b"ABSENT", ABSENT)
        picker = ShortcutGuide(session)
        picker.choose(False)
        session.check(b"CANCELLED", ABSENT)
        picker.choose(True)
    session.check(b"SHORTCUT", SHORTCUT)


def verify(session, phase, password, type_keys):
    require(phase in PHASES and re.fullmatch(rb"[a-f0-9]{48}", password), "Invalid owner check.")
    guide = Guide(session)
    shortcut(session, phase)
    sign_in(session, password, type_keys)
    session.check(b"LXQT", SESSION)
    session.phase = "welcome"
    # Only the fixed acknowledgement may reach the session controller.
    with redirect_stdout(io.StringIO()):
        common_guest.welcome(guide, phase, FAIL)
    if phase in ("installed", "restored"):
        open_page(session)
    session.check(b"FINAL", SHORTCUT + b' && test "$(ls /sys/class/net)" = lo')
