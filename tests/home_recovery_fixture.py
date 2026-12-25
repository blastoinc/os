"""Measure offline pairing and mounted home checks on ordinary temporary files."""
from pathlib import Path
import runpy
import secrets
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from setup_fixture import ROOT, Refused
import checkpoints
import encrypted_home
import home_choice
import home_setup
import install
import rollback

SYSTEM, LUKS, HOME = (number * 8 + "-0000-0000-0000-" + number * 12 for number in "123")


def configuration(case, top):
    root = top / "@root"
    for path in (root / "etc", top / "@home"):
        path.mkdir(parents=True)
    protected = case != 0
    try:
        install.layout(top, SYSTEM, "1234-ABCD", (LUKS, HOME) if protected else None)
        marker = root / "etc/blasto-home"
        config = root / "etc/crypttab"
        mounts = root / "etc/fstab"
        if case == 2:
            marker.write_text("invalid\n")
        elif case == 3:
            marker.write_text(f"{LUKS} {LUKS}\n")
        elif case == 4:
            config.write_text(checkpoints.crypttab(SYSTEM))
        elif case == 5:
            config.write_text(config.read_text().replace("none", "/home/key"))
        elif case == 6:
            mounts.write_text(mounts.read_text() + checkpoints.HOME_MOUNT + "\n")
        elif case == 7:
            mounts.write_text(mounts.read_text().replace("defaults,", "nofail,"))
        elif case == 8:
            mounts.write_text(mounts.read_text().replace("/home ", "/elsewhere "))
        elif case == 9:
            marker.symlink_to(marker.rename(top / "other"))

        unit = root / checkpoints.HOME_UNIT
        if case == 43:
            unit.write_text("[Service]\nExecStartPre=/bin/false\n")
        elif case == 44:
            unit.symlink_to(unit.rename(top / "old-unit"))
        elif case == 45:
            name = unit.parent.name
            assert name == r"systemd-cryptsetup@blasto\x2dhome.service.d"
            assert "After=systemd-udev-trigger.service" in unit.read_text()
            assert "ExecStartPre=-/usr/bin/udevadm settle --timeout=30" in unit.read_text()

        def ordinary(file):
            if file.is_symlink() or not file.is_file():
                raise Refused("Expected ordinary file")
            return file

        with patch.object(checkpoints, "directory", lambda p: p.stat()), \
                patch.object(checkpoints, "regular", ordinary):
            result = checkpoints.home_configuration(root)
            assert result == checkpoints.home_record(top / ".blasto-home")
            if result:
                assert result == (LUKS, HOME)
                assert not (top / "@home").stat().st_mode & 0o777
                assert not (root / "home").stat().st_mode & 0o777
                assert "subvol=@home" in mounts.read_text()
                return 2
            assert f"UUID={SYSTEM} /home btrfs" in mounts.read_text()
            return 1
    finally:
        for folder in (top / "@home", root / "home"):
            if folder.exists():
                folder.chmod(0o700)


