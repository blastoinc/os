"""Check the actual menu entries and policy without opening a browser on the build host."""
from pathlib import Path
from tempfile import TemporaryDirectory

from setup_fixture import stack
import link_browser as browser


def measure(arch, run, case):
    page = ("vibe", "bots", "pulse", "node", "command-center", "other")[case] if case < 6 else "vibe"
    fixture = case in (9, 20, 21, 22)
    page = {9: "bots", 20: "vibe", 21: "pulse", 22: "node"}.get(case, page)
    try:
        option = browser.selection(page, profile="core" if case == 6 else "desktop",
                                   fresh=case != 7, gui=case == 8, apps=fixture,
                                   network={10: "internet", 11: "isolated", 23: "mirror"}.get(case, "offline"))
    except ValueError:
        return 0
    assert option == b" --link " + page.encode()
    address = run("app-choice", page, "link", "desktop", arch, "absent")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stack.write_links(root, {page: address})
        entry, = root.rglob("*.desktop")
        command, = [line[5:] for line in entry.read_text().splitlines() if line.startswith("Exec=")]
        links = [entry.name]
        if case == 14:
            links.append("blasto-bots-setup.desktop")
        if case == 15:
            links.clear()
        if case == 16:
            command = command.replace("/vibe/", "/vibe/?days=14")
        if case == 17:
            command = command.replace("/vibe/", "/bots/")
        if case == 18:
            command = command.replace("xdg-open", "other")
        if case == 19:
            command = command.replace("https:", "http:")
        interfaces = {12: ["lo", "eth0"], 13: []}.get(case, ["lo"])
        try:
            browser.validate(page, command, interfaces, links)
        except ValueError:
            return 0
        copied = {24: "", 25: browser.url("bots"), 26: address + "?days=1",
                  27: address.replace("https:", "http:"), 29: None}.get(case, address)
        if not browser.matches(page, copied, case != 28):
            return 0
        return 1
