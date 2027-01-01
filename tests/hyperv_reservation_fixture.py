"""Exercise the read-only Windows reservation trial without a disk or virtual machine."""
from contextlib import contextmanager, redirect_stdout
import base64
import hashlib
from io import BytesIO, StringIO
import subprocess
from unittest.mock import patch

from hyperv_console import Console
from hyperv_console_fixture import Serial, TOKEN
import hyperv_local_fixture as host
from hyperv_local_live_fixture import ENV
import hyperv_local_live as live
import hyperv_reservation as reader


FINGERPRINT = "c" * 64
NONCE = "a" * 32
NAME = "blasto-core-" + "b" * 32
MIB = 1048576
GIB = 1024 * MIB


def progress():
    """Every host and guest diagnostic must have a fixed spelling and a complete line."""
    from pathlib import Path
    import re
    names = set()
    for slot, steps in reader.STEPS.items():
        for step in steps:
            stream = StringIO()
            reader.mark(stream, slot, step)
            value = stream.getvalue().encode()
            label = f"Last reservation step {slot} {step}"
            assert reader.failure_hint(value) == label
            assert reader.failure_hint(value[:-1] + b"\r\n") == label
            assert reader.failure_hint(b"private\n" + value + b"private") == label
            names.add(value)
            for invalid in (value[:-1], b"x" + value, value[:-1] + b"x\n", value[:-1] + b"\r\r\n",
                            value[:-1] + b"\0\n", value[:-1] + b"\xff\n"):
                assert reader.failure_hint(invalid) == "No reservation step received"
    assert len(names) == 240 == sum(map(len, reader.STEPS.values()))
    for slot, step in (("unknown", "owner"), ("aligned", "install"), ("setup", "owner"),
                       ("shared", "chunk-Q"), ("shared", "scan\n")):
        out = StringIO()
        try:
            reader.mark(out, slot, step)
        except ValueError:
            assert not out.getvalue()
        else:
            raise AssertionError("An unexpected label reached the status pipe")
    # Both PowerShell sources must use the same vocabulary, including the last
    # host step before the read and the first check after a clean shutdown.
    tools = Path(__file__).parent / "windows"
    labels = []
    for script in ("test.ps1", "hyperv-reservation.ps1"):
        source = (tools / script).read_text(encoding="utf-8")
        found = re.findall(r"""[.]WriteLine\(['"]BLASTO_RESERVATION ([a-zA-Z$]+) ([a-z]+)['"]\)""", source)
        assert len(found) == source.count("BLASTO_RESERVATION ")
        for slot, step in found:
            assert slot in ("setup", "$Placement", "$Layout", "$Step")
            labels.append((slot, step))
    assert sorted(step for slot, step in labels if slot != "setup") == sorted(reader.FIXTURE)
    assert sorted(step for slot, step in labels if slot == "setup") == sorted(set(reader.STEPS["setup"]) - {"install"})


def host_result(n, rows):
    from pathlib import Path
    header = b"BLASTO_RESERVATION "
    trace = header + b"setup fixture\r\n"
    target = "aligned" if n < 5 else "shared"
    label = target + " " + {3: "create", 4: "owner", 5: "scan", 6: "counters", 7: "ack",
                              8: "original", 9: "digest", 10: "chunk-P"}.get(n, "login")
    trace += header + label.encode() + b"\n"
    trace += b"private\n" + header + b"shared private\n" + header + b"shared scan"
    if n == 11:
        trace = header + b"setup fixture private\r\n" + header + b"aligned scan"
    output = StringIO()
    def power(status, data, trial):
        reply = subprocess.CompletedProcess([], status, b"\r\n".join(data + [b"private value"]), trace)
        with redirect_stdout(output), patch.object(live.subprocess, "run", return_value=reply):
            live.power(Path("blasto-local-test1234"), trial)

    if n == 2:
        # Neither the markers nor all six replies override a host process error.
        try:
            power(1, rows, reader.READ)
        except ValueError:
            assert output.getvalue().splitlines()[-1] == "Last reservation step " + label
        else:
            raise AssertionError("A failed host reported success")
        output = StringIO()
    try:
        power(n % 2 if n != 12 else 0, rows, live.SERVICES if n == 12 else reader.READ)
    except ValueError:
        lines = output.getvalue().splitlines()
        assert not any("private" in s or "BLASTO_RESERVATION" in s for s in lines)
        if n == 12:
            assert not any("reservation step" in s for s in lines)
        else:
            expected = "No reservation step received" if n == 11 else "Last reservation step " + label
            assert lines[-1:] == [expected] and sum("reservation step" in s for s in lines) == 1
        raise
    assert n == 2 and output.getvalue().encode().splitlines() == rows


