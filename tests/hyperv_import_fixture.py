"""Test the local export, Windows copy and four starts without attaching a disk."""
from contextlib import contextmanager, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import hyperv_export_guest as worker
import hyperv_export_source as source
import hyperv_import as trial
import hyperv_local_fixture as local
from hyperv_console import Console
from hyperv_console_fixture import Serial, TOKEN
from hyperv_exchange import digest
from hyperv_local_live_fixture import COUNT, ENV, NAME


CHECK = "a" * 64
VHDX = b"vhdxfile" + bytes(6)
RUN = dict(ENV, BLASTO_WINDOWS_CHECK="core-import")
LINES = [
    b"Verified the detached export with Windows.",
    b"Confirmed one installed and guest shutdown.",
    b"Confirmed one unchanged and guest shutdown.",
    b"Removed guest one and its copy.",
    b"Confirmed two installed and guest shutdown.",
    b"Confirmed two unchanged and guest shutdown.",
    b"Removed guest two and its copy.",
    b"Verified separate identities and the unchanged export.",
]


def choose(n):
    if n == 0:
        local.workflow()
    elif n == 1:
        local.lifecycle(69)
    elif n == 2:
        assert worker.selection(RUN)["trial"] == "core-import"
    else:
        key, value = {
            3: ("BLASTO_WINDOWS_CHECK", "core-live"), 4: ("BLASTO_TRIAL", "core-import"),
            5: ("GITHUB_JOB", "recipient"), 6: ("GITHUB_REF", "refs/heads/dev"),
            7: ("GITHUB_RUN_ID", "01"), 8: ("GITHUB_RUN_ATTEMPT", ""),
            9: ("RUNNER_ENVIRONMENT", "self-hosted"), 10: ("RUNNER_ARCH", "ARM64"),
            11: ("GITHUB_REPOSITORY", "somewhere/else"),
        }[n]
        worker.selection(dict(RUN, **{key: value}))


def preparation(n):
    start = 256 * 1024**2
    size = {13: 4 * 1024**3, 14: start - 1, 15: 4 * 1024**3 + 1}.get(n, start)
    report = (str(size) + " " + CHECK + "\n").encode()
    reports = {13: report.replace(b"\n", b"\r\n"), 16: report.upper(), 17: report[:-2] + b"\n",
               18: report + report, 19: b"0" + report, 20: report[:-1]}
    with patch.object(trial.host, "wsl", return_value=reports.get(n, report)) as call:
        result = trial.prepare("Other" if n == 21 else NAME, COUNT - (n == 22),
                               CHECK.upper() if n == 23 else CHECK)
        assert result == (size, CHECK)
        args, = call.call_args.args
        assert args[:4] == ["--distribution", NAME, "--user", "builder"]
        assert args[-5:] == ["/usr/bin/python3", "-IB", "tests/hyperv_export_source.py", str(COUNT), CHECK]


