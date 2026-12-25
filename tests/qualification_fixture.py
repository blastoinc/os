"""Run the product qualification checks on temporary package and menu records."""
from pathlib import Path
from tempfile import TemporaryDirectory

from setup_fixture import products, stack
import qualify_products as qa


def measure(arch, run, case):
    if case >= 25:
        app, other = Path("/opt/app"), Path("/opt/other")
        before = {"0x1": other}
        first = [("0x1" if case == 26 else "0x2", other if case == 27 else app)]
        later = [] if case == 28 else first
        seen = qa.matching(before, {app}, first)
        return 4 if seen & qa.matching(before, {app}, later) else 0

    names = {1: ("vibe", "bots", "node", "command-center"), 2: ("command-center", "node"),
             3: qa.PRODUCTS, 4: (), 5: ("vibe", "vibe"), 6: ("other",), 7: ("core",)}.get(case, ("vibe",))
    try:
        names = qa.selection(names, profile="core" if case == 8 else "desktop", gui=case != 9,
                             fresh=case != 10, network={11: "internet", 12: "isolated", 13: "mirror"}.get(case, "offline"),
                             other=case == 14)
    except ValueError:
        return 0
    expected = {"trial": products.TRIAL}
    records = []
    for name in names:
        action = "install-link" if name in ("vibe", "bots", "pulse") else "install"
        package, *address = run("app-choice", name, action, "desktop", arch, arch).split()
        records.append(f"{package}\t{arch}\tinstalled")
        if address:
            expected[name], = address
    if case == 15:
        records.clear()
    if case == 16:
        records.append(f"node-desktop\t{arch}\tinstalled")
    if case == 17:
        records[0] = records[0].replace(arch, "arm64" if arch == "amd64" else "amd64")
    if case == 18:
        records[0] = records[0].replace("installed", "unpacked")
    if case == 19:
        records += records
    if case == 20:
        del expected["trial"]
    if case == 21:
        del expected["vibe"]
    if case == 22:
        expected["command-center"] = products.TRIAL + "?plan=command-center"
    if case == 23:
        expected["vibe"] += "&days=14"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stack.write_links(root, expected)
        links = {p.name: [line for line in p.read_text().splitlines() if line.startswith("Exec=")]
                 for p in root.rglob("*.desktop")}
        if case == 24:
            links["blasto-vibe-setup.desktop"].append("Exec=/usr/bin/other")
        try:
            qa.installed(arch, names, "\n".join(records), links)
        except ValueError:
            return 0
        plans = len(links) - 1
        return 3 if not plans else 1 if len(records) == 1 else 2
