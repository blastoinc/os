"""Call the same native Blasto policy before a download or a service handoff."""
import subprocess

from stack import require

SERVICES = ("Blasto Core with safety checks, Admin, Bots, Pulse, Vibe, "
            "Command Center and shared billing setup")


def route(policy, step, count, verified, login, answer="none"):
    value = subprocess.check_output([*policy, step, str(count), "verified" if verified else "missing",
                                     login, answer], stdin=subprocess.DEVNULL, text=True, timeout=10).strip()
    require(value != "core-required", "Blasto products require verified Stack Installer downloads for Core.")
    require(value != "owner-required", "Choose a password-protected local administrator for Blasto products.")
    require(value in ("offline", "review-stack", "download-stack", "run-installer", "keep-pending",
                      "download-clients", "allow-development"), "Unexpected product setup decision.")
    return value
