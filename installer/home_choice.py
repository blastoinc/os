"""Shared local storage choices. Never put secret text on a command line."""
from dataclasses import dataclass, field
import subprocess

MIB = 1024 * 1024
POLICY = ("/usr/lib/blasto/home-action",)
PROMPT = ("Use a separate unlock passphrase of 15 to 128 printable US keyboard characters "
          "without leading or trailing spaces. Losing it can mean losing the files in your home folder.")
NOTICE = ("LUKS2 protects /home only. The system, logs, Docker data and EFI remain unencrypted. "
          "You will need the unlock passphrase every time you start the VM.")


@dataclass(frozen=True)
class Selection:
    system_mib: int
    password: str = field(repr=False)


def select(size, count, mode="review", password="", login=""):
    if type(password) is not str or type(size) is not int or size <= 0:
        raise ValueError("Invalid storage request.")
    if not password:
        kind = "absent"
    elif not password.isascii() or not password.isprintable() or password.strip() != password:
        kind = "invalid"
    else:
        kind = "reused" if password == login else "separate"
    mib = int(subprocess.check_output(
        [*POLICY, mode, str(size // MIB), str(count), str(len(password)), kind],
        text=True, timeout=10, stdin=subprocess.DEVNULL))
    if not 8192 <= mib < size // MIB:
        raise ValueError("Encrypted home needs a local owner, a 12–128 GiB disk "
                         "and complete encrypted storage media. " + PROMPT)
    return Selection(mib, password)


def phrase(base, enabled):
    return base + " HOME" if enabled else base
