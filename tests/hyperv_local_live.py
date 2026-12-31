"""Test a new standard Linux ISO on its build host. No media leaves the runner."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hyperv_local as host
from hyperv_exchange import check_iso, digest, incoming, ISO, MEDIA, require, volume_size


SCRIPT = Path(__file__).resolve().parent / "windows" / "hyperv-live.ps1"
RESULTS = [
    b"Verified the live Core console, UEFI, Hyper-V optical driver and diskless guest.",
    b"Hyper-V completed the requested guest shutdown.",
    b"Removed the temporary Core VM.",
    b"Verified the unchanged Core ISO.",
]


DESKTOP = "desktop-live"
INPUT = "desktop-input"
DESKTOP_ISO = "blasto-desktop-amd64.iso"
DESKTOP_RESULTS = [
    b"Verified diskless Desktop, UEFI, Hyper-V DVD and graphics, LXQt and the VM Check window.",
    RESULTS[1],
    b"Removed the temporary Desktop VM.",
    b"Verified the unchanged Desktop ISO.",
]

INPUT_REPLY = b"The guest received a virtual mouse click, six keystrokes and Return."
INPUT_RESULTS = [DESKTOP_RESULTS[0], INPUT_REPLY, *DESKTOP_RESULTS[1:]]
LINK = "core-link"
LINK_RESULTS = [
    b"Prepared two diskless Core guests on one private Hyper-V switch.",
    b"Verified both Hyper-V network drivers and two link-local exchanges.",
    b"Both private guests shut down normally.",
    b"Removed both private guests and their temporary virtual switch.",
    RESULTS[3],
]
SERVICES = "core-services"
SERVICE_STEPS = (
    "create", "dvd", "volume", "attach", "layout", "worker", "start",
    "install", "detach", "switch", "server", "client", "shutdown", "cleanup",
)
SERVICE_MARKERS = {b"BLASTO_SERVICE " + step.encode("ascii"): step for step in SERVICE_STEPS}
SERVICE_RESULTS = [
    b"Verified the server disk at SCSI 0:0 and the installer DVD at SCSI 0:1.",
    b"Installed Core offline on a new service disk.",
    b"Started the temporary server on a private Hyper-V switch.",
    b"Checked DHCP, system DNS, certificate refusal and HTTPS on the live client.",
    b"Verified shutdown of both Core guests and the service disk.",
    b"Removed the private service guests and their temporary switch.",
    RESULTS[3],
]
RESERVED = "core-reservation"
READ_RESULTS = [
    b"Installed Core with both Windows fixtures absent.",
    b"Read the entire 32 GiB aligned reservation in Core and verified the unchanged Windows fixture.",
    b"Read the entire 32 GiB shared reservation in Core and verified the unchanged Windows fixture.",
    b"Verified guest shutdown and the disposable Core disk after both reads.",
    RESULTS[2], RESULTS[3],
]
INSTALL = "core-install"
SETUP = "desktop-install"
SESSION = "desktop-session"
OWNER = b"Verified the installed Desktop session and retained Firefox shortcut."
PHASES = ("install", "installed", "unchanged", "recover", "restored")
STAGE = re.compile(rb"Verified (Core|Desktop) (install|installed|unchanged|recover|restored) and guest shutdown in ([1-9][0-9]{0,5}) ms\.")
DISK = b"Verified the disposable VHDX after recovery."
CLEAN = [f"Removed the temporary files for guest {number}.".encode("ascii") for number in (1, 2)]


APP = "core-app"
APP_ISO = "apps.iso"
APP_OWNER = b"Verified the installed app state."
APP_UNCHANGED = b"Verified the unchanged Debian test DVD."
APP_BUILD = b"""from pathlib import Path
import sys
sys.path.insert(0, '/home/builder/source/tests')
from hyperv_app_disc import build
print(*build(Path('/home/builder/source/out/apps.iso'), 'amd64'))
"""


def disc(name, target):
    require(re.fullmatch("BlastoProbe-[0-9a-f]{32}", name) and target.name == APP_ISO,
            "Expected fresh test media")
    result = host.wsl(["--distribution", name, "--user", "builder", "--exec", "/usr/bin/env", "-i",
                       "HOME=/home/builder", "PATH=/usr/bin:/bin", "LC_ALL=C",
                       "/usr/bin/python3", "-IB", "-"], APP_BUILD, timeout=540)
    message = re.fullmatch(rb"([1-9][0-9]{6,7}) ([a-f0-9]{64})\r?\n", result)
    require(message and 9 * 1024**2 <= int(message[1]) <= 21 * 1024**2, "Unexpected Debian DVD report")
    copy(name, target)
    return {"app_bytes": int(message[1]), "app_sha256": message[2].decode("ascii")}


def replies(lines, trial):
    """Use only fixed status messages and bounded phase timings."""
    require(trial in (MEDIA, INSTALL, DESKTOP, INPUT, SETUP, LINK, SESSION, SERVICES, RESERVED, APP), "Unknown local Hyper-V check")
    expected = {MEDIA: RESULTS, DESKTOP: DESKTOP_RESULTS, INPUT: INPUT_RESULTS,
                LINK: LINK_RESULTS, SERVICES: SERVICE_RESULTS, RESERVED: READ_RESULTS}.get(trial, [])
    if trial in (INSTALL, SETUP, SESSION, APP):
        finish = RESULTS if trial in (INSTALL, APP) else DESKTOP_RESULTS
        phases = PHASES
        if trial == SESSION:
            phases = ("install", OWNER, "installed", OWNER, "unchanged", "recover", OWNER, "restored")
        if trial == APP:
            phases = ("install", APP_OWNER, "installed", APP_OWNER, "unchanged", "recover", APP_OWNER, "restored")
        for removed in CLEAN:
            expected.extend([*phases, DISK, *finish[2:]])
            if trial == APP:
                expected.append(APP_UNCHANGED)
            expected.append(removed)
    steps = []
    for line in lines:
        match = STAGE.fullmatch(line)
        if match:
            require((trial, match[1]) in ((INSTALL, b"Core"), (APP, b"Core"),
                                             (SETUP, b"Desktop"), (SESSION, b"Desktop")),
                    "Wrong installation")
            steps.append(match[2].decode("ascii"))
        elif (line in RESULTS or line in INPUT_RESULTS or line in LINK_RESULTS or line in SERVICE_RESULTS or
              line in READ_RESULTS or line in (DISK, OWNER, APP_OWNER, APP_UNCHANGED) or line in CLEAN):
            steps.append(line)
        else:
            continue
        print(line.decode("ascii"), flush=True)
    require(steps == expected, "Incomplete Hyper-V result")


def selection(env):
    trial = host.context(env)
    require(trial in (MEDIA, INSTALL, DESKTOP, INPUT, SETUP, LINK, SESSION, SERVICES, RESERVED, APP) and "BLASTO_TRIAL" not in env,
            "Use a local Linux guest check")
    for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
        require(re.fullmatch("[1-9][0-9]{0,18}", env.get(k, "")), "Missing run identity")
    return {"trial": trial, "commit": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"],
            "attempt": env["GITHUB_RUN_ATTEMPT"]}


def copy(name, output):
    require(re.fullmatch("BlastoProbe-[0-9a-f]{32}", name), "Expected a temporary distribution")
    require(output.name in (ISO, DESKTOP_ISO, APP_ISO), "Unknown standard image")
    source = {ISO: "amd64/" + ISO, DESKTOP_ISO: "desktop-amd64/" + DESKTOP_ISO,
              APP_ISO: APP_ISO}[output.name]
    command = Path(os.environ["SystemRoot"]) / "System32" / "wsl.exe"
    args = [command, "--distribution", name, "--user", "builder", "--exec",
            "/usr/bin/env", "-i", "/bin/cat", "/home/builder/source/out/" + source]
    with output.open("xb") as stream:
        result = subprocess.run(args, cwd=Path(os.environ["LOCALAPPDATA"]),
                                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.PIPE,
                                env={k: v for k, v in os.environ.items() if k.upper() != "WSLENV"},
                                timeout=300)
    require(result.returncode == 0, "Could not copy the ISO to Windows")


def service_failure(stderr):
    """Return only a complete, known host marker. Never expose a path or a guest reply."""
    for line in reversed(stderr.split(b"\n")[:-1]):
        step = SERVICE_MARKERS.get(line.removesuffix(b"\r"))
        if step:
            return "Last service step " + step
    return "No service step received"


def power(directory, trial):
    env = dict(os.environ, BLASTO_LOCAL_FOLDER=directory.name)
    result = subprocess.run(["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(SCRIPT)],
                            capture_output=True, env=env, stdin=subprocess.DEVNULL, timeout=8400 if trial == SESSION else 6600)
    if result.returncode and trial in (INSTALL, SETUP, SESSION, APP):
        from hyperv_install import failure_hint
        print(failure_hint(result.stderr), flush=True)
    if result.returncode and trial == INPUT:
        from hyperv_input import failure_hint
        print(failure_hint(result.stderr), flush=True)
    if result.returncode and trial == LINK:
        from hyperv_link import failure_hint
        print(failure_hint(result.stdout, result.stderr), flush=True)
    if result.returncode and trial == SERVICES:
        print(service_failure(result.stderr), flush=True)
    try:
        replies(result.stdout.splitlines(), trial)
        require(result.returncode == 0, "Host process failed")
    except ValueError:
        if trial == RESERVED:
            from hyperv_reservation import failure_hint
            print(failure_hint(result.stderr), flush=True)
        raise


class Boot:
    def __init__(self, directory, run):
        self.directory = directory
        self.run = run
        self.profile = "desktop" if run["trial"] in (DESKTOP, INPUT, SETUP, SESSION) else "core"
        self.iso = directory / (DESKTOP_ISO if self.profile == "desktop" else ISO)
        self.apps = directory / APP_ISO if run["trial"] == APP else None
        self.note = directory / "checks.json"
        self.receipt = None

    def verify(self):
        require(self.receipt is not None, "Missing local build result")
        files = [self.iso.name, self.note.name]
        if self.apps is not None:
            files.append(self.apps.name)
        incoming(self.directory, files)
        require(self.note.stat().st_size <= 512 and self.note.read_bytes() == self.receipt,
                "The local run report changed")
        report = json.loads(self.receipt)
        if self.apps is not None:
            require(report.get("app_bytes") == self.apps.stat().st_size and
                    report.get("app_sha256") == digest(self.apps), "The Debian test DVD changed")
        check_iso(self.iso, self.profile)
        require(report["size"] == self.iso.stat().st_size and report["sha256"] == digest(self.iso),
                "The local ISO changed")

    def save(self, name, count, checksum):
        require(self.receipt is None, "Use a new directory")
        volume_size(count, self.profile)
        require(re.fullmatch("[a-f0-9]{64}", checksum), "Expected a SHA-256 digest")
        incoming(self.directory, [])
        copy(name, self.iso)
        extra = disc(name, self.apps) if self.apps is not None else {}
        data = json.dumps(dict(self.run, size=count, sha256=checksum, **extra)).encode("ascii")
        with self.note.open("xb") as stream:
            require(stream.write(data) == len(data), "Incomplete local report")
        self.receipt = data
        self.verify()
        print(f"Matched the Windows copy to the checked {self.profile.title()} build.", flush=True)

    def start(self):
        require(self.run == selection(os.environ) and not host.registered(),
                "Use the same job after removing its temporary distribution")
        require(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() ==
                self.run["commit"] and not subprocess.check_output(["git", "status", "--porcelain"]),
                "Expected the same clean checkout")
        self.verify()
        power(self.directory, self.run["trial"])
        self.verify()


@contextmanager
def workspace():
    run = selection(os.environ)
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(os.name == "nt" and re.fullmatch("[A-Za-z]:", root.drive) and root.is_dir(),
            "Expected a local Windows temporary directory")
    with tempfile.TemporaryDirectory(dir=root, prefix="blasto-local-") as folder:
        directory = Path(folder)
        require(directory.resolve() == directory and directory.parent == root and
                re.fullmatch("blasto-local-[a-z0-9_]{8}", directory.name), "Unexpected boot directory")
        yield Boot(directory, run)
    require(not directory.exists(), "Temporary Windows copy remains")
    print("Removed the temporary Windows copy.", flush=True)
