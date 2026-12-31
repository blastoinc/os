"""Read the entire Blasto reservation from a disposable Windows VHDX in installed Core."""
import ast
import base64
import hashlib
import inspect
import os
from pathlib import Path
import re
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_console import NAME, PLATFORM, PROMPT, TOKEN, connect
from hyperv_exchange import require
import hyperv_install as setup
from hyperv_local_live import selection

MIB = 1024 * 1024
READ = "core-reservation"
ORDER = ("aligned", "shared")
DIGEST = re.compile("[0-9a-f]{64}")
TARGET = Path(__file__).resolve().parents[1] / "installer/target.py"
DISKS = (b'rows=$(lsblk -bdnr -o NAME,TYPE,SIZE) && '
         b'test "$(awk \'$2=="disk" { print $1, $3 }\' <<<"$rows" | sort)" = '
         b'$\'sda 4294967296\\nsdb 103079215104\' && '
         b'test "$(cat /sys/block/sdb/queue/logical_block_size)" = 512 && '
         b'test "$(cat /sys/block/sdb/removable /sys/block/sdb/ro | xargs)" = "0 0" && '
         b'test "$(lsblk -nro NAME /dev/sdb | wc -l)" = 7 && '
         b'm=$(lsblk -nro MOUNTPOINTS /dev/sdb) && test -z "$m"')
DRIVERS = setup.SCSI + b" && " + setup.SCSI.replace(b"/sda/", b"/sdb/")
NO_WRITES = (b"awk 'NF>=15 && $5+$6+$7+$12+$13+$14==0 { ok=1 } END { exit !ok }' "
             b"/sys/block/sdb/stat")


def identity(fd, shift):
    """Same byte order as windows_disk.inspect, followed by both NTFS records."""
    end = 96 * 1024 * MIB
    first = 1024 * MIB + shift

    def part(start, size):
        data = os.pread(fd, size, start)
        if len(data) != size:
            raise ValueError("Short metadata read")
        return data

    gpt = part(0, 512) + part(512, 512) + part(1024, 16384)
    gpt += part(end - 33 * 512, 16384) + part(end - 512, 512)
    ntfs = part(first, 512)
    if part(first + 57 * 1024 * MIB - 512, 512) != ntfs:
        raise ValueError("The NTFS boot records disagree")
    return hashlib.sha256(hashlib.sha256(gpt).digest() + ntfs).hexdigest()


def regions(fd, placement, reference, scan):
    if placement not in ("aligned", "shared"):
        raise ValueError("Wrong test layout")
    shift = MIB if placement == "shared" else 0
    if identity(fd, shift) != reference:
        raise ValueError("Wrong detached image")
    start = 58 * 1024 * MIB + shift
    boot = 128 * MIB
    for position, length in ((start, boot), (start + boot, 32 * 1024 * MIB - boot)):
        progress = []
        if scan(fd, position, length, progress.append) != "zeroed" or progress != list(range(5, 101, 5)):
            raise ValueError("Reserved sectors are occupied or unreadable")
    if identity(fd, shift) != reference:
        raise ValueError("Metadata changed")


def read_guest(scan, placement, reference, nonce):
    import pwd
    import stat
    from pathlib import Path
    disk = Path("/sys/block/sdb")
    owner = pwd.getpwnam("blasto")
    if not owner.pw_uid or not owner.pw_gid or int((disk / "size").read_text()) != 96 * 2**21:
        raise ValueError("Expected only the separate test disk")
    fd = os.open("/dev/sdb", os.O_RDONLY | os.O_NOFOLLOW | os.O_EXCL | os.O_CLOEXEC)
    try:
        os.setgroups([])
        os.setgid(owner.pw_gid)
        os.setuid(owner.pw_uid)
        node = os.fstat(fd)
        pair = f"{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}"
        if not stat.S_ISBLK(node.st_mode) or pair != (disk / "dev").read_text().strip():
            raise ValueError("Wrong block device")
        before = int((disk / "stat").read_text().split()[2])
        regions(fd, placement, reference, scan)
        after = int((disk / "stat").read_text().split()[2])
        # Some sectors can already be cached by partition discovery.
        if after <= before or after < 32 * 2**21:
            raise ValueError("Missing read counters")
    finally:
        os.close(fd)
    print("\nHV_READ_" + nonce + " " + placement, flush=True)


