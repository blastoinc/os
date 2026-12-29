"""Validate the existing Windows UEFI path. Add one option after installation."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import struct

from checkpoints import UUID, require
from windows_disk import EFI, BOOT, SECTOR

VARIABLES = Path("/sys/firmware/efi/efivars")
NAMESPACE = "-8be4df61-93ca-11d2-aa0d-00e098032b8c"
WINDOWS = r"\EFI\Microsoft\Boot\bootmgfw.efi"
BLASTO = r"\EFI\Blasto\chooser.efi"
TITLE = "Blasto OS and Windows"
ATTR = struct.pack("<I", 7)  # nonvolatile, boot service and runtime access
END = b"\x7f\xff\x04\x00"
HD = struct.Struct("<BBHIQQ16sBB")


def hard_disk(part):
    return HD.pack(4, 1, HD.size, part.number, part.start // SECTOR, part.size // SECTOR,
                   part.guid.bytes_le, 2, 2)


def wide(text):
    return (text + "\0").encode("utf-16-le")


def entry(part, title, filename):
    name = wide(filename)
    path = hard_disk(part) + struct.pack("<BBH", 4, 4, 4 + len(name)) + name + END
    return ATTR + struct.pack("<IH", 1, len(path)) + wide(title) + path


def windows_entry(option, esp):
    # An active Windows boot option can have a hardware prefix and opaque
    # optional data after the path. Reject multi-instance or ambiguous paths.
    if not option.startswith(ATTR) or len(option) < 12:
        return False
    flags, count = struct.unpack_from("<IH", option, 4)
    if flags & 0x1f09 != 1 or count < 4:
        return False
    end = next((i for i in range(10, len(option) - 1, 2) if option[i:i + 2] == bytes(2)), None)
    if end is None or len(option) < end + 2 + count:
        return False
    path = option[end + 2:end + 2 + count]
    while len(path) >= 4 and path[0] in (1, 2, 3):
        length = int.from_bytes(path[2:4], "little")
        if length < 4 or length > len(path):
            return False
        path = path[length:]
    if not path.startswith(hard_disk(esp)):
        return False
    path = path[HD.size:]
    if len(path) < 10 or path[:2] != b"\x04\x04" or not path.endswith(END):
        return False
    length = int.from_bytes(path[2:4], "little")
    return length == len(path) - len(END) and path[4:length].lower() == wide(WINDOWS).lower()


def raw(path):
    with path.open("rb") as f:
        data = f.read(65537)
    require(4 < len(data) <= 65536, "Invalid UEFI variable.")
    return data


def option_path(directory, index):
    return directory / (f"Boot{index:04X}" + NAMESPACE)


@dataclass(frozen=True)
class Firmware:
    order: bytes
    choices: bytes
    next_id: int

    @property
    def new_order(self):
        return ATTR + struct.pack("<H", self.next_id) + self.order[len(ATTR):]


def check_secure_boot(directory):
    secure = directory / ("SecureBoot" + NAMESPACE)
    if secure.exists():
        require(raw(secure)[4:] == b"\0", "Secure Boot is incompatible with this unsigned developer build.")


def ordered_choices(layout, directory, order):
    """Identify the Windows entry and retain a bounded record of every listed option."""
    digest = hashlib.sha256()
    matches = 0
    for (index,) in struct.iter_unpack("<H", order[len(ATTR):]):
        option = raw(option_path(directory, index))
        require(wide(TITLE) not in option, "An existing Blasto boot choice needs review.")
        if windows_entry(option, layout.one(EFI)):
            matches += 1
        digest.update(struct.pack("<HI", index, len(option)))
        digest.update(option)
    require(matches == 1, "Select a disk with a single active Windows Boot Manager entry in UEFI.")
    return digest.digest()


def inspect(layout, directory=VARIABLES):
    check_secure_boot(directory)
    order = raw(directory / ("BootOrder" + NAMESPACE))
    require(order.startswith(ATTR) and 6 <= len(order) <= 516 and len(order) % 2 == 0,
            "Unsupported firmware boot order.")
    indices = [v for (v,) in struct.iter_unpack("<H", order[len(ATTR):])]
    require(len(set(indices)) == len(indices), "Duplicate firmware boot options.")
    used = set(indices)
    for f in directory.iterdir():
        m = re.fullmatch("Boot([0-9a-fA-F]{4})" + NAMESPACE, f.name)
        if m:
            used.add(int(m[1], 16))
    choices = ordered_choices(layout, directory, order)
    next_id = next((i for i in range(0x0100, 0xffff) if i not in used), None)
    require(next_id is not None, "No free UEFI boot number.")
    return Firmware(order, choices, next_id)


def write_variable(path, data, new):
    # efivarfs treats one write as the complete variable. Never unlink an
    # existing variable or truncate BootOrder prior to the replacement.
    flags = os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    if new:
        flags |= os.O_EXCL | os.O_CREAT
    fd = os.open(path, flags, 0o600)
    try:
        require(os.write(fd, data) == len(data), "Incomplete UEFI write.")
    finally:
        os.close(fd)
    require(raw(path) == data, "UEFI boot choice did not persist.")


def register(layout, reviewed, directory=VARIABLES):
    require(inspect(layout, directory) == reviewed, "The firmware boot options changed during setup.")
    path = option_path(directory, reviewed.next_id)
    option = entry(layout.one(BOOT), TITLE, BLASTO)
    write_variable(path, option, True)
    order = directory / ("BootOrder" + NAMESPACE)

    def verify(expected):
        # The new option is separate from the original ordered set. Read it
        # again even after its own successful write and initial readback.
        check_secure_boot(directory)
        require(ordered_choices(layout, directory, reviewed.order) == reviewed.choices and
                raw(path) == option and raw(order) == expected, "Recheck the UEFI boot options.")

    verify(reviewed.order)
    write_variable(order, reviewed.new_order, False)
    verify(reviewed.new_order)


def menu(uuid, fat):
    require(UUID.fullmatch(uuid) and re.fullmatch("[0-9A-F]{4}-[0-9A-F]{4}", fat),
            "Unrecognized Windows or Blasto filesystem identity.")
    return f"""set timeout_style=menu
set timeout=10
set default=0
menuentry 'Windows Boot Manager' {{
    search --no-floppy --fs-uuid --set=win {fat}
    chainloader ($win)/EFI/Microsoft/Boot/bootmgfw.efi
}}
menuentry 'Blasto OS' {{
    search --no-floppy --fs-uuid --set=root {uuid}
    configfile /@root/boot/blasto.cfg
}}
"""
