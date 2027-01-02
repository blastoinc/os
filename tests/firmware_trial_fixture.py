"""Exercise the offline firmware trial without launching a guest or changing the host."""
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch

import firmware_trial as host
import firmware_trial_guest as guest
import tool_upgrade

ORIGINAL = b"20261221T102200Z-55551111ffff"
ADDED = b"20261221T102245Z-111111aaaaaa"


def descriptor(arch):
    return (arch, guest.VERSION, "a" * 64, guest.PACKAGE, host.SIGNED, host.INDEX[arch],
            guest.sha(Path(guest.__file__)))


def inputs(arch, case):
    other = "arm64" if arch == "amd64" else "amd64"
    values = list(descriptor(arch))
    if case in range(5, 12):
        values[case - 5] = [other, "0.1", "a" * 63, "b" * 64, "c" * 64,
                            host.INDEX[other], "d" * 64][case - 5]
    if case == 12:
        values.pop()
    if case == 20:
        values[2] = values[2].upper()
    phase = host.PHASES[case] if case < 5 else "repair" if case == 13 else "installed"
    host.validate(tuple(values), "other" if case == 19 else arch, phase,
                  "desktop" if case == 14 else "core", "internet" if case == 15 else "offline",
                  case != 16, case != 17, case == 18)


def folder_check(arch, folder, case):
    names = ("InRelease", "Packages.xz", guest.DEB)
    kit = folder / "kit"
    kit.mkdir()
    for name in names:
        (kit / name).write_bytes(name.encode("ascii"))
    signed, index, archive = (host.sha(kit / n) for n in names)
    source = kit
    if case == 22:
        source = folder / "alias"
        source.symlink_to(kit)
    elif case == 23:
        source = Path("kit")
    elif case == 24:
        (kit / "extra").touch()
    elif case == 25:
        (kit / names[1]).unlink()
    elif case == 26:
        (kit / guest.DEB).rename(folder / "real")
        (kit / guest.DEB).symlink_to(folder / "real")
    elif case in range(27, 30):
        (kit / names[case - 27]).write_bytes(b"changed")
    elif case == 30:
        (kit / guest.DEB).write_bytes(b"")
        archive = host.sha(kit / guest.DEB)
    elif case == 31:
        with (kit / guest.DEB).open("wb") as output:
            output.truncate(12 * 1024**2 + 1)
        archive = host.sha(kit / guest.DEB)
    with patch.multiple(host, SIGNED=signed, PACKAGE=archive, INDEX={arch: index}):
        assert host.kit(source, arch) == dict(zip(names, (signed, index, archive)))


def plan(case):
    tail = guest.NAME + " (" + guest.VERSION + " local-deb [all])\n"
    first, second = "Inst " + tail, "Conf " + tail
    valid = first + second
    changes = {33: valid + "Inst extra\n", 34: valid + "Conf extra\n", 35: "Purg extra\n" + valid,
               36: valid + "Remv extra\n", 37: second + first, 38: first, 39: second,
               40: first.replace(" (", " [0.1] (") + second, 41: valid.replace("local-deb", "other"),
               42: valid.replace("[all]", "[amd64]"), 43: valid.replace(guest.VERSION, "1.1")}
    guest.plan(changes.get(case, valid))


def checkpoint(case):
    key = ADDED.decode("ascii")
    line = f"Blasto checkpoint {key} verified (estimate 8 MiB)\n"
    setup = f"Setting up {guest.NAME} ({guest.VERSION}) ...\n"
    log = {45: setup, 46: line * 2 + setup, 47: line.replace("verified", "started") + setup,
           48: line, 49: line + setup * 2, 50: line.replace(key, "unknown") + setup,
           51: line + setup.replace(guest.VERSION, "1.1")}
    assert guest.checkpoint(log.get(case, line + setup)) == key


class Response:
    def __init__(self, case):
        steps = [b"REFUSED", b"VERIFIED", b"PLANNED"]
        if case in range(60, 63):
            steps.pop(case - 60)
        key = ORIGINAL if case == 59 else ADDED
        self.lines = [b"BLASTO_RADIO_" + step + b"\r\n" for step in steps + [b"ADDED " + key]]
        if case == 63:
            self.lines = [b"BLASTO_RADIO_OK restored\n"]

    def send(self, data):
        assert b"python3 -I -" in data and data.endswith(b"\nRADIOCHECK")

    def wait(self, pattern):
        match = re.fullmatch(pattern, self.lines.pop(0))
        if not match:
            raise ValueError("Unexpected serial result")
        return match


def scenario(arch, folder, case):
    if case <= 31:
        folder_check(arch, folder, case)
    elif case <= 55:
        run = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))["run"]
        with patch("subprocess.Popen", side_effect=AssertionError("Never start a VM")):
            if case == 52:
                try:
                    run(arch, "core", folder, "installed", 1, password=b"fixture",
                        radio_kit=descriptor(arch), calculator=b"fixture")
                except ValueError as error:
                    assert str(error) == "Use the offline firmware trial by itself"
                else:
                    raise AssertionError("Cannot combine the firmware and Calculator tests")
            run(arch, "core", folder, "installed", 1, password=b"fixture", radio_kit=descriptor(arch),
                tools=descriptor(arch) if case == 52 else None, enrolled=case == 53,
                cancel_setup=case == 54, network="internet" if case == 55 else "offline")
    elif case <= 57:
        image = folder / "update.iso"
        image.write_bytes(b"fixture")
        digest = host.sha(image)
        if case == 57:
            image.write_bytes(b"other")
        drive = tool_upgrade.drive(folder, digest)
        assert drive == ["-drive", f"if=none,id=testrepo,format=raw,readonly=on,file={image}",
                         "-device", "virtio-blk-pci,drive=testrepo,addr=0x9,serial=BLASTO-UPDATE"]
    else:
        (folder / "checkpoint").write_bytes(ORIGINAL)
        console = Response(case)
        saved = folder / "update-checkpoint"
        try:
            phase = "restored" if case == 63 else "installed"
            with patch.object(host, "print", create=True):
                host.check(console, phase, b" || false", folder, descriptor(arch))
        except ValueError:
            assert not saved.exists()
            raise
        assert not console.lines and (not saved.exists() if case == 63 else saved.read_bytes() == ADDED)


def measure(arch, case):
    if arch not in host.INDEX or not 0 <= case <= 63:
        raise AssertionError("Unknown firmware trial")
    try:
        if case <= 20:
            inputs(arch, case)
        elif 32 <= case <= 43:
            plan(case)
            root = Path("/run/blasto-radio-apt")
            assert guest.apt(root) == [
                "apt-get", "--no-remove", "--no-install-recommends", "-o", "Dpkg::Use-Pty=0",
                "-o", "APT::Get::AllowUnauthenticated=false",
                "-o", "Dir::Etc::sourcelist=/run/blasto-radio-apt/offline.list",
                "-o", "Dir::Etc::sourceparts=/run/blasto-radio-apt/parts",
            ]
        elif 44 <= case <= 51:
            checkpoint(case)
        else:
            with TemporaryDirectory() as tmp:
                scenario(arch, Path(tmp).resolve(), case)
    except ValueError:
        return 0
    return 1
