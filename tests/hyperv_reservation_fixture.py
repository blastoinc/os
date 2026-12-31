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
    assert len(names) == 92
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
    output, logins, reads = StringIO(), [], []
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

    def scan(session, layout, value, *, status):
        assert status is trace
        assert value == FINGERPRINT
        reads.append(layout)
        if n == 60 and len(reads) == 2:
            raise ValueError("Scan failed")

    with patch.object(reader, "connect", connect), patch.object(reader.setup, "trial", setup), \
            patch.object(reader, "login", owner), patch.object(reader, "read", scan):
        reader.drive("other" if n == 59 else NAME, StringIO("\n".join(requests) + "\n"), output, status=trace)
    assert trace.getvalue().splitlines() == ["BLASTO_RESERVATION " + s for s in (
        "setup install", "aligned connect", "aligned ack", "shared connect", "shared ack")]
    assert logins[1:] == reads == ["aligned", "shared"]
    assert output.getvalue().splitlines() == ["verified install", "verified aligned", "verified shared"]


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