def scanner(source):
    """Read the actual scan function from the same reviewed checkout, without importing Linux modules."""
    nodes = ast.parse(source).body
    unit, = [n.value for n in nodes if isinstance(n, ast.Assign) and
             any(isinstance(t, ast.Name) and t.id == "MIB" for t in n.targets)]
    require(ast.get_source_segment(source, unit) == "1024 * 1024", "Review the scanner units")
    function, = [n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == "scan_region"]
    require(not function.decorator_list, "Review the scanner")
    return ast.get_source_segment(source, function)


def program(placement, reference, nonce):
    require(placement in ORDER and DIGEST.fullmatch(reference) and TOKEN.fullmatch(nonce),
            "Invalid reservation probe")
    parts = ["import hashlib", "import os", "MIB = 1024 * 1024",
             scanner(TARGET.read_text(encoding="utf-8"))]
    parts.extend(inspect.getsource(f) for f in (identity, regions, read_guest))
    parts.append("read_guest(scan_region, *" + repr((placement, reference, nonce.decode("ascii"))) + ")")
    lines = [line.encode("ascii") for part in parts for line in part.splitlines()]
    require(all(re.fullmatch(rb"[ -~]{0,160}", line) for line in lines),
            "Review the serial input")
    return lines


def login(guest, password, placement):
    guest.expect(rb"blasto login: ")
    guest.send(b"blasto")
    guest.expect(rb"Password: ")
    guest.send(password)
    guest.ready()
    for label, test in ((b"PLATFORM", PLATFORM), (b"DISK", DISKS), (b"DRIVER", DRIVERS), (b"BLANK", NO_WRITES)):
        guest.check(label, test)
    setup.owner(guest, password, "installed" if placement == "aligned" else "unchanged")


def transfer(guest, lines):
    # A long unacknowledged paste can leave the shell waiting for more input.
    source = b"\n".join(lines) + b"\n"
    data = base64.b64encode(source)
    require(0 < len(data) <= 16 * 640, "Review the guest scanner size.")
    for offset in range(0, len(data), 640):
        label = b"READ" + bytes([65 + offset // 640])
        assign = b"blasto_read+=" if offset else b"blasto_read="
        guest.check(label, assign + data[offset:offset + 640])
    payload = b'printf "%s" "$blasto_read" | base64 -d'
    digest = hashlib.sha256(source).hexdigest().encode("ascii")
    guest.check(b"SOURCE", b'got=$(set -o pipefail; ' + payload + b' | sha256sum) && test "$got" = "' + digest + b'  -"')
    return payload


def read(guest, placement, reference):
    nonce = secrets.token_hex(16).encode()
    payload = transfer(guest, program(placement, reference, nonce))
    guest.phase = "read"
    guest.send(payload + b" | sudo -n timeout 1450 python3 -IBS -" + setup.FAIL)
    # A prompt before the response ends this attempt, even if a delayed reply follows.
    result = guest.expect(rb"(?:^|[\r\n])HV_READ_([^\r\n]*)\r{0,2}\n|" + PROMPT)
    require(result[1] == nonce + b" " + placement.encode(), "Missing read confirmation.")
    guest.shell("read")
    guest.check(b"FINAL", NO_WRITES + b" && " + DISKS + b" && sudo -k && ! sudo -n true 2>/dev/null && sync")


def console(port, boot):
    return setup.InstallConsole(setup.SerialPort(port, boot, None), secrets.token_hex(16).encode())


def drive(name, commands, responses):
    require(NAME.fullmatch(name) and commands.readline() == "install\n", "Select a new offline guest")
    password = secrets.token_hex(24).encode("ascii")
    with connect(name) as port:
        setup.trial(console(port, "install"), "install", password, None)
    print("verified install", file=responses, flush=True)
    for placement in ORDER:
        request = re.fullmatch(placement + r" ([a-f0-9]{64})\n", commands.readline())
        require(request, "Missing detached reference")
        with connect(name) as port:
            guest = console(port, "installed" if placement == "aligned" else "unchanged")
            login(guest, password, placement)
            read(guest, placement, request[1])
        print("verified " + placement, file=responses, flush=True)
    require(commands.readline() == "", "Unexpected extra disk")


if __name__ == "__main__":
    try:
        require(os.name == "nt" and selection(os.environ)["trial"] == READ and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", os.environ.get("BLASTO_LOCAL_FOLDER", "")) and
                len(sys.argv) == 2, "Select a local Core read check")
        drive(sys.argv[1], sys.stdin, sys.stdout)
    except (OSError, ValueError):
        sys.exit("Could not verify the two Windows reservations.")