def receipt(n):
    if n == 0:
        host.workflow()
        progress()
        assert live.selection(dict(ENV, BLASTO_WINDOWS_CHECK="core-reservation"))["trial"] == reader.READ
        return
    if n == 1:
        host.lifecycle(67)
        return
    rows = [b"Installed Core with both Windows fixtures absent.",
            b"Read the entire 32 GiB aligned reservation in Core and verified the unchanged Windows fixture.",
            b"Read the entire 32 GiB shared reservation in Core and verified the unchanged Windows fixture.",
            b"Verified guest shutdown and the disposable Core disk after both reads.",
            b"Removed the temporary Core VM.", b"Verified the unchanged Core ISO."]
    if 3 <= n <= 8:
        rows.pop(n - 3)
    if n == 9:
        rows[1], rows[2] = rows[2], rows[1]
    if n == 10:
        rows.insert(3, rows[2])
    if n == 11:
        rows.insert(0, b"Verified Core install and guest shutdown in 1 ms.")
    host_result(n, rows)


def inputs(n):
    if n >= 20:
        source = reader.TARGET.read_text(encoding="utf-8")
        change = {20: source.replace("1024 * 1024", "1024 * 512"),
                  21: source.replace("def scan_region(", "@other\ndef scan_region("),
                  22: source.replace("def scan_region(", "def absent("),
                  23: source + "\ndef scan_region(): pass\n"}
        reader.scanner(change[n])
        return
    layout = {14: "shared", 15: "other"}.get(n, "aligned")
    proof = {16: "c" * 63, 17: FINGERPRINT.upper(), 18: FINGERPRINT + "'\n"}.get(n, FINGERPRINT)
    lines = reader.program(layout, proof, b"?" if n == 19 else TOKEN)
    code = b"\n".join(lines)
    compile(code, "guest", "exec")
    assert lines[:2] == [b"import hashlib", b"import os"]
    assert b'print("\\nHV_READ_"' in code
    assert reader.scanner(reader.TARGET.read_text(encoding="utf-8")).encode() in code
    assert b"os.O_RDONLY" in code and b"setuid" in code and b"setgid" in code
    assert b"O_WRONLY" not in code and b"O_RDWR" not in code and b"os.pwrite" not in code


def sectors(n):
    placement = "shared" if n in (25, 29) else "invalid" if n == 33 else "aligned"
    shift = MIB if n == 25 else 0
    end = 96 * GIB
    metadata = ((0, 512), (512, 512), (1024, 16384), (end - 16896, 16384), (end - 512, 512),
                (GIB + shift, 512), (58 * GIB + shift - 512, 512))
    records = [bytes([i + 1]) * length for i, (_, length) in enumerate(metadata)]
    records[6] = records[5]
    expected = hashlib.sha256(hashlib.sha256(b"".join(records[:5])).digest() + records[5]).hexdigest()
    blocks, calls = [], []
    handle = object()

    def pread(fd, count, start):
        assert fd is handle
        i = len(blocks)
        blocks.append((start, count))
        if blocks[-1] != metadata[i % 7]:
            raise ValueError("Unexpected metadata offset")
        if (n, i) in ((26, 2), (28, 6), (30, 10)):
            return bytes(count)
        if n == 27 and i == 4:
            return bytes(count - 1)
        return records[i % 7]

    def scan(fd, start, length, report):
        assert fd is handle
        calls.append((start, length))
        for i in range(5, 101, 5):
            if (n, len(calls), i) not in ((31, 1, 100), (35, 2, 100), (36, 2, 50)):
                report(i)
        if (n, len(calls)) in ((32, 2), (37, 1)):
            return "occupied"
        if (n, len(calls)) in ((34, 1), (38, 2)):
            return "unknown"
        return "zeroed"

    with patch.object(reader.os, "pread", pread):
        reader.regions(handle, placement, expected, scan)
    assert blocks == list(metadata) * 2
    assert calls == [(58 * GIB + shift, 128 * MIB), (58 * GIB + shift + 128 * MIB, 32 * GIB - 128 * MIB)]


