"""Unprivileged JSON client for the live environment only."""
import json
import re
import resource
import subprocess

BACKEND = ["/usr/bin/sudo", "-n", "--", "/usr/lib/blasto-live/action"]


class BeforeWrite(RuntimeError):
    """Setup stopped before acquiring the disk for writing."""


def review_space(plan):
    pair = plan["windows"]
    return (f"Use {pair['capacity']} MiB starting at {pair['start']} MiB. "
            f"Format only {pair['boot']} (128 MiB boot) and {pair['system']} (Btrfs). "
            "Put the Blasto menu first in the UEFI boot order. Windows starts by default after 10 seconds.")


def confirmed(plan, value):
    # The service verifies the code independently against both GPT copies.
    if "windows" in plan:
        return bool(re.fullmatch(re.escape(plan["confirmation"]) + r" [0-9A-F]{4}(?:-[0-9A-F]{4}){3}", value))
    return value == plan["confirmation"]


def edit_products(plan):
    # Keep the disk and catalog, but invalidate consent-dependent review data
    # before the owner can skip or choose a different set of products.
    return dict(plan, downloads=None)


def download_review(plan):
    order = plan.get("downloads")
    if not order:
        return ""
    size = (order["bytes"] + 1048575) // 1048576
    return (f"Blasto Core required. Download Stack Installer and dependencies ({size} MiB) now.\n"
            f"After reboot, Finish Blasto setup asks separately to set up {order['services']}. "
            "Apps wait until you agree and Core setup succeeds.")


def progress_details(value):
    """Use the same phase label in both clients. The meter covers one region only."""
    if isinstance(value, str):
        return value, None
    regions = {"disk": "the virtual disk", "boot": "the Blasto boot partition",
               "system": "the Blasto system partition"}
    if isinstance(value, dict) and set(value) == {"region", "percent"}:
        name, percent = value["region"], value["percent"]
        if isinstance(name, str) and name in regions and type(percent) is int and 0 <= percent <= 100:
            return f"Checking {regions[name]} · {percent}%", percent
    raise ValueError("Invalid disk check progress.")


def print_progress(value):
    print(progress_details(value)[0], flush=True)


def request(op, confirmation="", progress=print_progress, apps=None, trial=False, account=None, docker=False, *,
            development=False, encrypted=False, unlock=None):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    result = None
    with subprocess.Popen(BACKEND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        data = {"action": op, "confirmation": confirmation, "apps": {} if apps is None else apps, "trial": trial}
        if docker:
            data["docker"] = docker
        if encrypted:
            data["encrypted"] = True
            if op == "install":
                data["unlock"] = unlock
        if op == "install":
            data["account"] = account
            if development:
                data["development"] = development
        proc.stdin.write(json.dumps(data) + "\n")
        proc.stdin.close()
        for line in proc.stdout:
            response = json.loads(line)
            if "progress" in response:
                progress(response["progress"])
            elif "error" in response:
                if response.get("before_write") is True:
                    raise BeforeWrite(response["error"])
                raise RuntimeError(response["error"])
            else:
                result = response
        if proc.wait() or not result:
            raise RuntimeError("Cannot contact the live installer service.")
    return result
