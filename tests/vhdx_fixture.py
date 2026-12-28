"""Test VHDX requests with Mono and supply a fresh synthetic export to Windows CI."""
import base64
import gzip
import hashlib
import os
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile

import exports

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def build():
    probe = ROOT / "out/windows/ExportProbe.exe"
    probe.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mcs", "-warnaserror+", "-out:" + str(probe),
                    "scripts/ExportDisk.cs", "tests/windows/ExportProbe.cs"],
                   cwd=ROOT, check=True, timeout=60)
    return probe


def measure(case):
    answer = subprocess.check_output(["mono", build(), str(case)], cwd=ROOT, text=True, timeout=20)
    return int(answer)


def route(event, ref, cpu, mode):
    from arm_dispatch_fixture import CPUS, EVENTS, MODES, REFS, workflow, enabled, require
    doc = workflow()
    require(set(doc["on"]) == {"workflow_dispatch"}, "Expected manual CI")
    if EVENTS[event] not in doc["on"]:
        return 0
    kind, name = REFS[ref]
    context = {"github.event_name": EVENTS[event], "github.ref_type": kind, "github.ref": name,
               "inputs.guest_cpu": CPUS[cpu], "inputs.package_check": MODES[mode]}
    check = doc["jobs"]["check"]
    job = doc["jobs"]["windows-vhdx"]
    generate, = (s for s in check["steps"] if s.get("id") == "pattern")
    checkout, verify = job["steps"]
    require(doc["permissions"] == {"contents": "read"} and "permissions" not in job and
            job["runs-on"] == "windows-2022" and job["needs"] == "check" and
            checkout["uses"] == doc["jobs"]["windows-setup"]["steps"][0]["uses"] and
            checkout["with"] == {"persist-credentials": "false"}, "Unexpected Windows job")
    require(generate["run"] == "python3 tests/vhdx_fixture.py" and
            verify["run"] == "tests/windows/export.ps1" and verify["shell"] == "powershell",
            "Unexpected VHDX test command")
    for key in ("sample", "sha"):
        require(check["outputs"][key] == "${{ steps.pattern.outputs." + key + " }}" and
                verify["env"][key.upper()] == "${{ needs.check.outputs." + key + " }}",
                "Missing synthetic test data")
    selected = enabled(generate, context)
    require(enabled(job, context) == selected and enabled(checkout, context) and enabled(verify, context),
            "The fixture and provider check disagree")
    if selected:
        require(enabled(check, context) and not enabled(check["steps"][0], context),
                "The producer is unavailable")
    return int(selected)


def sample():
    # No file argument. Only the export made in this new directory can cross jobs.
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if exports.attempt(root, "amd64", 0, "vhdx") != 0:
            raise ValueError("Cannot create the synthetic export")
        disk = root / "out/exports/blasto-core-amd64.vhdx"
        if disk.is_symlink() or not disk.is_file() or disk.stat().st_size > 16 << 20:
            raise ValueError("Unexpected synthetic VHDX")
        raw = root / "sample.raw"
        subprocess.run(["qemu-img", "convert", "-f", "vhdx", "-O", "raw", disk, raw],
                       check=True, timeout=60)
        mib = 1 << 20
        if raw.read_bytes() != b"\xaa" * mib + bytes(14 * mib) + b"\x55" * mib:
            raise ValueError("Unexpected guest data in the synthetic export")
        data = disk.read_bytes()
    encoded = base64.b64encode(gzip.compress(data, mtime=0)).decode("ascii")
    if len(encoded) > 24576:
        raise ValueError("The synthetic export is too large for the Windows test")
    return encoded, hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    text, digest = sample()
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as outputs:
        outputs.write(f"sample={text}\nsha={digest}\n")
    print("Checked the 16 MiB patterned VHDX and prepared it for Windows.")
