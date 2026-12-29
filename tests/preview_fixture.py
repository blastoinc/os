"""Check individual media gates and the transfer folder with local fixtures."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import preview
import preview_network_fixture


def catalog(case):
    regular = ["'/blasto/initrd'", "'/blasto/vmlinuz'", "'/blasto/system.squashfs'"]
    entries = regular + ["'/'", "'/boot.catalog'", "'/blasto'"]
    if case == 1:
        entries.append("'/blasto/apps'")
    if case == 2:
        entries += ["'/blasto/docker'", "'/blasto/docker/packages'"]
    if case == 3:
        regular.pop()
    if case == 4:
        entries.append(entries[0])
    label = "BLASTO_LIVE_AB1234567890ABCDEF01" if case != 5 else "PRIVATE"
    boot = "El Torito boot img :   1  UEFI  y   none  0x0000  0x00  32768      8192\n"
    if case == 6:
        boot = boot.replace("UEFI", "BIOS")
    if case == 7:
        boot *= 2
    if case == 8:
        boot = boot.replace("32768", "100")
    if case == 9:
        boot = boot.replace("8192", "8193")
    offset = preview.layout("\n".join(entries), "\n".join(regular), f"Volume Id    : {label}\n" + boot, 32 << 20)
    assert offset == 16 << 20
    return 1


def loader(arch, case):
    data = bytearray(512)
    data[:2] = b"MZ"
    data[60:64] = (128).to_bytes(4, "little")
    data[128:132] = b"PE\0\0"
    if case == 11:
        arch = "arm64" if arch == "amd64" else "amd64"
    data[132:134] = b"\x64\x86" if arch == "amd64" else b"\x64\xaa"
    if case == 12:
        del data[10:]
    if case == 13:
        data[60] = 250
    return bytes(data)


def owner_files(desktop):
    files = ["usr/bin/blasto-apps", "usr/lib/blasto/common-app", "usr/lib/blasto/common_apps.py",
             "usr/lib/blasto/install-common", "usr/lib/blasto/common.list"]
    if desktop:
        files += ["usr/lib/blasto/common_gui.py", "usr/lib/blasto/common_desktop.py",
                  "usr/local/share/applications/blasto-apps.desktop", "etc/xdg/autostart/blasto-welcome.desktop"]
    else:
        files.append("etc/profile.d/blasto-apps.sh")
    return ["install/usr/lib/blasto-live/installed/" + name for name in files]


def staged(arch, profile, *, windows=False, change=None):
    """Inspect the real installer subtree before scripts/iso adds the kernel and early boot tools."""
    with TemporaryDirectory(prefix="live.", dir=ROOT / "out") as tmp:
        folder = Path(tmp) / "early"
        folder.mkdir()
        mode = "windows" if windows else "blank"
        subprocess.run(["installer/stage", arch, folder.relative_to(ROOT), profile, mode],
                       cwd=ROOT, check=True, timeout=45)
        entries = [path.relative_to(folder).as_posix() for path in folder.rglob("*")]
        preview.check_initrd(["init", "bin/busybox", *entries], profile, windows=windows,
                             kind=(folder / preview.TARGET).read_bytes())
        menu = folder / "install/usr/local/share/applications/blasto-guest.desktop"
        window = folder / "install/usr/lib/blasto-live/guest_window.py"
        if profile == "desktop":
            assert menu.read_bytes() == (ROOT / "installer/blasto-guest.desktop").read_bytes()
            assert "Exec=/usr/bin/blasto-guest --gui" in menu.read_text().splitlines()
            assert "Terminal=false" in menu.read_text().splitlines()
            assert window.is_file() and not window.is_symlink()
            assert window.read_bytes() == (ROOT / "installer/guest_window.py").read_bytes()
        else:
            assert not menu.exists() and not window.exists()
        for item in owner_files(profile == "desktop"):
            path = folder / item
            assert path.is_file() and not path.is_symlink() and path.stat().st_size > 0
            program = path.name in ("blasto-apps", "install-common", "common-app")
            assert bool(path.stat().st_mode & 0o111) == program
            if path.name == "common-app":
                assert path.read_bytes() == (ROOT / "out" / ("common-app-" + arch)).read_bytes()
        # Keep the archive small but use the real staging script, file
        # modes and newc encoding from scripts/iso.
        files = owner_files(profile == "desktop")
        owner = {"uid": "1:0", "gid": "0:1"}.get(change, "0:0")
        if change and change not in ("uid", "gid"):
            selected = {"catalog": "common-app", "mode": "install-common", "autostart": "blasto-welcome.desktop",
                        "list": "common.list", "hint": "blasto-apps.sh", "writer": "common_desktop.py",
                        "symlink": "common_apps.py", "menu": "blasto-apps.desktop", "foreign": "common-app",
                        "empty": "install-common", "execdata": "common.list", "hardlink": "common.list",
                        "command": "blasto-apps", "selection": "common_apps.py", "truncated": "common_gui.py",
                        "wrongcpu": "common-app", "nonelf": "common-app"}
            chosen, = (folder / name for name in files if Path(name).name == selected[change])
            if change == "mode":
                chosen.chmod(0o644)
            elif change == "empty":
                chosen.write_bytes(b"")
            elif change == "execdata":
                chosen.chmod(0o755)
            elif change == "truncated":
                chosen.write_bytes(chosen.read_bytes()[:-1])
            elif change == "hardlink":
                (folder / "another-link").hardlink_to(chosen)
                files.append("another-link")
            elif change in ("foreign", "wrongcpu"):
                other = "arm64" if arch == "amd64" else "amd64"
                chosen.write_bytes((ROOT / "out" / ("common-app-" + other)).read_bytes())
            elif change == "nonelf":
                chosen.write_bytes(b"invalid" + chosen.read_bytes()[7:])
            elif change == "symlink":
                chosen.unlink()
                chosen.symlink_to("common.list")
            else:
                data = chosen.read_bytes()
                chosen.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        packed = subprocess.run(["cpio", "--quiet", "--null", "-o", "--format=newc", "--owner=" + owner],
                                input=b"".join(name.encode() + b"\0" for name in files),
                                cwd=folder, check=True, timeout=45, capture_output=True)
        if change in ("wrongcpu", "nonelf"):
            (folder / ("common-app-" + arch)).write_bytes(chosen.read_bytes())
        with patch.object(preview, "OUT", folder if change in ("wrongcpu", "nonelf") else preview.OUT):
            preview.verify_common_apps(packed.stdout, arch, profile)
    return 1


def installer(case):
    paths = ["init", "bin/busybox", "install/usr/bin/blasto-install"]
    if case in (15, 16):
        paths.append("install/usr/bin/blasto-installer")
    if case == 38:
        paths.append("install/usr/lib/blasto-live/product-test-ca.pem")
    if case == 39:
        paths.append("install/usr/lib/blasto-live/products.json")
    if case == 18:
        paths.append("init")
    if case == 19:
        paths.pop()
    desktop = case in (15, 17, 35, 36, 39, 53, 54, 55, 56, 59, 60)
    if desktop and case not in (15, 17):
        paths.append("install/usr/bin/blasto-installer")
    for index, path in enumerate(("install/usr/bin/blasto-guest", "install/usr/lib/blasto-live/guest_report.py",
                                  "install/usr/lib/blasto/guest-check")):
        if case != 32 + index:
            paths.append(path)
    menu = "install/usr/local/share/applications/blasto-guest.desktop"
    if desktop and case != 35 or case == 37:
        paths.append(menu)
    if case == 36:
        paths.append(menu)
    kind = None
    if case >= 40:
        paths.append(preview.TARGET)
        kind = b"blank\n"
        if case == 41:
            kind = b"windows\n"
        if case == 42:
            paths.append("install/usr/lib/blasto/windows-action")
        if case == 43:
            paths.append("install/tmp/test.efi")
        if case == 44:
            paths.append("install/usr/bin/BlastoSetup.exe")
    owner = owner_files(desktop)
    if 47 <= case <= 52:
        del owner[case - 47]
    if 53 <= case <= 56:
        del owner[case - 53 + 5]
    if case == 57:
        owner.append(owner[1])
    if case in (58, 59):
        owner.append(owner_files(not desktop)[-1])
    if case == 60:
        paths.append("install/etc/xdg/autostart/blasto-welcome.desktop")
    preview.check_initrd(paths + owner, "desktop" if desktop else "core", kind=kind)


def state(case):
    paths = {key: ("regular", 0, "") for key in preview.EMPTY | preview.FRESH}
    if case == 21:
        paths["/etc/machine-id"] = ("regular", 32, "")
    if case == 22:
        paths["/var/lib/systemd/random-seed"] = ("regular", 80, "")
    if case == 23:
        paths["/home/blasto/.profile"] = ("symlink", 0, "/etc/profile")
    if case == 24:
        paths.pop("/etc/cloud/cloud-init.disabled")
    preview.check_fresh(paths)


def transfer(arch, run, case, root):
    profile = "desktop" if case == 26 else "core"
    folder = root / (arch if profile == "core" else f"desktop-{arch}")
    folder.mkdir()
    (folder / "vm.lock").touch()
    name = run("download", "installer", arch, profile)
    assert name == f"blasto-{profile}-{arch}.iso"
    iso = folder / name
    iso.write_bytes(b"local test data")
    checksum = preview.digest(iso)
    (folder / (name + ".sha256")).write_text(f"{checksum}  {name}\n")
    if case == 27:
        iso.write_bytes(b"new data")
    if case == 28:
        iso.rename(folder / "other")
        iso.symlink_to(folder / "other")
    if case == 29:
        (folder / (name + ".sha256")).write_text(f"{checksum}  {name}\n" * 2)
    dest = root / "previews" / f"{profile}-{arch}"
    if case == 30:
        dest.mkdir(parents=True)
        (dest / "keep").write_bytes(b"existing")
    with patch.object(preview, "OUT", root), patch.object(preview, "verify", return_value="1"), \
            patch.object(preview, "inspect") as inspect:
        if case == 31:
            inspect.side_effect = ValueError("media check failed")
        try:
            result, checked = preview.build(arch, profile)
        except ValueError:
            if case == 30:
                assert (dest / "keep").read_bytes() == b"existing"
            else:
                assert not dest.exists()
            if case == 31:
                inspect.assert_called_once()
            raise
    assert result == dest and checked == checksum and not iso.samefile(dest / name)
    assert checksum in (dest / "README.txt").read_text() and name in (dest / "README.txt").read_text()
    subprocess.run(["sha256sum", "--check", "--quiet", "SHA256SUMS"], check=True, cwd=dest)
    return 2


def owner_payload(arch, case):
    change = (None, None, "catalog", "mode", "list", "hint", "writer", "symlink", "menu", "autostart",
              "foreign", "uid", "gid", "empty", "execdata", "hardlink", "command", "selection", "truncated",
              "wrongcpu", "nonelf")[case]
    try:
        return staged(arch, "core" if case in (0, 2, 3, 4, 5) else "desktop", change=change)
    except ValueError:
        return 0


def measure(arch, run, case):
    try:
        if case in (45, 46):
            return staged(arch, "desktop" if case == 46 else "core")
        if case <= 9:
            return catalog(case)
        if case >= 61:
            preview_network_fixture.check(25 if case == 62 else 0, combined=True, log=case == 63)
        elif case <= 13:
            preview.check_loader(loader(arch, case), arch)
        elif case <= 19 or case >= 32:
            installer(case)
        elif case <= 24:
            state(case)
        else:
            with TemporaryDirectory() as tmp:
                return transfer(arch, run, case, Path(tmp).resolve())
        return 1
    except ValueError:
        return 0
