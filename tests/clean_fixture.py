"""Measure the actual copy and reset code against disposable file trees."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
import clean
import audit

STATE = {
    2: ("home/blasto/.config/lxqt/panel.conf", "root/.bash_history", "var/lib/wtmpdb/wtmp.db"),
    3: ("etc/machine-id", "var/lib/dbus/machine-id", "etc/ssh/ssh_host_test", "etc/shadow-",
        "var/lib/systemd/random-seed", "etc/hostname"),
    4: ("var/lib/cloud/instance/user-data", "etc/netplan/50-cloud-init.yaml",
        "var/lib/dhcpcd/lease", "etc/NetworkManager/system-connections/test",
        "etc/udev/rules.d/70-persistent-net.rules"),
    5: ("var/log/journal/boot", "var/crash/dump", "var/lib/systemd/coredump/file",
        "var/tmp/build", "tmp/tmpfile", "var/backups/data"),
    6: ("var/lib/docker/containers/data", "var/lib/containerd/state"),
    7: ("etc/apt/auth.conf", "etc/apt/auth.conf.d/local", "var/lib/apt/lists/index",
        "var/cache/apt/archives/example.deb"),
    8: ("boot/efi/EFI/boot", "boot/grub/grub.cfg", "boot/grub/grubenv", "etc/fstab"),
    21: ("var/lib/NetworkManager/subdir/.hidden",),
}


def accounts(folder, case):
    users = {"root": ("0", "/root", "*"), "blasto": ("1000", "/home/blasto", "!")}
    if case == 12:
        users["blasto"] = ("1000", "/home/blasto", "!retained")
    if case == 13:
        users["root"] = ("0", "/root", "")
    if case == 14:
        users["second"] = ("1001", "/home/second", "!")
    if case == 16:
        users["blasto"] = ("1000", "/root", "!")
    if case == 17:
        users["duplicate"] = ("0", "/root", "*")
    if case == 19:
        del users["blasto"]
    if case == 20:
        users["nobody"] = ("65534", "/nonexistent", "*")
        users["service"] = ("300", "/var/lib/service", "!!")
    shadow, passwd = [], []
    for name, (uid, home, marker) in users.items():
        passwd.append(f"{name}:x:{uid}:{uid}::{home}:/bin/bash\n")
        shadow.append(f"{name}:{marker}:::::::\n")
    if case == 15:
        shadow.append(shadow[-1])
    if case == 18:
        shadow.append("orphan:*:::::::\n")
    clean.write(folder, "etc/passwd", "".join(passwd), 0o644)
    clean.write(folder, "etc/shadow", "".join(shadow), 0o600)
    clean.write(folder, "etc/group", "sudo:x:27:" + ("blasto" if case == 23 else "") + "\n", 0o644)


def measure(arch, case):
    profile = "desktop" if case == 1 else "bad" if case == 22 else "core"
    with TemporaryDirectory() as work:
        if case >= 60:
            rule = (Path(__file__).resolve().parents[1] / "desktop" / audit.DISPLAY_RULE).read_bytes()
            fields = [line for line in rule.splitlines() if line and not line.startswith(b"#")]
            assert fields == [b'SUBSYSTEM=="graphics", KERNEL=="fb0", DRIVERS=="efi-framebuffer", '
                              b'ATTR{name}=="EFI VGA", TAG+="uaccess"']
            cases = [rule, b"", rule.replace(b'KERNEL=="fb0"', b'KERNEL=="fb*"'),
                     rule.replace(b'TAG+="uaccess"', b'MODE="0666"')]
            try:
                audit.verify_display_rule(cases[case - 60])
            except ValueError:
                return 1
            return 0
        if 34 <= case <= 42:
            required = "python3-gi\ngir1.2-gtk-3.0\n"
            def entry(name, target=arch):
                return f"{'a' * 64}  ./{name}_1.0_{target}.deb\n"
            other = "amd64" if arch == "arm64" else "arm64"
            inputs = {
                34: entry("python3-gi") + entry("gir1.2-gtk-3.0"),
                35: entry("python3-gi"),
                36: entry("gir1.2-gtk-3.0"),
                37: entry("python3-gi", other) + entry("gir1.2-gtk-3.0"),
                38: entry("python3-gi") * 2 + entry("gir1.2-gtk-3.0"),
                39: entry("python3-gi") + entry("gir1.2-gtk-3.0") + entry("data", "all"),
                40: "",
                41: entry("python3-gi") + entry("gir1.2-gtk-3.0") + "broken\n",
                42: entry("python3-gi") + entry("gir1.2-gtk-3.0") + entry("data", other),
            }
            try:
                audit.verify_desktop_cache(arch, required, inputs[case])
            except ValueError:
                return 1
            return 0
        if case >= 28:
            identity = ('ID=debian\nVERSION_CODENAME=trixie\nIMAGE_ID=blasto-os\n'
                        'PRETTY_NAME="Blasto OS (Debian 13, development)"\n')
            profile = "desktop" if case in (29, 32) or case >= 43 else "core"
            if case == 29 or case >= 43:
                identity += "LOGO=blasto-os\n"
            if case == 30:
                identity = "ID=debian\nVERSION_CODENAME=trixie\n"
            cpu = "all" if case == 33 else arch
            version = "2" if case == 31 else "1"
            entries = f"blasto-hw\t1\t{cpu}\n"
            if profile == "desktop":
                if case != 43:
                    entries += f"python3-gi\t1\t{arch}\n"
                if case != 44:
                    entries += f"gir1.2-gtk-3.0\t1\t{arch}\n"
                if case != 54:
                    target = ("arm64" if arch == "amd64" else "amd64") if case == 55 else arch
                    entries += f"librsvg2-common\t1\t{target}\n"
                if case != 58:
                    target = ("arm64" if arch == "amd64" else "amd64") if case == 59 else arch
                    entries += f"xserver-xorg-video-fbdev\t1\t{target}\n"
                if case != 56:
                    entries += f"adwaita-icon-theme\t1\t{arch if case == 57 else 'all'}\n"
                for n, name in enumerate(("pkexec", "xdg-user-dirs"), 50):
                    if case != n:
                        target = ("arm64" if arch == "amd64" else "amd64") if case == n + 2 else arch
                        entries += f"{name}\t1\t{target}\n"
                for n, package in enumerate(("qtxdg-tools", "firefox-esr", "desktop-file-utils", "xdg-utils"), 45):
                    if case == n:
                        continue
                    target = "all" if package == "xdg-utils" else arch
                    if case == 49 and package == "qtxdg-tools":
                        target = "arm64" if arch == "amd64" else "amd64"
                    entries += f"{package}\t1\t{target}\n"
            try:
                audit.verify_source(identity, profile, arch, entries, version)
            except ValueError:
                return 1
            return 0
        if case >= 24:
            disk = Path(work) / "test.img"
            original = b"abcdef0123456789" * 2
            marker = b"wrong" if case == 27 else original
            disk.write_bytes(b"0" * (1024 * 1024 - 15) +
                             (b"changed" if case == 24 else original) + b"0" * 100)
            if case == 25:
                disk.write_bytes(original)
            try:
                audit.check_bytes(disk, marker)
            except ValueError:
                return 1
            return 0
        source, output = Path(work) / "source", Path(work) / "dest"
        source.mkdir()
        if case == 11:
            output.symlink_to(source)
        else:
            output.mkdir()
        if case == 10:
            (output / "keep").write_text("Keep")
        accounts(source, case)
        clean.write(source, "var/lib/dpkg/status", arch, 0o644)
        clean.write(source, "etc/skel/.profile", "new user", 0o644)
        clean.write(source, "boot/vmlinuz", arch, 0o750)
        if case == 9:
            (source / "vmlinuz").symlink_to("boot/vmlinuz")
            os.link(source / "boot/vmlinuz", source / "other")
        for item in STATE.get(case, ()):
            clean.write(source, item, "PRIVATE_BUILD_STATE", 0o600)
        try:
            clean.copy_files(source, output)
            clean.defaults(output, profile)
        except ValueError:
            if case == 10:
                assert list(output.iterdir()) == [output / "keep"] and (output / "keep").read_text() == "Keep"
            return 1
        assert (output / "boot/vmlinuz").read_text() == arch
        assert (output / "var/lib/dpkg/status").read_text() == arch
        assert (output / "home/blasto/.profile").read_text() == "new user"
        assert (output / "etc/machine-id").read_bytes() == b""
        assert (output / "var/lib/dbus/machine-id").readlink() == Path("/etc/machine-id")
        net = output / "etc/netplan/90-blasto.yaml"
        assert ("NetworkManager" if case == 1 else "dhcp4: true") in net.read_text()
        assert net.stat().st_mode & 0o777 == 0o600
        assert (output / "boot/vmlinuz").stat().st_mode & 0o777 == 0o750
        if case == 9:
            assert (output / "vmlinuz").is_symlink() and (output / "vmlinuz").samefile(output / "other")
        for file in output.rglob("*"):
            if not file.is_symlink() and file.is_file():
                assert b"PRIVATE_BUILD_STATE" not in file.read_bytes()
        for item in STATE.get(case, ()):
            assert (source / item).read_text() == "PRIVATE_BUILD_STATE"
        return 0
