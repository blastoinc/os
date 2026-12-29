"""Measure preview routing and data integrity locally, separately from native extraction."""
import base64
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
from unittest.mock import patch
import zipfile

from arm_dispatch_fixture import CPUS, EVENTS, MODES, REFS, enabled, require, workflow
import preview_transfer as transfer

HOSTS = (("macos-15", "arm64", "python3"), ("macos-15-intel", "amd64", "python3"),
         ("windows-2022", "amd64", "python"))


def route(event, ref, cpu, mode, selection):
    doc = workflow()
    require(set(doc["on"]) == {"workflow_dispatch"}, "Keep preview transfers manual")
    if EVENTS[event] not in doc["on"]:
        return 0
    option = doc["on"]["workflow_dispatch"]["inputs"]["preview_hosts"]
    require(option["type"] == "choice" and option["options"] == ["skip", "verify"] and
            option["default"] == "skip" and option["required"] == "false", "Expected an opt-in choice")
    kind, name = REFS[ref]
    context = {"github.event_name": EVENTS[event], "github.ref_type": kind, "github.ref": name,
               "inputs.guest_cpu": CPUS[cpu], "inputs.package_check": MODES[mode],
               "inputs.preview_hosts": ("skip", "verify", "")[selection]}
    check = doc["jobs"]["check"]
    job = doc["jobs"]["preview-hosts"]
    producer, = [s for s in check["steps"] if s.get("id") == "transfer"]
    checkout, test, observe = job["steps"]
    require(job["needs"] == "check" and job["runs-on"] == "${{ matrix.host }}" and
            doc["permissions"] == {"contents": "read"} and "permissions" not in job and
            job["strategy"]["fail-fast"] == "false", "Unexpected preview permissions or job setup")
    matrix = job["strategy"]["matrix"]
    expected = [{"host": host, "sample": "preview_" + arch, "python": exe} for host, arch, exe in HOSTS]
    require(matrix == {"include": expected}, "Expected two Mac hosts and one Windows host")
    scripts = "/tests/preview_transfer.py\n/tests/preview_host.py\n"
    require(checkout["uses"] == doc["jobs"]["windows-setup"]["steps"][0]["uses"] and
            checkout["with"] == {"persist-credentials": "false", "sparse-checkout": scripts,
                                 "sparse-checkout-cone-mode": "false"}, "Only the two check scripts belong on the host")
    require(observe == {"name": "Observe local VM prerequisites without starting a guest",
                        "run": '${{ matrix.python }} -IB tests/preview_host.py --observe "${{ matrix.host }}"'} and
            enabled(observe, context), "Unexpected host check command or inputs")
    require(producer["run"] == "python3 -IB tests/preview_transfer.py build" and
            test["run"] == '${{ matrix.python }} -IB tests/preview_transfer.py "${{ matrix.host }}"' and
            test["env"] == {"TRANSFER": "${{ needs.check.outputs[matrix.sample] }}"},
            "Unexpected preview commands")
    for arch in CPUS:
        require(check["outputs"]["preview_" + arch] == "${{ steps.transfer.outputs." + arch + " }}",
                "Missing transfer output")
    selected = enabled(job, context)
    require(enabled(producer, context) == selected and enabled(checkout, context) and enabled(test, context),
            "Inconsistent producer and host selection")
    if selected:
        require(enabled(check, context) and not enabled(check["steps"][0], context), "Producer cannot run")
    return len(matrix["include"]) if selected else 0


@lru_cache(maxsize=2)
def build(cpu):
    return transfer.samples(cpu)