def linux(n, root):
    out = root / "out"
    out.mkdir()
    original = out / "core.iso"
    original.write_bytes(b"checked")
    checksum = digest(original)
    destination = out / "exports"
    if n == 25:
        destination.mkdir()

    def install(arch, edition, work, phase, timeout, *, network, fresh):
        assert (arch, edition, phase, network, fresh) == ("amd64", "core", "install", "offline", True)
        if n != 27:
            (work / "checkpoint").write_bytes(b"snapshot")

    def produce(args, **kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["check"]
        if args[0] == "qemu-img":
            assert args[1:5] == ["create", "-q", "-f", "qcow2"] and args[-1] == "4294967296"
            args[5].write_bytes(b"test")
        else:
            assert args[0] == root / "scripts/export-vm" and args[2:] == ["amd64", "core", "vhdx"]
            destination.mkdir()
            path = destination / source.DISK
            path.write_bytes(VHDX)
            label = "other.vhdx" if n == 30 else path.name
            record = CHECK if n == 29 else digest(path)
            note = path.with_suffix(".vhdx.sha256")
            if n != 31:
                note.write_bytes((record + "  " + label + "\n").encode())
            if n == 28:
                args[1].write_bytes(b"changed")
            if n == 32:
                original.write_bytes(b"changed")
            if n == 33:
                os.link(path, destination / "second")

    with patch.object(source, "build_input", return_value=original), \
            patch.object(source.runpy, "run_path", return_value={"run": install}), \
            patch.object(source.subprocess, "run", side_effect=produce), \
            patch.object(source, "volume_size") as validate:
        result = source.export(root, (7, CHECK if n == 26 else checksum))
        validate.assert_called_once_with(7, "core")
        assert result == (len(VHDX), digest(destination / source.DISK))
        assert set(out.iterdir()) == {destination, original}


def saved(n, root):
    obj = trial.Import(root, worker.selection(RUN))

    def write(_name, path):
        path.write_bytes(b"12345678" if n == 41 else VHDX)

    data = b"12345678" if n == 41 else VHDX
    sha = hashlib.sha256(data).hexdigest()
    if n == 35:
        obj.verify()
    if n == 36:
        (root / "previous").touch()
    with patch.object(trial, "prepare", return_value=(len(data), sha)), patch.object(trial, "copy", write):
        obj.save(NAME, COUNT, CHECK)
        if n == 37:
            obj.save(NAME, COUNT, CHECK)
    if n == 38:
        obj.note.write_bytes(obj.receipt + b" ")
    elif n == 39:
        obj.disk.write_bytes(VHDX[:-1] + b"x")
    elif n == 40:
        obj.disk.write_bytes(VHDX + b"x")
    elif n == 42:
        os.link(obj.disk, root.parent / (root.name + "-linked"))
    elif n == 43:
        (root / "extra").touch()
    elif n == 44:
        obj.note.unlink()
    elif n == 45:
        obj.disk.unlink()

    def status(args, **kwargs):
        if args[:2] == ["git", "rev-parse"]:
            return ("0" * 40 if n == 48 else ENV["GITHUB_SHA"]) + "\n"
        assert args == ["git", "status", "--porcelain"]
        return b" M tests" if n == 49 else b""

    def run(args, **kwargs):
        assert args[-1] == trial.SCRIPT and kwargs["env"]["BLASTO_LOCAL_FOLDER"] == root.name
        if n == 50:
            obj.disk.write_bytes(b"changed")
        lines = LINES[:-1] if n == 52 else LINES
        return subprocess.CompletedProcess(args, 1 if n == 51 else 0, b"\r\n".join(lines), b"not printed")

    env = dict(RUN, GITHUB_RUN_ID="2") if n == 46 else RUN
    with patch.dict(os.environ, env, clear=True), patch.object(trial.host, "registered", return_value=n == 47), \
            patch.object(trial.subprocess, "check_output", side_effect=status), \
            patch.object(trial.subprocess, "run", side_effect=run):
        obj.start()


def transfer(n, folder):
    disk = folder / ("other.vhdx" if n == 54 else trial.DISK)

    def read(args, **kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL and "WSLENV" not in kwargs["env"]
        assert args[-2:] == ["/bin/cat", "out/exports/" + trial.DISK]
        kwargs["stdout"].write(VHDX)
        return subprocess.CompletedProcess(args, int(n == 55))

    with patch.dict(os.environ, {"LOCALAPPDATA": str(folder), "SystemRoot": str(folder), "WSLENV": "bad"}), \
            patch.object(trial.subprocess, "run", side_effect=read):
        trial.copy(NAME, disk)
    assert disk.read_bytes() == VHDX


def measure(n):
    try:
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()) as log:
            root = Path(directory).resolve() / "data"
            root.mkdir()
            if n <= 11:
                choose(n)
            elif n <= 23:
                preparation(n)
            elif n <= 33:
                linux(n, root)
            elif n <= 52:
                saved(n, root)
            else:
                transfer(n, root)
            if n == 34:
                assert log.getvalue().splitlines()[2:] == [line.decode() for line in LINES]
    except ValueError:
        return 0
    return 1


def serial(n):
    replies = [b"BLASTO_CONSOLE_READY"]
    for label in [b"SILENT", b"PLATFORM", b"DISK", b"DRIVER", b"SYSTEM"]:
        replies.append(b"HV_" + label + b"_" + TOKEN)
    nonce = b"b" * 64
    marker = b"BLASTO_COPY_OK " + nonce
    copies = {1: marker + b"\r", 8: marker + b"\r\r", 9: marker[:-1], 10: marker.upper(),
              11: marker + b"f", 12: b"prefix" + marker, 13: b"HV_FAILURE", 14: b"Kernel panic"}
    replies.extend([copies.get(n, marker), b"HV_FLUSH_" + TOKEN])
    if n in range(2, 8):
        del replies[n - 2]
    if n == 15:
        replies[-2] = b"blasto@blasto:~$ \r\n" + marker
    if n == 16:
        replies.pop()
    if n == 17:
        replies[-1] = b"HV_FLUSH_" + b"d" * 32
    if n == 18:
        replies[-2] = b""
    prompt = b"\r\nblasto@blasto:~$ \r\n"
    port = Serial(28)
    port.inbox = BytesIO(prompt.join(replies) + (b"\r\n" if n == 19 else prompt))
    value = worker.probe(Console(port, TOKEN), "a" * 32, "one", "installed")
    assert value == nonce and b"hv_storvsc" in port.sent and b"sudo -n" in port.sent
    assert b"first" not in port.sent and b".blasto-copy-test" in port.sent and b"sync" in port.sent
    subprocess.run(["bash", "-n"], input=port.sent, timeout=5, check=True)


def sequence(n):
    ids = ["blasto-core-" + c * 32 for c in "aabb"]
    labels = ["one installed", "one unchanged", "two installed", "two unchanged"]
    replies = [c.encode() * 64 for c in "aabb"]
    if n in (21, 22):
        ids[1 if n == 21 else 3] = "blasto-core-" + "c" * 32
    if n == 23:
        ids[2:] = ids[:2]
    if n == 24:
        ids[0] += "\t"
    if n == 25:
        ids[0] = "guest"
    if n == 26:
        labels[0] = "one unchanged"
    if n == 27:
        labels[2] = "one installed"
    lines = [label + " " + ident + "\n" for label, ident in zip(labels, ids)]
    if n in range(28, 32):
        lines.pop(n - 28)
    if n == 32:
        lines.append(lines[-1])
    if n in (33, 34):
        replies[1 if n == 33 else 3] = b"f" * 64
    if n == 35:
        replies[2:] = replies[:2]
    if n == 36:
        replies[0] = b""
    if n == 37:
        replies[3] = b"Z" * 64
    observed, results = [], StringIO()

    @contextmanager
    def connect(name):
        observed.append(name)
        yield object()

    with patch.object(worker, "connect", connect), patch.object(worker, "probe", side_effect=replies) as probe:
        worker.drive(StringIO("".join(lines)), results)
    assert observed == ids and probe.call_count == 4
    assert len({call.args[1] for call in probe.call_args_list}) == 1
    assert [" ".join(call.args[2:]) for call in probe.call_args_list] == labels
    assert results.getvalue().splitlines() == ["verified " + label for label in labels]


def output(n):
    data = LINES[:]
    if 39 <= n <= 46:
        data.pop(n - 39)
    if n == 47:
        data[1:3] = data[2:0:-1]
    if n == 48:
        data.append(b"extra")
    if n == 49:
        data[4] = b"private guest output"
    with redirect_stdout(StringIO()) as log:
        try:
            trial.results(data, int(n == 50))
        except ValueError as error:
            assert not log.getvalue() and "private" not in str(error)
            raise
    assert log.getvalue().splitlines() == [line.decode() for line in LINES]


def live(n):
    try:
        if n < 20:
            serial(n)
        elif n < 38:
            sequence(n)
        else:
            output(n)
    except ValueError:
        return 0
    return 1