def binding(case, top):
    part = top / "loop42p3"
    if case != 11:
        part.touch()

    def check():
        if case in (17, 23):
            raise Refused("Binding changed")

    def partition(number):
        assert number == 3
        return part

    events = []

    def command(*args):
        events.append(args[0])
        if args[0] == "lsblk" and args[-1] == part:
            return "loop21" if case == 14 else "loop42"
        if args[0] == "blkid":
            if "TYPE" in args:
                return "vfat" if case == 15 else "crypto_LUKS"
            if args[-1] != part:
                return HOME
            return SYSTEM if case == 16 else LUKS
        if args[0] == "mkfs.btrfs" and case == 22:
            raise Refused("Formatting failed")
        if args[0] not in ("mkfs.btrfs", "udevadm"):
            raise AssertionError(args)
        return ""

    def crypt(action, *args, **kwargs):
        events.append(action)
        if action == "luksFormat":
            assert args[-1] == part and "luks2" in args and "argon2id" in args
        if action != "open":
            return
        if case == 20:
            raise Refused("Open refused")
        name = args[-1]
        for index in range(2 if case == 41 else 1):
            node = top / "block" / ("dm-" + str(index))
            (node / "dm").mkdir(parents=True)
            (node / "dm/name").write_text("other" if case == 37 else name)
            uuid = SYSTEM if case == 38 else LUKS
            (node / "dm/uuid").write_text("CRYPT-LUKS2-" + uuid.replace("-", "") + "-" + name)
            # Ordinary files have st_rdev 0. Unexpected major or minor numbers
            # must be rejected before any filesystem is created.
            (node / "dev").write_text("1:1" if case == 40 else "0:0")
            (top / node.name).touch()
            backing = node / "slaves" / ("loop9p3" if case == 21 else "loop42p3")
            backing.mkdir(parents=True)
            (backing / "dev").write_text("0:1" if case == 42 else "0:0")
            if case == 39:
                (node / "slaves/loop1p1").mkdir()

    view = SimpleNamespace(path=top / "loop42", part=partition, check=check)
    with patch.object(Path, "is_block_device", return_value=case != 13), \
            patch.object(rollback, "run", command), patch.object(home_setup, "run", command), \
            patch.object(home_setup, "BLOCK", top / "block"), patch.object(home_setup, "DEV", top), \
            patch.object(home_setup, "crypt", crypt):
        if case < 18:
            data = None if case in (11, 12) else (LUKS, HOME)
            rollback.check_home(view, SimpleNamespace(home=data))
            assert not set(events) - {"lsblk", "blkid"}
            return 3 if data else 1
        try:
            with home_setup.unlock(view, home_choice.Selection(8192, secrets.token_hex(19))) as state:
                assert state[1:] == (LUKS, HOME)
                if case == 19:
                    raise Refused("Copy interrupted")
        finally:
            if case == 23:
                assert not events
            elif case == 20:
                assert "mkfs.btrfs" not in events and "close" not in events
            else:
                assert events.count("close") == 1 and events[-1] == "close"
                assert ("mkfs.btrfs" in events) == (case != 21 and case < 37)
        return 4


def running(case, top):
    validate = runpy.run_path(str(ROOT / "recovery/pre-update"))["validate"]
    root_id = top / "uuid"
    root_id.write_text(SYSTEM + "\n")
    mapping = {"/home": "@home", "/var/log": "@log", "/var/lib/docker": "@docker",
               "/var/lib/containerd": "@containerd"}

    def command(*args):
        if "SOURCE" in args:
            return "/dev/mapper/blasto-home[/@home]"
        name = args[-1]
        if case == 26 and name == "/home":
            return "btrfs /@root " + SYSTEM
        uuid = HOME if name == "/home" and case not in (24, 27) else SYSTEM
        if name == "/" and case == 29:
            uuid = HOME
        return f"btrfs /{mapping.get(name, '@root')} {uuid}"

    def same(device, mapper):
        return device == mapper == Path("/dev/mapper/blasto-home") and case != 28

    with patch.dict(validate.__globals__, {"regular": lambda _: root_id, "run": command,
                    "home_configuration": lambda _: None if case == 24 else (LUKS, HOME)}), \
            patch.object(Path, "is_block_device", return_value=True), patch.object(Path, "samefile", same):
        assert validate() == SYSTEM
    return 1 if case == 24 else 5


def exercise(case):
    with TemporaryDirectory() as tmp:
        try:
            if case < 10 or 43 <= case <= 45:
                return configuration(case, Path(tmp))
            if case < 24 or case >= 37:
                return binding(case, Path(tmp))
            if case < 30:
                return running(case, Path(tmp))
            encrypted_home.validate(case != 30, case == 31, case == 32, case == 33,
                                    case == 34, "isolated" if case == 35 else "offline")
            return 5
        except (ValueError, Refused):
            return 0