def integrity():
    pieces = []

    class Capture:
        def check(self, label, command):
            pieces.append((label, command))

    try:
        reader.transfer(Capture(), [b"x" * 160] * 48)
    except ValueError:
        assert not pieces
    else:
        raise AssertionError("Oversized input was accepted")
    lines = reader.program("shared", FINGERPRINT, TOKEN)
    payload = reader.transfer(Capture(), lines)
    assert len(pieces) > 2 and pieces[-1][0] == b"SOURCE"
    source = b"\n".join(lines) + b"\n"
    assert hashlib.sha256(source).hexdigest().encode() in pieces[-1][1]
    assert payload == b'printf "%s" "$blasto_read" | base64 -d'
    blocks = []
    for pos, (label, cmd) in enumerate(pieces[:-1]):
        assert label == b"READ" + bytes([65 + pos])
        prefix = b"blasto_read+=" if pos else b"blasto_read="
        assert cmd.startswith(prefix)
        blocks.append(cmd[len(prefix):])
    assert b"".join(blocks) == base64.b64encode(source)
    assert all(0 < len(block) <= 640 for block in blocks)
    # Run only the transfer and checksum, never the decoded guest program.
    exact = b"\n".join(c for _, c in pieces) + b"\n"
    changed = exact.replace(blocks[0], (b"A" if blocks[0][0] != 65 else b"B") + blocks[0][1:], 1)
    # A trailing invalid character can leave the decoded bytes unchanged.
    malformed = exact.replace(blocks[-1] + b"\n", blocks[-1] + b"!\n", 1)
    assert malformed != exact
    for script, status in ((exact, 0), (changed, 1), (malformed, 1)):
        q = subprocess.run(["bash", "-e"], input=script, capture_output=True, timeout=4)
        assert q.returncode == status and not q.stdout
        assert bool(q.stderr) == (script == malformed)


def serial(n):
    port = Serial(28)
    marker = "HV_READ_" + ("d" * 32 if n == 43 else NONCE) + (" shared" if n == 44 else " aligned")
    if n in (40, 41):
        marker += "\r" * (n - 39)
    if n == 45:
        marker += " extra"
    if n == 46:
        marker = "x" + marker
    prompt = "blasto@blasto:~$ "
    rows = [marker, prompt, "HV_FINAL_" + TOKEN.decode(), prompt]
    if n == 42:
        rows.insert(0, prompt)
    if n in (47, 48):
        rows.pop(n - 45)
    if n == 49:
        rows.insert(0, "HV_FAILURE")
    if n == 50:
        rows.insert(0, "Kernel panic")
    source = b"\n".join(reader.program("aligned", FINGERPRINT, NONCE.encode())) + b"\n"
    count = (len(base64.b64encode(source)) + 639) // 640
    replies = []
    for letter in "ABCDEFGHIJKLMNOP"[:count]:
        replies.extend(["HV_READ" + letter + "_" + TOKEN.decode(), prompt])
    replies.extend(["HV_SOURCE_" + TOKEN.decode(), prompt])
    if n == 61:
        replies[2] = "HV_FAILURE"
    if n == 62:
        replies[-2] = "HV_FAILURE"
    port.inbox = BytesIO(("\r\n".join(replies + rows) + "\r\n").encode())
    with patch.object(reader.secrets, "token_hex", return_value=NONCE):
        status = StringIO()
        try:
            reader.read(Console(port, TOKEN), "aligned", FINGERPRINT, status=status)
        finally:
            final = {39: "counters", 40: "counters", 47: "counters", 48: "counters",
                     61: "chunk-B", 62: "digest"}.get(n, "scan")
            hint = reader.failure_hint(status.getvalue().encode())
            assert hint == "Last reservation step aligned " + final
            if n == 42:
                assert b"sudo -k" not in port.sent
            if n in (61, 62):
                assert b"sudo -n timeout" not in port.sent
    assert port.sent.startswith(b"if blasto_read=") and b"sudo -n timeout" in port.sent
    assert b"sudo -k" in port.sent
    subprocess.run(["bash", "-n"], input=port.sent, timeout=5, check=True)


