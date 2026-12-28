"""Build small, unmounted ext4 copies of the project's two live network defaults."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import preview
import clean

network = preview.network_defaults
STATE = (
    "etc/NetworkManager/system-connections", "var/lib/NetworkManager",
    "var/lib/dhcp", "var/lib/dhcpcd", "var/lib/systemd/network",
    "var/lib/iwd", "var/lib/bluetooth",
)


def populate(root, case):
    edition = "desktop" if case in (62, 63, 69, 84, 85, 91, 92) else "core"
    clean.write(root, "etc/skel/.profile", "# default\n", 0o644)
    clean.write(root, "etc/cloud/cloud-init.disabled", "", 0o644)
    clean.defaults(root, edition)
    plan = root / "etc/netplan/90-blasto.yaml"
    identity = root / "etc/machine-id"
    bus = root / "var/lib/dbus/machine-id"
    if case in (62, 100):
        for item in STATE:
            (root / item).mkdir(parents=True)
    if case in (66, 67):
        plan.with_name("99-test.yaml" if case == 66 else ".extra").write_bytes(plan.read_bytes())
    if case == 68:
        plan.write_bytes(plan.read_bytes().replace(b"e*", b"en"))
    if case == 69:
        plan.write_bytes(plan.read_bytes() + b"# retained\n")
    if case == 70:
        plan.chmod(0o644)
    if case == 73:
        plan.rename(root / "etc/alias")
        plan.symlink_to("../alias")
    if case in (74, 75):
        plan.parent.rename(root / "etc/other")
        if case == 74:
            plan.parent.symlink_to("other")
    if case == 76:
        (root / "etc/hostname").write_text("sample\n")
    if case == 77:
        (root / "etc/hostname").unlink()
    if case in (78, 79, 80):
        bus.unlink()
        if case == 78:
            bus.symlink_to("/etc/machine-xx")
        if case == 79:
            bus.touch()
    if case in (81, 82):
        identity.chmod(0o644)
        if case == 81:
            identity.write_text("0" * 32 + "\n")
            identity.chmod(0o444)
    if case in (83, 94):
        rule = "70-persistent-net.rules" if case == 83 else "90-display.rules"
        clean.write(root, "etc/udev/rules.d/" + rule, "# example\n", 0o644)
    if 84 <= case <= 89:
        clean.write(root, STATE[case - 84] + "/.private-test", "private-test\n", 0o600)
    if case == 90:
        (root / STATE[-1] / ".private-test").mkdir(parents=True)
    if case in (91, 92, 93):
        item = root / {91: STATE[0], 92: "etc/NetworkManager", 93: STATE[3]}[case]
        item.parent.mkdir(parents=True, exist_ok=True)
        if case == 93:
            item.touch()
        else:
            item.symlink_to("missing")
    if case == 95:
        (plan.parent / "odd\nname").touch()
    return {63: "core", 64: "desktop", 65: "other"}.get(case, edition)


def listing(case):
    dots = b"/2/040755/0/0/.//\n/2/040755/0/0/..//\n"
    if case == 99:
        result = subprocess.CompletedProcess([], 0, dots, b"debugfs 1.47.2\nRead error\n")
        with patch.object(subprocess, "run", return_value=result):
            network.read("fixture", "ls -p /")
    else:
        network.entries({96: b"", 97: dots + dots, 98: dots.splitlines()[0]}[case])


def check(case):
    if 96 <= case <= 99:
        listing(case)
        return
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        root, image = folder / "tree", folder / "network.ext4"
        edition = populate(root, case)
        with image.open("xb") as stream:
            stream.truncate(8 << 20)
        preview.capture("mkfs.ext4", "-q", "-F", "-d", root, image)
        # Simulate system ownership only on our temporary ext4 file.
        edits = []
        files = ("/etc/hostname", "/etc/netplan/90-blasto.yaml", "/etc/machine-id")
        for path in files:
            if path == files[0] and case == 77 or path == files[1] and case in (73, 74, 75):
                continue
            uid = 1 if case == 71 and path == files[1] else 0
            gid = 1 if case == 72 and path == files[1] else 0
            edits += [f"set_inode_field {path} uid {uid}\n", f"set_inode_field {path} gid {gid}\n"]
        preview.capture("debugfs", "-w", "-f", "-", image, stdin="".join(edits).encode())
        original = preview.digest(image)
        try:
            preview.check_system(image, edition)
        except ValueError as exc:
            assert "private-test" not in str(exc)
            raise
        finally:
            assert preview.digest(image) == original
