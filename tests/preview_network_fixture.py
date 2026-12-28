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
    edition = "desktop" if case in (1, 2, 8, 23, 24, 30, 31) else "core"
    clean.write(root, "etc/skel/.profile", "# default\n", 0o644)
    clean.write(root, "etc/cloud/cloud-init.disabled", "", 0o644)
    clean.defaults(root, edition)
    plan = root / "etc/netplan/90-blasto.yaml"
    identity = root / "etc/machine-id"
    bus = root / "var/lib/dbus/machine-id"
    if case in (1, 39):
        for item in STATE:
            (root / item).mkdir(parents=True)
    if case in (5, 6):
        plan.with_name("99-test.yaml" if case == 5 else ".extra").write_bytes(plan.read_bytes())
    if case == 7:
        plan.write_bytes(plan.read_bytes().replace(b"e*", b"en"))
    if case == 8:
        plan.write_bytes(plan.read_bytes() + b"# retained\n")
    if case == 9:
        plan.chmod(0o644)
    if case == 12:
        plan.rename(root / "etc/alias")
        plan.symlink_to("../alias")
    if case in (13, 14):
        plan.parent.rename(root / "etc/other")
        if case == 13:
            plan.parent.symlink_to("other")
    if case == 15:
        (root / "etc/hostname").write_text("sample\n")
    if case == 16:
        (root / "etc/hostname").unlink()
    if case in (17, 18, 19):
        bus.unlink()
        if case == 17:
            bus.symlink_to("/etc/machine-xx")
        if case == 18:
            bus.touch()
    if case in (20, 21):
        identity.chmod(0o644)
        if case == 20:
            identity.write_text("0" * 32 + "\n")
            identity.chmod(0o444)
    if case in (22, 33):
        rule = "70-persistent-net.rules" if case == 22 else "90-display.rules"
        clean.write(root, "etc/udev/rules.d/" + rule, "# example\n", 0o644)
    if 23 <= case <= 28:
        clean.write(root, STATE[case - 23] + "/.private-test", "private-test\n", 0o600)
    if case == 29:
        (root / STATE[-1] / ".private-test").mkdir(parents=True)
    if case in (30, 31, 32):
        item = root / {30: STATE[0], 31: "etc/NetworkManager", 32: STATE[3]}[case]
        item.parent.mkdir(parents=True, exist_ok=True)
        if case == 32:
            item.touch()
        else:
            item.symlink_to("missing")
    if case == 34:
        (plan.parent / "odd\nname").touch()
    return {2: "core", 3: "desktop", 4: "other"}.get(case, edition)


def listing(case):
    dots = b"/2/040755/0/0/.//\n/2/040755/0/0/..//\n"
    if case == 38:
        result = subprocess.CompletedProcess([], 0, dots, b"debugfs 1.47.2\nRead error\n")
        with patch.object(subprocess, "run", return_value=result):
            network.read("fixture", "ls -p /")
    else:
        network.entries({35: b"", 36: dots + dots, 37: dots.splitlines()[0]}[case])


def check(case, *, combined=False, log=False):
    if 35 <= case <= 38:
        listing(case)
        return
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        root, image = folder / "tree", folder / "network.ext4"
        edition = populate(root, case)
        if log:
            clean.write(root, "var/log/blasto-setup.log", "old setup", 0o600)
        with image.open("xb") as stream:
            stream.truncate(8 << 20)
        preview.capture("mkfs.ext4", "-q", "-F", "-d", root, image)
        # Simulate system ownership only on our temporary ext4 file.
        edits = []
        files = ("/etc/hostname", "/etc/netplan/90-blasto.yaml", "/etc/machine-id")
        for path in files:
            if path == files[0] and case == 16 or path == files[1] and case in (12, 13, 14):
                continue
            uid = 1 if case == 10 and path == files[1] else 0
            gid = 1 if case == 11 and path == files[1] else 0
            edits += [f"set_inode_field {path} uid {uid}\n", f"set_inode_field {path} gid {gid}\n"]
        preview.capture("debugfs", "-w", "-f", "-", image, stdin="".join(edits).encode())
        original = preview.digest(image)
        try:
            if combined:
                preview.check_system(image, edition)
            else:
                network.check(image, edition)
        except ValueError as exc:
            assert "private-test" not in str(exc)
            raise
        finally:
            assert preview.digest(image) == original


def measure(case):
    try:
        check(case)
    except ValueError:
        return 0
    return 1
