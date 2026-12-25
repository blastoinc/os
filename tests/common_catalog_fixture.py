"""Translate fixed BlastoSpec indices into native inputs and exact observed offer codes."""
KEYS = (
    "firefox", "chromium", "web", "w3m", "writer", "calc", "impress",
    "mail", "pdf", "calculator", "nano", "mutt", "vlc", "audacity",
    "gimp", "inkscape", "geany", "terminal", "git", "tmux", "htop",
    "vibe", "core", "apt:curl", "--option", "../launcher", "FIREFOX",
)
OFFERS = (
    "unavailable",
    "browse firefox-esr firefox-esr.desktop",
    "browse chromium chromium.desktop",
    "browse epiphany-browser org.gnome.Epiphany.desktop",
    "browse w3m -",
    "work libreoffice-writer libreoffice-writer.desktop",
    "work libreoffice-calc libreoffice-calc.desktop",
    "work libreoffice-impress libreoffice-impress.desktop",
    "work thunderbird thunderbird.desktop",
    "work atril atril.desktop",
    "work galculator galculator.desktop",
    "work nano -",
    "work mutt -",
    "media vlc vlc.desktop",
    "media audacity audacity.desktop",
    "create gimp gimp.desktop",
    "create inkscape org.inkscape.Inkscape.desktop",
    "develop geany geany.desktop",
    "develop qterminal qterminal.desktop",
    "develop git -",
    "develop tmux -",
    "develop htop -",
)


def measure(run, values):
    profile = ("desktop", "core", "unknown")[values["edition"]]
    line = run("common-app", profile, KEYS[values["app"]])
    return OFFERS.index(line)
