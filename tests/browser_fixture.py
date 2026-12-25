"""Check the actual menu entries and policy without opening a browser on the build host."""
from pathlib import Path
from tempfile import TemporaryDirectory

from setup_fixture import products, stack
import trial_browser as browser


def measure(arch, run, case):
    plan = ("vibe", "bots", "pulse", "trial", "command-center", "other")[case] if case < 6 else "vibe"
    try:
        option = browser.selection(plan, profile="core" if case == 6 else "desktop",
                                   fresh=case != 7, gui=case == 8, apps=case == 9,
                                   network={10: "internet", 11: "isolated"}.get(case, "offline"))
    except ValueError:
        return 0
    if plan == "trial":
        assert option == b" --trial"
        address = products.TRIAL
    else:
        assert option == b" --link " + plan.encode()
        address = run("app-choice", plan, "link", "desktop", arch, "absent")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stack.write_links(root, {plan: address})
        entry, = root.rglob("*.desktop")
        command, = [line[5:] for line in entry.read_text().splitlines() if line.startswith("Exec=")]
        links = [entry.name]
        if case == 14:
            links.append("blasto-bots-setup.desktop")
        if case == 15:
            links.clear()
        if case == 16:
            command = command.replace("plan=vibe", "plan=vibe&days=14")
        if case == 17:
            command = command.replace("plan=vibe", "plan=bots")
        if case == 18:
            command = command.replace("xdg-open", "other")
        if case == 19:
            command = command.replace("https:", "http:")
        interfaces = {12: ["lo", "eth0"], 13: []}.get(case, ["lo"])
        try:
            browser.validate(plan, command, interfaces, links)
        except ValueError:
            return 0
        return 1 if option.startswith(b" --link ") else 2
