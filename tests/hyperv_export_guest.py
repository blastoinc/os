"""Confirm two independent Core imports on the temporary Windows runner."""
import os
from pathlib import Path
import re
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_identity import check_command
from hyperv_console import Console, NAME, PLATFORM, PROMPT, PacedPort, connect
from hyperv_exchange import require
from hyperv_install import DISK, FAIL, SCSI
from hyperv_local import context


INSTALLED = (b'test "$(findmnt -nro FSTYPE,FSROOT -M /)" = "btrfs /@root" && '
             b'test "$(findmnt -nro FSROOT -M /home)" = /@home && '
             b'test ! -e /usr/bin/blasto-install && test ! -e /etc/sudoers.d/blasto-live && '
             b'! id -nG | grep -qw sudo && ! sudo -n true 2>/dev/null')
COPIES = ("one", "two")
PHASES = ("installed", "unchanged")


def selection(env):
    require(context(env) == "core-import" and "BLASTO_TRIAL" not in env,
            "Select only the private Core disk import")
    for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
        require(re.fullmatch("[1-9][0-9]{0,18}", env.get(key, "")), "Missing run identity")
    return {"trial": "core-import", "commit": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"],
            "attempt": env["GITHUB_RUN_ATTEMPT"]}


def probe(guest, challenge, copy, phase):
    command = check_command(challenge, copy, phase)
    guest.ready()
    guest.check(b"PLATFORM", PLATFORM)
    guest.check(b"DISK", DISK % (4 * 1024**3))
    guest.check(b"DRIVER", SCSI)
    guest.check(b"SYSTEM", INSTALLED)
    # Change directories only within the command so the expected prompt stays in ~.
    guest.send(b"(cd / && { " + command + b"; })" + FAIL)
    reply = guest.expect(rb"(?:^|[\r\n])BLASTO_COPY_OK ([0-9a-f]{64})\r{0,2}\n|" + PROMPT)
    require(reply[1] is not None, "Missing copy comparison")
    guest.shell("copy")
    guest.check(b"FLUSH", b"sync")
    return reply[1]


def drive(requests, responses):
    # Neither the random challenge nor its comparison values leave this worker.
    challenge = secrets.token_hex(16)
    names, seen = set(), set()
    for copy in COPIES:
        previous, first = None, None
        for phase in PHASES:
            parts = re.fullmatch(copy + " " + phase + r" ([a-z0-9-]+)\n", requests.readline())
            require(parts and NAME.fullmatch(parts[1]), "Missing named copy")
            name = parts[1]
            if previous is None:
                require(name not in names, "Expected a second VM")
                names.add(name)
                previous = name
            else:
                require(previous == name, "Restart the same guest")
            with connect(name) as port:
                guest = Console(PacedPort(port), secrets.token_hex(16).encode())
                value = probe(guest, challenge, copy, phase)
            require(isinstance(value, bytes) and re.fullmatch(rb"[0-9a-f]{64}", value),
                    "Missing comparison")
            if first is None:
                require(value not in seen, "Copies shared a machine identity")
                first = value
                seen.add(value)
            else:
                require(value == first, "Machine identity changed on restart")
            print("verified", copy, phase, file=responses, flush=True)
    require(requests.readline() == "", "Unexpected additional copy")


if __name__ == "__main__":
    try:
        require(os.name == "nt" and len(sys.argv) == 1 and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", os.environ.get("BLASTO_LOCAL_FOLDER", "")),
                "Select a local import")
        selection(os.environ)
        drive(sys.stdin, sys.stdout)
    except (OSError, ValueError):
        sys.exit("Could not confirm the two exported copies.")
