"""Read a fixed offline APT source only in a fresh, disconnected Desktop test."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from controller_probe import digest, require
import common_guest

RELEASE = "dists/trixie/InRelease"
INDEX = "dists/trixie/main/binary-{}/Packages.xz"
APP = "pool/main/g/galculator/galculator_2.1.4-2_{}.deb"
QUAD = "pool/main/g/gcc-14/libquadmath0_14.2.0-19_amd64.deb"
PINS = {
    RELEASE: (140420, "bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870"),
    INDEX.format("amd64"): (9679304, "be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412"),
    INDEX.format("arm64"): (9614816, "5b9a010e6730e4019e90fcb81c92ad59f061955890d691b7d111637d3f8d3dab"),
    APP.format("amd64"): (170720, "bd80f82dd1f505c23efb2be6e8810e5b4e2791d71a1dbd758a87ef7ab0fa9122"),
    QUAD: (145068, "f5b51cf0ece3ec3bb7494d0cdbff3ce715ae00cfb2b6ed787f7db91319d64a7b"),
    APP.format("arm64"): (156548, "0a5ecb26fe229b05a7236f722ce4306a77330f966488723c8080924c9491f009"),
}


def paths(cpu):
    require(cpu in ("amd64", "arm64"), "Choose a guest CPU")
    return (RELEASE, INDEX.format(cpu), APP.format(cpu)) + ((QUAD,) if cpu == "amd64" else ())


def checked(source, size, expected):
    require(source.resolve() == source and source.is_file() and source.stat().st_size == size,
            "Use the original Debian file")
    with source.open("rb") as handle:
        data = handle.read(size + 1)
    require(len(data) == size and sha256(data).hexdigest() == expected, "Changed Debian input")
    return data


def build(cache, folder, cpu):
    require(cache.is_dir() and cache.resolve() == cache, "Use an ordinary Debian cache")
    with TemporaryDirectory(dir=folder) as stage:
        for relative in paths(cpu):
            path = Path(stage, relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = checked(cache / path.name, *PINS[relative])
            path.write_bytes(data)
        index = Path(stage, INDEX.format(cpu))
        link = index.parent / "by-hash/SHA256" / PINS[INDEX.format(cpu)][1]
        link.parent.mkdir(parents=True)
        os.link(index, link)
        iso = folder / "calculator.iso"
        with iso.open("xb") as disc:
            subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-r", "-V", "BLASTOCALC", stage],
                           stdin=subprocess.DEVNULL, stdout=disc, timeout=60, check=True)
        require(9 * 1024**2 < iso.stat().st_size < 12 * 1024**2, "Unexpected disc size")
        return digest(iso)


def browser_phase(phase, calculator):
    require(phase == "restored" and isinstance(calculator, str) and re.fullmatch("[a-f0-9]{64}", calculator),
            "Use the offline Calculator restore trial")


def choose(profile, phase, fresh, owner, common, network, other):
    require(profile == "desktop" and phase in ("installed", "restored") and fresh and owner and common
            and network == "offline" and not other, "Use an offline Desktop sign-in")


def attach(folder, expected, *, profile, live, network, other):
    require(profile == "desktop" and not live and network == ["-nic", "none"] and not other,
            "The application disc needs an isolated installed Desktop")
    path = folder / "calculator.iso"
    require(re.fullmatch("[0-9a-f]{64}", expected) and path.resolve() == path and "," not in str(path)
            and path.is_file() and path.stat().st_nlink == 1 and 0 < path.stat().st_size < 12 * 1024**2
            and digest(path) == expected, "Changed app disc")
    return ["-drive", f"if=none,format=raw,readonly=on,id=calculator,file={path}",
            "-device", "virtio-blk-pci,addr=0x7,drive=calculator,serial=BLASTO-CALC"]


ORIGINAL = (b'echo "e4c9d86ce08c167ddc14543f46d556f0812ba4c40cb9e1a818df3eaae9afd0fb'
            b'  /usr/lib/blasto/common.list" | sha256sum --strict --quiet -c -')


def connect(console, failure):
    # The guest trusts only its installed Debian keyring. Keep the normal APT
    # checkpoint hook and use this source only until the picker finishes.
    common_guest.verify(console, failure, [
        ORIGINAL, b'test "$(ls /sys/class/net)" = lo',
        b'disc=$(readlink -f /dev/disk/by-id/virtio-BLASTO-CALC)',
        b'test "$disc" = /dev/vdb', b'test "$(cat /sys/class/block/vdb/ro)" = 1',
        b'test "$(sudo -n blkid -p -s LABEL -o value "$disc")" = BLASTOCALC',
        b'sudo -n mkdir /run/blasto-calc',
        b'sudo -n mount -t iso9660 -o ro,nodev,nosuid,noexec "$disc" /run/blasto-calc',
        b'findmnt -n -M /run/blasto-calc -O ro,nodev,nosuid,noexec',
        b'test ! -e /run/blasto-calc.list && test ! -L /run/blasto-calc.list',
        b'echo "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.pgp] '
        b'file:///run/blasto-calc trixie main" | sudo -n tee /run/blasto-calc.list >/dev/null',
        b'sudo -n mount --bind /run/blasto-calc.list /usr/lib/blasto/common.list',
        b'cmp /run/blasto-calc.list /usr/lib/blasto/common.list'])


def disconnect(console, failure):
    common_guest.verify(console, failure, [
        b'sudo -n umount /usr/lib/blasto/common.list', b'sudo -n umount /run/blasto-calc',
        b'sudo -n rmdir /run/blasto-calc', b'sudo -n unlink /run/blasto-calc.list', ORIGINAL,
        b'test "$(dpkg-query -W -f=\'${Version}\' galculator)" = 2.1.4-2'])


def marker(console, failure, phase):
    if phase == "installed":
        common_guest.verify(console, failure, [
            b'test ! -e "$HOME/after-calculator"',
            b'(set -C; printf preserved > "$HOME/after-calculator")'])
    else:
        require(phase == "restored", "Unexpected recovery phase")
        common_guest.verify(console, failure, [
            ORIGINAL, b'test "$(ls /sys/class/net)" = lo',
            b'test ! -e /dev/disk/by-id/virtio-BLASTO-CALC',
            b'test "$(cat "$HOME/after-calculator")" = preserved',
            b'test ! -e /usr/bin/galculator', b'test ! -e /usr/share/applications/galculator.desktop',
            b'test -O "$HOME/Desktop/galculator.desktop"',
            b'test "$(stat -c %a "$HOME/Desktop/galculator.desktop")" = 700',
            b'echo "c34b4262c02244cc0e9c9dc309a41fb05c90da53694ccd2fa9a18494bec7ec26'
            b'  $HOME/Desktop/galculator.desktop" | sha256sum --strict --quiet -c -'])
