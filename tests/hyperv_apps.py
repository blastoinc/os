"""Exercise the installed Core picker with a separate read-only Debian DVD."""
import re

import common_guest as picker
from hyperv_exchange import require

ORIGINAL = (b'test ! -e /run/blasto-disc && '
            b'echo "e4c9d86ce08c167ddc14543f46d556f0812ba4c40cb9e1a818df3eaae9afd0fb'
            b'  /usr/lib/blasto/common.list" | sha256sum --strict --quiet -c -')
MEDIUM = (b'test -b /dev/sr0 && test ! -b /dev/sr1 && test "$(cat /sys/class/block/sr0/ro)" = 1 && '
          b'test "$(lsblk -dno TYPE,LABEL /dev/sr0 | xargs)" = "rom BLASTOAPPS" && '
          b'sudo -n mkdir /run/blasto-disc && '
          b'sudo -n mount -t iso9660 -o ro,nodev,nosuid,noexec /dev/sr0 /run/blasto-disc && '
          b'test "$(findmnt -nro SOURCE,FSTYPE -M /run/blasto-disc)" = "/dev/sr0 iso9660" && '
          b'findmnt -n -M /run/blasto-disc -O ro,nodev,nosuid,noexec')
# No data on the disc can supply a trusted key or configure APT. The installed
# agent retains its normal signature checks, pre-dpkg hook and cache cleanup.
SELECT = (b'test ! -e /run/blasto-source.list && '
          b'echo "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.pgp] '
          b'file:///run/blasto-disc trixie main" | sudo -n tee /run/blasto-source.list >/dev/null && '
          b'sudo -n mount --bind /run/blasto-source.list /usr/lib/blasto/common.list && '
          b'cmp /run/blasto-source.list /usr/lib/blasto/common.list')
REMOVE = (b'sudo -n umount /usr/lib/blasto/common.list && sudo -n umount /run/blasto-disc && '
          b'sudo -n rmdir /run/blasto-disc && ' + ORIGINAL)
ABSENT = (b'test ! -e /usr/bin/htop && test -f "$HOME/.blasto-common-apps-seen" && '
          b"blasto-apps --list | grep -Fq ' | htop | available' && sudo -n true")
INSTALLED = (b'test -x /usr/bin/htop && htop --version | grep -Fxq "htop 3.4.1" && '
             b'test "$(dpkg-query -W -f=\'${Version}\' htop)" = 3.4.1-5 && '
             b"blasto-apps --list | grep -Fq ' | htop | installed' && "
             b'audit=$(dpkg --audit) && test -z "$audit" && '
             b'changed=$(dpkg --verify htop) && test -z "$changed" && '
             + b' && '.join(picker.cache_checks("installed")))


class Menu:
    def __init__(self, session):
        self.session = session

    def send(self, line):
        self.session.send(line)

    def wait(self, pattern):
        result = self.session.expect(rb"(?s)BLASTO_TEST_FAILED|(?:" + pattern.removeprefix(b"(?s)") + b")")
        require(b"BLASTO_TEST_FAILED" not in result[0], "The installed app picker failed.")
        return result


def choose(session, confirm):
    session.phase = "apply" if confirm else "decline"
    output = picker.choose(Menu(session), b"Code and use the terminal", b"htop (htop)", confirm=confirm)
    session.shell("apps")
    return output


def verify(session, phase, initial):
    require(phase in ("installed", "unchanged", "restored") and re.fullmatch(picker.KEY, initial),
            "Expected an owner boot with a verified checkpoint.")
    session.check(b"ORIGINAL", ORIGINAL)
    if phase == "restored":
        session.check(b"RESTORED", ABSENT + b" && " + b" && ".join(picker.cache_checks("restored")))
    elif phase == "unchanged":
        session.check(b"PRESENT", INSTALLED)
    else:
        session.check(b"DISC", MEDIUM)
        session.check(b"SELECT", SELECT)
        session.check(b"ABSENT", ABSENT)
        choose(session, False)
        session.check(b"CANCELLED", ABSENT)
        # The sudo PTY and the outer serial terminal can each convert LF to
        # CRLF. Remove at most one extra CR before matching the whole line.
        output = choose(session, True).replace(b"\r\r\n", b"\r\n")
        initial = picker.checkpoint(output, initial)
        session.check(b"PRESENT", INSTALLED)
        session.check(b"DETACH", REMOVE)
    return initial