def order(n):
    requests = ["install", "aligned " + FINGERPRINT, "shared " + FINGERPRINT]
    if n in (52, 53, 54):
        requests.pop(n - 52)
    if n == 55:
        requests[1], requests[2] = requests[2], requests[1]
    if n == 56:
        requests[1] += "x"
    if n == 57:
        requests[2] = requests[1]
    if n == 58:
        requests.append("install")
    requests.insert(2, "attached aligned")
    requests.insert(4, "attached shared")
    if n in (64, 65, 66, 67, 68, 69):
        if n in (64, 65):
            requests.pop(2 if n == 64 else 4)
        elif n in (66, 67):
            requests[2 if n == 66 else 4] = "attached " + ("shared" if n == 66 else "aligned")
        elif n == 68:
            requests[2] += " extra"
        else:
            requests.insert(2, "ready aligned")
    output, logins, copies, reads = StringIO(), [], [], []
    trace = StringIO()

    @contextmanager
    def connect(name):
        assert name == NAME
        yield object()

    def setup(session, stage, secret, checkpoint):
        assert stage == "install" and checkpoint is None and len(secret) == 48
        logins.append(secret)

    def owner(session, secret, placement, *, status):
        assert status is trace
        assert logins[0] == secret
        logins.append(placement)

    def connected(session, secret, placement, *, status):
        assert status is trace and secret == logins[0] and logins[-1] == placement
        assert reads == copies
        copies.append(placement)

    def scan(session, layout, value, *, status):
        assert copies[-1] == layout
        assert status is trace
        assert value == FINGERPRINT
        reads.append(layout)
        if n == 60 and len(reads) == 2:
            raise ValueError("Scan failed")

    with patch.object(reader, "connect", connect), patch.object(reader.setup, "trial", setup), \
            patch.object(reader, "login", owner), patch.object(reader, "attached", connected), \
            patch.object(reader, "read", scan):
        reader.drive("other" if n == 59 else NAME, StringIO("\n".join(requests) + "\n"), output, status=trace)
    assert trace.getvalue().splitlines() == ["BLASTO_RESERVATION " + s for s in (
        "setup install", "aligned connect", "aligned waiting", "aligned ack",
        "shared connect", "shared waiting", "shared ack")]
    assert logins[1:] == copies == reads == ["aligned", "shared"]
    assert output.getvalue().splitlines() == [
        "verified install", "ready aligned", "verified aligned", "ready shared", "verified shared"]


