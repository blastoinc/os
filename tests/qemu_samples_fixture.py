"""Exercise numbered console records, real budget programs and report publication."""
import contextlib
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace

import qemu_samples


def observation(arch, profile, number, case):
    machine = "x86_64" if arch == "amd64" else "aarch64"
    memory, disk = (262144, 3145728) if profile == "core" else (786432, 6291456)
    status = "within target"
    if number == 5:
        memory += int(case in (2, 4))
        disk += int(case in (3, 4))
        status = {2: "memory above target", 3: "disk above target",
                  4: "memory and disk above target"}.get(case, status)
    ticks = 1 if case == 24 and number == 4 else number
    lines = [f"BLASTO_SAMPLE_HOST qemu {number} 2097152", "BLASTO_SAMPLE_READY",
             f"CPU_START {ticks} 0 1 71 0 0 0 0", f"CPU_END {ticks+2} 0 1 79 0 0 0 0",
             "SWAP_KIB 0", f"Blasto OS | {profile} | {machine} | Linux 6.12",
             f"Memory {memory} KiB | Disk {disk} KiB", f"Current sample | {status}",
             "BLASTO_SAMPLE_DONE"]
    prefix = b"login hidden\n"
    if case == 33:
        prefix += b"Blasto OS | previous prompt\nMemory 8 KiB | Disk 1 KiB\n"
    if number == 4:
        if case in (7, 10, 35):
            lines.pop({7: 0, 10: -1, 35: 1}[case])
        elif case in (8, 9, 11, 17):
            i = {8: 0, 9: 1, 11: 8, 17: 2}[case]
            lines.insert(i, lines[i])
        elif case == 16:
            lines[2], lines[3] = lines[3], lines[2]
        elif case == 36:
            lines.insert(0, lines.pop())
        elif case == 37:
            lines.extend(lines)
        elif case in (21, 38):
            size = 4097 if case == 21 else 4096
            # Spread the padding over the eight CPU counters. Each integer stays small.
            field, *values = lines[2].split()
            q, r = divmod(size - len("\n".join(lines)) - 1, len(values))
            lines[2] = " ".join([field, *("0" * (q + int(i < r)) + v for i, v in enumerate(values))])
        else:
            edits = {
                13: (0, "$ " + lines[0]), 14: (8, lines[8] + "X"),
                15: (6, lines[6].replace("KiB", "Ki\nservice\nB")),
                18: (4, "unrelated service"), 19: (5, lines[5] + "é"),
                20: (6, lines[6].replace("262144", "262\r144")),
                22: (0, lines[0].replace("qemu", "kvm")),
                23: (0, lines[0].replace(" 4 ", " 2 ")),
                25: (5, lines[5] + ".1"), 26: (5, lines[5].replace(machine, "other")),
                27: (5, lines[5].replace("core", "desktop")),
                28: (0, lines[0].replace("2097152", "100")),
                29: (7, "Current sample | disk above target"), 34: (4, "SWAP_KIB 0 private")
            }
            if case in edits:
                i, replacement = edits[case]
                lines[i] = replacement
    split = b"\nservice private\n" if case == 5 else b"\n"
    data = split.join(line.encode() for line in lines)
    if case == 12 and number == 4:
        return prefix + data
    log = prefix + data + b"\nservice private\n"
    return log.replace(b"\n", b"\r\n") if case == 6 else log