def measure(cpu, case):
    other = "amd64" if cpu == "arm64" else "arm64"
    edition = "desktop" if case == 1 else "core"
    iso, files = transfer.contents(cpu, edition)
    record = json.loads(build(cpu))[edition]
    if case == 22:
        # Inspect both calls before starting a child. Only the host job runs PowerShell.
        path = Path("test folder") / (Path(iso).stem + "-preview.zip")
        source = {"PSModulePath": "custom modules", "SystemRoot": "root"}
        with patch.dict(os.environ, source, clear=True), \
                patch.object(transfer.subprocess, "check_output", return_value=record["sha"].upper()) as run:
            if not transfer.matches("windows-2022", path, record["sha"]):
                return 0
            transfer.extract("windows-2022", path)
            if os.environ.get("PSModulePath") != source["PSModulePath"] or run.call_count != 2:
                return 0
            for call, command in zip(run.call_args_list, ("Get-FileHash", "Expand-Archive")):
                env = {k.upper(): v for k, v in call.kwargs["env"].items()}
                if env != {"SAMPLE_FILE": path.name, "SYSTEMROOT": "root"} or \
                        call.kwargs["cwd"] != path.parent or command not in call.args[0][-1]:
                    return 0
        return 1
    if case == 23:
        with patch.object(transfer, "windows", return_value="?" * 64):
            try:
                transfer.matches("windows-2022", Path(iso), record["sha"])
            except ValueError:
                return 0
        return 1
    if case in (16, 17, 18, 19, 20, 21):
        host, machine = {16: ("macos-15", "arm64"), 17: ("macos-15-intel", "x86_64"),
                         18: ("windows-2022", "AMD64"), 19: ("windows-2022", "ARM64"),
                         20: ("macos-15-intel", "x86_64"), 21: ("macos-15", "x86_64")}[case]
        system = "Windows" if host == "windows-2022" else "Darwin"
        apple = "1" if case in (16, 20) else "0"
        with patch.object(transfer.platform, "system", return_value=system), \
                patch.object(transfer.platform, "machine", return_value=machine), \
                patch.object(transfer.subprocess, "check_output", return_value=apple):
            try:
                detected = transfer.native(host)
            except ValueError:
                return 0
            return int(detected == {h: a for h, a, _ in HOSTS}[host])
    if case == 2:
        record = json.loads(build(other))[edition]
    if case == 3:
        record = json.loads(build(cpu))["desktop"]
    if case == 4:
        record["sha"] = "0" * 64
    if case == 5:
        record["zip"] = record["zip"][:-4]
    if case == 6:
        record["extra"] = "nonstandard"
    if case in (7, 8, 9, 10):
        raw = BytesIO()
        with zipfile.ZipFile(BytesIO(base64.b64decode(record["zip"]))) as src, \
                zipfile.ZipFile(raw, "w") as dest:
            for entry in src.infolist():
                data = src.read(entry)
                if case == 7 and entry.filename.endswith("README.txt"):
                    continue
                if case == 8 and entry.filename.endswith(".iso"):
                    data = bytes(len(data))
                if case == 9 and entry.filename.endswith("SHA256SUMS"):
                    data = b"changed"
                dest.writestr(entry, data)
            if case == 10:
                dest.writestr("other.txt", b"Not part of a standard preview")
        record = {"zip": base64.b64encode(raw.getvalue()).decode(), "sha": transfer.digest(raw.getvalue())}

    # Exercise the real transfer and refusal sequence with standard library extraction.
    # The manual host jobs must separately verify shasum, ditto and PowerShell.
    def extract(host, archive):
        folder = archive.parent / "extracted"
        with zipfile.ZipFile(archive) as sample:
            sample.extractall(folder)
        source = folder / archive.stem
        if case == 11:
            (source / iso).write_bytes(b"changed")
        if case == 12:
            (source / "inventory/summary.json").unlink()
        if case == 13:
            (source / "unlisted").mkdir()
        if case == 14:
            (source / "NOTICE").unlink()
            (source / "NOTICE").symlink_to(source / "LICENSE")

    def matches(host, path, expected):
        return case == 15 or transfer.digest(path.read_bytes()) == expected

    with patch.object(transfer, "extract", extract), patch.object(transfer, "matches", matches):
        try:
            size = transfer.check("fixture", cpu, edition, record)
        except ValueError:
            return 0
        return int(size == len(files) == 13)