def pairing(n=-1, *, case=-1):
    # FaultWire cuts a reply off at the next prompt. Echoes travel separately.
    from unittest.mock import call
    from hyperv_restore_keys_fixture import FaultWire
    from hyperv_setup_fixture import PASS, PROMPT, TOKEN, checked

    layout = "shared" if n == 1 or case == 1 or case >= 28 or 40 <= n < 44 else "aligned"
    boot = "installed" if layout == "aligned" else "unchanged"
    before = b"SILENT PLATFORM PRIMARY FIRST SYSTEM".split()
    after = b"DISCOVER SECOND SECTOR ACCESS PARTITIONS MOUNTS DISK DRIVER BLANK PREPARED".split()
    rows = [b"blasto login: ", b"Password: ", b"BLASTO_CONSOLE_READY", PROMPT]
    for label in before + [b"ARMDISK", b"DISKKEYS"] + after + [b"DISKQUIET"]:
        rows.extend((b"HV_ARMDISK" if label == b"ARMDISK" else checked(label), PROMPT))
    stale = b"f" * len(TOKEN)
    assert stale != TOKEN
    poll = checked(b"DISCOVER")
    quiet = checked(b"DISKQUIET")
    pending = -1
    if 2 <= n < 16:
        rows[rows.index(checked((before + after)[n - 2]))] = b"HV_FAILURE"
    elif case in (5, 8, 16, 23):
        label = {5: b"HV_ARMDISK", 8: checked(b"DISKKEYS"), 16: poll, 23: quiet}[case]
        pending = len(b"\r\n".join(rows[:rows.index(label) + 2]))
    elif case == 22:
        rows[-1] = b""  # Keep the last marker's line ending.
    injections = {
        2: (b"HV_ARMDISK", PROMPT), 3: (b"HV_ARMDISK", b"HV_ARMGUI"),
        4: (b"HV_ARMDISK", b"HV_ARMDISK"), 7: (checked(b"DISKKEYS"), checked(b"DISKKEYS").replace(TOKEN, stale)),
        11: (poll, poll.replace(TOKEN, stale)), 12: (poll, PROMPT), 13: (poll, b"> "),
        14: (poll, poll + b"\r"), 15: (poll, poll), 17: (checked(b"SECOND"), poll),
        19: (checked(b"BLANK"), checked(b"BLANK").replace(TOKEN, stale)),
        21: (quiet, quiet.replace(TOKEN, stale)), 24: (quiet, quiet), 25: (quiet, b"HV_FAILURE"),
    }
    if 40 <= n < 48:
        # Reuse the four existing transport faults on both layouts.
        case = 28 + 4 * after.index(b"PREPARED") + (n - 40) % 4
    shared_step = None
    if case >= 28:
        index, kind = divmod(case - 28, 4)
        label = checked(after[index])
        shared_step = reader.CHECKS[index][0]
        if kind:
            injections[case] = label, (label.replace(TOKEN, stale), label, b"> ")[kind - 1]
            shared_step += "-order"
    if case in injections:
        label, reply = injections[case]
        rows.insert(rows.index(label), reply)  # A correct reply must not rescue the exchange.
    fault, batch = {6: (5, 0), 9: (5, 1), 10: (2, 1), 18: (5, 8),
                    20: (5, 11), 26: (2, 11), 27: (1, 1)}.get(case, (None, -1))
    if case >= 28 and kind == 0:
        fault, batch = 5, 1 + index
    wire = FaultWire(rows, batch, fault, pending)
    wire.batch = 1 if case in (0, 14) else 4096
    status = StringIO()
    with patch.object(reader.secrets, "token_hex", return_value=TOKEN.decode()):
        session = reader.console(wire, boot)
    port = session.stream
    with patch.object(reader.time, "sleep") as delay, patch.object(reader.setup, "owner") as owner:
        try:
            reader.login(session, PASS, layout, status=status)
            sent = wire.sent.getvalue()
            assert b"/dev/sdb" not in sent and b"/block/sdb" not in sent
            assert b"/dev/sda2[/@root]" in sent and b"sda 4294967296" in sent
            assert b"hv_storvsc" in sent and b"/dev/sr0" in sent
            reader.attached(session, PASS, layout, status=status)
        except ValueError:
            owner.assert_not_called()
            if 2 <= n < 16:
                step = ["ready", "platform", "primary", "controller", "system", "discovery-reply", "sizes-reply",
                        "sector-reply", "access-reply", "entries-reply", "mounts-reply", "disks-reply",
                        "driver-reply", "writes-reply"][n - 2]
            elif shared_step:
                step = shared_step
            else:
                step = {
                    2: "opening-order", 3: "opening-order", 4: "opening-order", 5: "keys",
                    6: "keys", 7: "keys-order", 8: "keys-prompt", 9: "discovery", 10: "discovery",
                    11: "discovery-order", 12: "discovery-order", 13: "discovery-order",
                    14: "discovery-order", 15: "discovery-order", 16: "sizes", 17: "sizes-order",
                    18: "driver", 19: "writes-order", 20: "quiet", 21: "quiet-order",
                    22: "quiet-prompt", 23: "quiet-prompt", 24: "quiet-order", 25: "quiet-reply", 26: "quiet",
                }[case]
            assert reader.failure_hint(status.getvalue().encode()) == "Last reservation step " + layout + " " + step, (n, case, step, reader.failure_hint(status.getvalue().encode()))
            raise
        finally:
            assert session.stream is port and session.progress is None
            assert wire.injected == bool(fault) and wire.sent.getvalue().splitlines().count(PASS) <= 1
            assert all(PASS not in s for s in wire.typed)
            log = status.getvalue().encode()
            assert all(line in reader.MARKERS for line in log.splitlines())
            assert not any(s in log for s in (TOKEN, PASS, stale, poll, b"HV_FAILURE", b"lsblk"))
        owner.assert_called_once_with(session, PASS, boot)
    assert not session.buffer and not wire.data.read() and not wire.visible and not wire.pending
    sent = wire.sent.getvalue()
    opening, = [s for s in sent.splitlines() if b"stty icanon echo" in s]
    assert len(opening) <= 75 and TOKEN not in opening and b"HV_ARMDISK" not in opening
    assert delay.call_args_list.count(call(5)) == 1
    assert delay.call_args_list.count(call(0.090)) == len(opening) + 1
    assert len(wire.typed) == 12 and sent.splitlines()[-12:] == wire.typed
    assert b"t.ICANON|t.ECHO" in wire.typed[0] and b"stty -echo -echonl" in wire.typed[-1]
    assert all(s in sent for s in (reader.DISCOVER, reader.DISKS, reader.DRIVERS, reader.NO_WRITES))
    assert reader.PREFLIGHT in wire.typed[-2] and reader.setup.OWNER in wire.typed[-2]
    assert b"sudo " not in sent and sent.splitlines().count(PASS) == 1
    subprocess.run(["bash", "-n"], input=sent, timeout=5, check=True)