def publication(root, arch, case, run):
    # Keep the output and scheduling logic. Substitute the VM launches and disk tool.
    measure = runpy.run_path(str(Path(__file__).with_name("measure-installed.py")))["measure"]
    out = root / "out"
    iso = out / arch / f"blasto-core-{arch}.iso"
    iso.parent.mkdir(parents=True)
    iso.write_bytes(b"test input")
    digest = hashlib.sha256(iso.read_bytes()).hexdigest()
    iso.with_suffix(".iso.sha256").write_text(f"{digest}  {iso.name}\n")
    target = out / f"recorded-core-{arch}.json"
    if case == 41:
        target.write_bytes(b"existing")
    if case == 42:
        target.symlink_to(out / "absent")
    calls = []

    def sample(folder, cpu, profile, password, timeout, *, workload, number):
        assert cpu == arch and workload is None and profile == "core"
        calls.append(number)
        record = observation(cpu, profile, number, 0)
        if case == 40 and number == 5:
            record = record.replace(b"qemu 5", b"qemu 4")
        return "40.25", qemu_samples.capture(record)

    def report(cpu, profile, starts):
        return qemu_samples.report(cpu, profile, starts, run)

    vm = {"run": lambda a, p, d, phase, t, **kw: calls.append(phase)}
    disk = SimpleNamespace(run=lambda cmd, check: calls.append(cmd[1]))
    measure.__globals__.update(ROOT=root, VM=vm, sample=sample, subprocess=disk,
                               qemu_samples=SimpleNamespace(report=report))
    output = StringIO()
    try:
        with contextlib.redirect_stdout(output):
            measure(arch, "core", 100, reduced=case == 43, record=True)
    except (ValueError, FileExistsError):
        if case == 41:
            assert target.read_bytes() == b"existing" and not target.is_symlink()
        elif case == 42:
            assert target.is_symlink() and not (out / "absent").exists()
        else:
            assert not target.exists() and not target.is_symlink()
        if case in (41, 42, 43):
            assert calls == []
        if case == 40:
            assert calls == ["create", "install", "installed", 1, 2, 3, 4, 5, "check"]
        return 0
    assert calls == ["create", "install", "installed", 1, 2, 3, 4, 5, "check"]
    assert "BLASTO_SAMPLE_" not in output.getvalue()
    data = json.loads(target.read_text())
    assert data["installer_sha256"] == digest and data["layout"] == "btrfs-root-v1"
    assert data["within_target"] == 5 and len(data["records"]) == 5
    return 1


def shutdown(arch, case):
    # Exercise the actual reader and its last wait. The pipe holds a valid
    # sample followed by shutdown output, even if QEMU exits successfully.
    from desktop_poweroff_fixture import DOWN, REASON, STOP, WARNING
    sample = runpy.run_path(str(Path(__file__).with_name("measure-installed.py")))["sample"]
    profile = "core" if case == 46 else "desktop"
    number = None if case in (47, 48) else 1
    workload = 1 if case == 48 else None
    data = observation(arch, profile, 1, 0)
    if number is None:
        data = data[data.index(b"BLASTO_SAMPLE_READY"):]
    if workload:
        data += (b"LOW_BEGIN desktop 1\nLOW_TOTAL 1000000\nLOW_FILES_READY\nLOW_TOUCH 262144\n"
                 b"LOW_AVAILABLE 400000\nLOW_MEMORY_OK\nLOW_BROWSER_OK\nLOW_KILLS 0\nLOW_SWAP 0\nLOW_WORK_OK\n")
    tail = (WARNING if case == 49 else b"") + STOP + DOWN
    if case in (45, 47, 48):
        tail += WARNING
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as stream:
        with os.fdopen(writer, "wb") as output:
            output.write(b"BLASTO_CONSOLE_READY\nBLASTO_SILENT_READY\n" + data + tail)
        proc = SimpleNamespace(stdin=BytesIO(), stdout=stream, poll=lambda: 0, wait=lambda timeout: 0)
        vm = sample.__globals__["VM"]
        vm.update(launch=lambda *args, **kw: proc, sign_in=lambda *args: None,
                  authenticate=lambda *args: None, monitor=lambda _: contextlib.nullcontext(),
                  type_owner=lambda *args: None, poweroff=lambda _: None)
        try:
            value = sample(None, arch, profile, b"private-test-owner", 3, number=number, workload=workload)
        except RuntimeError as error:
            assert str(error) == REASON
            return 0
    if number is not None:
        assert value[1] == qemu_samples.capture(data)
    return 1


def measure(arch, run, case):
    if case >= 44:
        return shutdown(arch, case)
    if case >= 39:
        with tempfile.TemporaryDirectory() as parent:
            return publication(Path(parent), arch, case, run)
    profile = "desktop" if case in (1, 3, 4) else "core"
    starts = []
    try:
        for i in range(1, 6):
            value = qemu_samples.capture(observation(arch, profile, i, case))
            starts.append(("0.00" if case == 30 and i == 4 else f"{i+12}.75", value))
        if case == 31:
            starts.pop()
        elif case == 32:
            starts.append(starts[0])
        result = qemu_samples.report(arch, profile, starts, run)
    except ValueError:
        return 0
    assert result["detected_vm"] == "qemu" and result["system"] == "blasto"
    assert len(result["records"]) == len(result["samples"]) == 5
    assert "private" not in str(result) and "login" not in str(result)
    assert result["median"]["busy_percent"] == 20.0
    assert result["median"]["ready_seconds"] == 15.75
    assert all(r.count("\n") == 9 for r in result["records"])
    if case == 38:
        assert len(result["records"][3]) == 4096
    assert result["within_target"] in (4, 5)
    return 1 if result["within_target"] == 5 else 2
