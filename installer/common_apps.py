"""Common app selection for the installed system. No downloads during browsing."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess

LIB = Path("/usr/lib/blasto")
POLICY = (str(LIB / "common-app"),)
HELPER = str(LIB / "install-common")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"}
GOALS = {
    "browse": ("Browse the web", "web-browser-symbolic"),
    "work": ("Work and study", "x-office-document-symbolic"),
    "media": ("Play music and video", "audio-headphones-symbolic"),
    "create": ("Edit photos and draw", "applications-graphics-symbolic"),
    "develop": ("Code and use the terminal", "utilities-terminal-symbolic"),
    "all": ("See all apps", "view-grid-symbolic"),
}
# Labels and explanations only. The native program selects the package,
# available profile, activity and launcher. IDs never double as APT arguments.
LABELS = {
    "firefox": ("Firefox ESR", "Browse the web with tracking protection."),
    "chromium": ("Chromium", "Use Chromium-based sites and web apps."),
    "web": ("GNOME Web", "Try a simple browser powered by WebKit."),
    "w3m": ("w3m", "Read web pages in the terminal."),
    "writer": ("LibreOffice Writer", "Write letters, reports and documents."),
    "calc": ("LibreOffice Calc", "Build spreadsheets and charts."),
    "impress": ("LibreOffice Impress", "Make slide presentations."),
    "mail": ("Thunderbird", "Read email and manage calendars."),
    "pdf": ("Atril", "Read PDFs and other documents."),
    "calculator": ("Calculator", "Work with everyday and scientific calculations."),
    "nano": ("Nano", "Edit text and configuration files."),
    "mutt": ("Mutt", "Manage email from the terminal."),
    "vlc": ("VLC", "Watch videos and listen to music."),
    "audacity": ("Audacity", "Record and edit audio."),
    "gimp": ("GIMP", "Retouch photos and edit images."),
    "inkscape": ("Inkscape", "Draw logos and vector graphics."),
    "geany": ("Geany", "Write code with a lightweight editor."),
    "terminal": ("QTerminal", "Run commands and scripts."),
    "git": ("Git", "Track code changes in the terminal."),
    "tmux": ("tmux", "Keep terminal sessions running."),
    "htop": ("htop", "Monitor processes in the terminal."),
}


class Problem(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise Problem(reason)


@dataclass(frozen=True)
class App:
    key: str
    title: str
    description: str
    goal: str
    package: str
    launcher: str


def profile():
    return "desktop" if (LIB / "common_gui.py").is_file() else "core"


def lookup(edition, key, policy=POLICY):
    require(edition in ("core", "desktop") and key in LABELS, "Unknown app or system profile.")
    line = subprocess.check_output([*policy, edition, key], text=True, env=ENV,
                                   stdin=subprocess.DEVNULL, timeout=10).strip()
    if line == "unavailable":
        return None
    fields = line.split()
    require(len(fields) == 3 and fields[0] in GOALS and fields[0] != "all"
            and re.fullmatch(r"[a-z0-9][a-z0-9.+-]+", fields[1])
            and (fields[2] == "-" or (edition == "desktop" and
                 re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+\.desktop", fields[2]))),
            "Invalid common app data.")
    return App(key, *LABELS[key], fields[0], fields[1], "" if fields[2] == "-" else fields[2])


def catalog(edition, policy=POLICY):
    return tuple(app for key in LABELS if (app := lookup(edition, key, policy)))


def choices(apps, goal):
    require(goal in GOALS, "Choose an activity from the list.")
    return tuple(app for app in apps if goal == "all" or app.goal == goal)


def activities(apps):
    return [key for key in GOALS if choices(apps, key)]


def installed():
    arch = subprocess.check_output(["/usr/bin/dpkg", "--print-architecture"], env=ENV,
                                   text=True, stdin=subprocess.DEVNULL, timeout=20).strip()
    require(arch in ("amd64", "arm64"), "Unsupported CPU.")
    output = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f=${Package}\t${db:Status-Status}\t${Architecture}\n"],
        env=ENV, text=True, stdin=subprocess.DEVNULL, timeout=30)
    result = set()
    for line in output.splitlines():
        name, state, cpu = line.split("\t")
        if state == "installed" and cpu in ("all", arch):
            result.add(name)
    return result


@dataclass(frozen=True)
class Plan:
    install: tuple
    shortcuts: tuple


def review(apps, present, picks, pins):
    available = {a.key for a in apps if a.package not in present}
    require(picks <= available, "Review the apps that still need installation.")
    eligible = {a.key for a in apps if a.launcher and (a.key in picks or a.package in present)}
    require(pins <= eligible, "Select the app before choosing a shortcut.")
    require(picks or pins, "Choose an app or shortcut, or skip this step.")
    return Plan(tuple(a for a in apps if a.key in picks), tuple(a for a in apps if a.key in pins))


def describe(plan):
    lines = []
    if plan.install:
        lines.append("Install from Debian\n" + ", ".join(a.title for a in plan.install))
        lines.append("You’ll need internet and administrator approval. APT downloads the apps and their "
                     "dependencies. Blasto OS makes a checkpoint before changing packages.")
    if plan.shortcuts:
        lines.append("Add to your desktop\n" + ", ".join(a.title for a in plan.shortcuts))
    return "\n\n".join(lines)


def apply(plan, graphical, progress):
    require(os.geteuid() != 0, "Open Common Apps as your regular user.")
    if plan.install:
        progress("Approve the installation when prompted. Downloads can take a few minutes.")
        auth = ["/usr/bin/pkexec"] if graphical else ["/usr/bin/sudo", "--"]
        command = [*auth, HELPER, *(app.key for app in plan.install)]
        # The system agent or sudo handles authentication. No passwords enter this program.
        proc = subprocess.run(command, cwd="/", stdin=subprocess.DEVNULL if graphical else None,
                              stdout=subprocess.DEVNULL if graphical else None,
                              stderr=subprocess.DEVNULL if graphical else None)
        if proc.returncode == 20:
            raise Problem("Could not refresh Debian’s signed package lists. Check your connection and try again.")
        if proc.returncode == 21:
            raise Problem("Installation stopped. Check free space and APT, then review your choices again. "
                          "Some packages may already be installed.")
        if proc.returncode == 22:
            raise Problem("The system checkpoint service or package setup is unavailable. Check your installation.")
        if proc.returncode == 23:
            raise Problem("Could not create the temporary Btrfs download cache. Check free space and try again.")
        if proc.returncode == 24:
            raise Problem("The download cache could not be removed. Check installed apps and free space "
                          "before trying again. No shortcuts were added.")
        require(proc.returncode == 0, "Installation was cancelled or not authorized. No shortcuts were added.")
    present = installed()
    require(all(a.package in present for a in plan.install + plan.shortcuts),
            "An app is missing. Review your installed apps and try again.")
    if plan.shortcuts:
        progress("Adding your shortcuts…")
        from common_desktop import add_shortcuts
        add_shortcuts(plan.shortcuts)
    return present