def typing(scenario):
    try:
        pairing(case=scenario)
    except ValueError:
        return 0
    return 1


def discovery(case):
    # Use shell builtins in place of every disk-facing operation and sleep.
    preamble = br"""
elapsed=0
sleep() {
    [[ "$*" == 1 ]] || exit 17
    ((elapsed+=1))
}
test() {
    if [[ "$1" == -b ]]; then
        [[ "$2" == /dev/sdb ]] || exit 18
        ((id!=13 && (id!=14 || elapsed>=35) && (id!=15 || elapsed>=36)))
    else
        builtin test "$@"
    fi
}

lsblk() {
 case "$*" in
  '-bdnr -o NAME,TYPE,SIZE')
    echo 'loop0 loop 2222'
    echo 'sr0 rom 390309888'
    if [[ $id == 12 ]];then echo 'sdb disk 4294967296';echo 'sda disk 103079215104';return;fi
    [[ $id != 5 ]] || echo 'sdc disk 1073741824'
    [[ $id == 1 ]] || echo "sda disk $((4294967296+(id==2)))"
    [[ $id == 3 ]] || echo "sdb disk $((103079215104+(id==4)))"
    ;;
  '-nro NAME /dev/sdb')
    echo sdb
    for ((i=1; i<=6+(id==9)-(id==10)-(id==16 && elapsed<4); i++));do echo "sdb$i";done
    ;;
  '-nro MOUNTPOINTS /dev/sdb')
    if ((id==17));then return 1;fi
    for i in {1..7};do if ((id==11 && i==5));then echo /mnt/test;else echo;fi;done
    ;;
  *) return 33;;
 esac
}
cat() {
 case "$*" in
 '/sys/block/sdb/queue/logical_block_size') echo "$((id==6 ? 4096 : 512))";;
 '/sys/block/sdb/removable /sys/block/sdb/ro') echo "$((id==7))";echo "$((id==8))";;
 *) return 34;;
 esac
}
"""
    script = preamble + b"\nid=" + str(case).encode() + b"\nif " + reader.DISCOVER
    script += b" && " + reader.DISKS + b'; then echo yes "$elapsed"; else echo no "$elapsed"; fi'
    result = subprocess.run(["/bin/bash", "--norc", "--noprofile"], input=script,
                            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, capture_output=True, check=True, timeout=5)
    assert not result.stderr
    verdict, elapsed = result.stdout.strip().split()
    assert int(elapsed) == {9: 36, 10: 36, 13: 36, 14: 35, 15: 36, 16: 4}.get(case, 0)
    return int(verdict == b"yes")


