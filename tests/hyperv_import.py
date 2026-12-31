"""Pass one private Linux export to the same temporary Windows runner."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_exchange import digest, incoming, require, volume_size
from hyperv_export_guest import COPIES, PHASES, selection
from hyperv_export_source import DISK, SIZE
import hyperv_local as host


SCRIPT = Path(__file__).with_name("windows") / "hyperv-export.ps1"
HOME = "/home/builder"


def builder(name):
    require(re.fullmatch("BlastoProbe-[0-9a-f]{32}", name), "Expected a temporary build")
    return ["--distribution", name, "--user", "builder", "--exec", "/usr/bin/env", "-i",
            "-C", HOME + "/source", "HOME=" + HOME, "USER=builder", "LC_ALL=C.UTF-8",
            "PATH=/usr/sbin:/usr/bin:/sbin:/bin"]


def prepare(name, count, checksum):
    volume_size(count, "core")
    require(re.fullmatch("[a-f0-9]{64}", checksum), "Expected the tested Core ISO")
    reply = host.wsl([*builder(name), "/usr/bin/python3", "-IB", "tests/hyperv_export_source.py",
                      str(count), checksum], timeout=4800)
    match = re.fullmatch(rb"([1-9][0-9]{8,9}) ([0-9a-f]{64})\r?\n", reply)
    require(match and 256 * 1024**2 <= int(match[1]) <= SIZE, "Invalid Linux export report")
    return int(match[1]), match[2].decode("ascii")


def copy(name, target):
    require(target.name == DISK, "Use the standard Core disk name")
    exe = Path(os.environ["SystemRoot"]) / "System32" / "wsl.exe"
    with target.open("xb") as stream:
        result = subprocess.run([exe, *builder(name), "/bin/cat", "out/exports/" + DISK],
                                env={k: v for k, v in os.environ.items() if k.upper() != "WSLENV"},
                                cwd=Path(os.environ["LOCALAPPDATA"]), timeout=600,
                                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.PIPE)
    require(result.returncode == 0, "Local VHDX copy failed")


def results(lines, status):
    expected = ["Verified the detached export with Windows."]
    for name in COPIES:
        expected.extend(f"Confirmed {name} {phase} and guest shutdown." for phase in PHASES)
        expected.append(f"Removed guest {name} and its copy.")
    expected.append("Verified separate identities and the unchanged export.")
    # Only fixed local step names may reach diagnostics.
    matched = 0
    for line, target in zip(lines, expected):
        if line != target.encode("ascii"):
            break
        matched += 1
    require(status == 0 and matched == len(lines) == len(expected),
            f"Disk import stopped after {matched} of {len(expected)} confirmations")
    for line in expected:
        print(line, flush=True)


class Import:
    def __init__(self, directory, run):
        self.directory = directory
        self.run = run
        self.disk = directory / DISK
        self.note = directory / "checks.json"
        self.receipt = None

    def verify(self):
        require(self.receipt is not None, "Missing Linux result")
        incoming(self.directory, [self.disk.name, self.note.name])
        require(self.note.stat().st_size <= 512 and self.note.read_bytes() == self.receipt,
                "Local disk report changed")
        data = json.loads(self.receipt)
        require(self.disk.stat().st_size == data["size"] and digest(self.disk) == data["sha256"],
                "Local VHDX changed")
        with self.disk.open("rb") as stream:
            require(stream.read(8) == b"vhdxfile", "Unexpected disk format")

    def save(self, name, count, checksum):
        require(self.receipt is None, "Use a new test directory")
        incoming(self.directory, [])
        print("Installing Core offline and comparing exported sectors in WSL.", flush=True)
        size, sha = prepare(name, count, checksum)
        copy(name, self.disk)
        data = json.dumps(dict(self.run, size=size, sha256=sha, virtual=SIZE)).encode("ascii")
        with self.note.open("xb") as stream:
            require(stream.write(data) == len(data), "Partial report")
        self.receipt = data
        self.verify()
        print("Matched the private Windows copy to the Linux export.", flush=True)

    def start(self):
        require(self.run == selection(os.environ) and not host.registered(),
                "Start only after removing the temporary distribution")
        require(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() ==
                self.run["commit"] and not subprocess.check_output(["git", "status", "--porcelain"]),
                "Expected the same clean checkout")
        self.verify()
        run = subprocess.run(["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", SCRIPT],
                             env=dict(os.environ, BLASTO_LOCAL_FOLDER=self.directory.name),
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=3900)
        self.verify()
        results(run.stdout.splitlines(), run.returncode)


@contextmanager
def workspace():
    run = selection(os.environ)
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(os.name == "nt" and re.fullmatch("[A-Za-z]:", root.drive) and root.is_dir(),
            "Expected a local Windows temporary directory")
    with tempfile.TemporaryDirectory(dir=root, prefix="blasto-local-") as folder:
        directory = Path(folder)
        require(directory.resolve() == directory and directory.parent == root and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", directory.name), "Unexpected export folder")
        yield Import(directory, run)
    require(not directory.exists(), "Temporary Windows disk remains")
    print("Removed the private Windows export.", flush=True)
