"""Execute the AnyCPU planner under Mono for both media CPU selections."""
from functools import lru_cache
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def build():
    subprocess.run([ROOT / "scripts/windows-setup"], cwd=ROOT, check=True, timeout=60)
    return ROOT / "out/windows/PlannerTests.exe"


def measure(arch, case):
    with tempfile.TemporaryDirectory() as folder:
        result = subprocess.check_output(["mono", build(), arch, str(case), folder],
                                         cwd=ROOT, text=True, timeout=20).splitlines()
    code = int(result.pop())
    if code in (2, 4):
        record, token = result
        digest = hashlib.sha256(record.encode("ascii")).hexdigest().upper()[:16]
        if token != "-".join(digest[i:i + 4] for i in range(0, 16, 4)):
            raise AssertionError("The installation code does not describe this layout.")
        version, cpu, _, _, *rows = record.split("|")
        if (version, cpu) != ("blasto-dual-v1", arch):
            raise AssertionError("Unsupported Windows handoff.")
        entries = [row.split(":") for row in rows]
        boot, system = [p for p in entries if p[1].endswith(("0011", "0012"))]
        start = {3: 49, 31: 85, 61: 49}.get(case, 50) * 2**30
        size = {1: 16, 2: 128}.get(case, 32) * 2**30
        if (boot[0], int(boot[2]), int(boot[3]), system[0], int(system[2]), int(system[3])) != (
                "d8225ec9-1512-4826-9104-05a9376faf34", start, 128 * 2**20,
                "622e59a7-8331-4eea-97a4-c3cdb76e9bf5", start + 128 * 2**20, size - 128 * 2**20):
            raise AssertionError("Unexpected locations for the new partitions.")
    elif result:
        raise AssertionError("An incomplete reservation must not produce a code.")
    return code