def attachment(scenario):
    try:
        if scenario < 16:
            pairing(scenario)
        elif scenario < 22:
            order(scenario - 16 + 64)
        elif scenario < 40:
            return discovery(scenario - 22)
        else:
            pairing(scenario)
    except ValueError:
        return 0
    return 1


def detached(n):
    """Compare the actual detached reader to the guest fingerprint using sparse test payloads."""
    import reserved_bytes_fixture as vhdx
    import windows_image
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from uuid import UUID

    shared = n in (1, 2, 4, 5, 7, 9)
    shift = MIB if shared else 0
    placement = "shared" if shared and n != 7 else "aligned"
    arch = "arm64" if n == 10 else "amd64"
    start, end = 58 * GIB + shift, 90 * GIB + shift
    gpt = vhdx.gpt
    entries = [(gpt.EFI, 48 * MIB, 256 * MIB), (gpt.MSR, 320 * MIB, 16 * MIB),
               (gpt.DATA, GIB + shift, 57 * GIB), (gpt.BOOT, start, 128 * MIB),
               (gpt.ROOT, start + 128 * MIB, 32 * GIB - 128 * MIB),
               (gpt.RECOVERY, 92 * GIB + shift, GIB)]
    parts = [(kind, UUID(int=i + 2), offset, length) for i, (kind, offset, length) in enumerate(entries)]
    chunks, token = {}, object()

    def capture(fd, data, offset):
        assert fd is token and offset not in chunks and len(data) in (512, 16384)
        chunks[offset] = bytes(data)
        return len(data)

    with patch.object(windows_image.os, "pwrite", capture):
        windows_image.table(token, UUID(int=1), 96 * GIB, parts, windows_span=True)
        windows_image.boot_record(token, parts)
    with TemporaryDirectory(prefix="blasto-") as tmp:
        folder = Path(tmp).resolve()
        path = folder / f"fixture-{placement}.vhdx"
        subprocess.run(["qemu-img", "create", "-q", "-f", "vhdx", "-o",
                        f"block_size={2 * MIB},block_state_zero=on", path, "96G"], check=True, timeout=20)
        commands = ["qemu-io", "-f", "vhdx"]
        for i, (offset, data) in enumerate(chunks.items()):
            (folder / f"chunk{i}").write_bytes(data)
            commands += ["-c", f"write -q -s chunk{i} {offset} {len(data)}"]
        if n in (2, 3, 4, 5, 9):
            offset = {2: start - 512, 3: 96 * GIB - 16896, 4: start, 5: end - 512, 9: end}[n]
            (folder / "marker").write_bytes(bytes(511) + b"x")
            commands += ["-c", f"write -q -s marker {offset} 512"]
        subprocess.run([*commands, path], cwd=folder, check=True, timeout=20)
        with path.open("rb") as stream:
            disk = vhdx.Detached(stream)
            # Derive the expected handoff before considering damaged disk bytes.
            items = tuple(gpt.Part(i, *row) for i, row in enumerate(parts, 1))
            code = gpt.Layout(UUID(int=1), 96 * GIB, items, "arm64" if n == 6 else arch, bytes(32)).code
            (folder / f"handoff-{placement}.txt").write_text(code, encoding="ascii")
            output = StringIO()
            with redirect_stdout(output):
                vhdx.adapter["main"](folder, arch, placement, True)
            record = output.getvalue()
            assert record.endswith("\n") and reader.DIGEST.fullmatch(record[:-1])

            def read(fd, count, where):
                raw = disk.pread(fd, count, where)
                if n == 8 and where in (GIB + shift, start - 512):
                    return b"x" + raw[1:]
                return raw

            with patch.object(reader.os, "pread", read):
                if reader.identity(disk, shift) != record[:-1]:
                    raise ValueError("The guest and detached image disagree")


def reference(scenario):
    from checkpoints import Refused
    try:
        detached(scenario)
    except (Refused, ValueError):
        return 0
    return 1


def measure(scenario):
    try:
        if scenario < 13:
            receipt(scenario)
        elif scenario < 24:
            inputs(scenario)
        elif scenario < 39:
            sectors(scenario)
        elif scenario < 51 or scenario in (61, 62):
            serial(scenario)
        elif scenario == 63:
            integrity()
        else:
            order(scenario)
    except ValueError:
        return 0
    return 1
