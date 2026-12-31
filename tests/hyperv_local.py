"""Probe a build on one clean Windows runner. Never exchange images between jobs."""
from contextlib import ExitStack
import gzip
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import uuid


# Debian 13.8, trixie-20261218. Both digests are in the amd64 OCI manifest/config.
REVISION = "487d9833dca11a746bb161bf9c7d7277a17c41b3"
URL = ("https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/"
       f"{REVISION}/trixie/oci/blobs/rootfs.tar.gz")
LAYER = (49503992, "b0a8c25fcc4a1bd6fb20746ceefa341604da76e8a8044eb166aa1ed4933a72c4")
TAR = (124405760, "bef60947315b401350e36cb1ee916c0cb8c611b9a897f1dd6fe5a89837400c52")
GUEST_PROFILES = {
    "core-live": "core",
    "core-install": "core",
    "desktop-live": "desktop",
    "desktop-input": "desktop",
    "desktop-install": "desktop",
    "core-link": "core",
    "desktop-session": "desktop",
    "core-services": "core",
    "core-reservation": "core",
    "core-app": "core",
    "core-import": "core",
}
STAGES = ("probe", "core", *GUEST_PROFILES)
PROBE = Path(__file__).with_name("hyperv_local_probe.py")
REPLIES = [b"ARM program passed.", b"QEMU monitor passed."]
PACKAGES = b"""set -eu
test "$(dpkg --print-architecture)" = amd64
test "$(cat /etc/debian_version)" = 13.8
export DEBIAN_FRONTEND=noninteractive
apt-get -q -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get -qy --no-install-recommends install python3 binutils-aarch64-linux-gnu qemu-user qemu-utils qemu-system-x86 ovmf seabios
test ! -e /home/probe
useradd --user-group --create-home --shell /bin/bash probe
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def context(env):
    expected = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "blastoinc/os",
                "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_JOB": "probe",
                "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main",
                "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows", "RUNNER_ARCH": "X64"}
    require(all(env.get(k) == v for k, v in expected.items()) and
            re.fullmatch("[a-f0-9]{40}", env.get("GITHUB_SHA", "")),
            "Use the manual Windows build probe on main")
    require(env.get("BLASTO_WINDOWS_CHECK") in STAGES, "Unknown Windows build check")
    return env["BLASTO_WINDOWS_CHECK"]


def match(data, pin):
    size, digest = pin
    require(len(data) == size and hashlib.sha256(data).hexdigest() == digest, "Unexpected Debian image")


def unpack(response, layer, tar):
    require(response.status == 200 and response.url == URL, "Unexpected Debian source")
    data = response.read(layer[0] + 1)
    match(data, layer)
    raw = gzip.decompress(data)
    match(raw, tar)
    return raw


def download(target):
    with urllib.request.urlopen(URL, timeout=90) as response:
        data = unpack(response, LAYER, TAR)
    with target.open("xb") as out:
        require(out.write(data) == len(data), "Incomplete Debian archive")
    match(target.read_bytes(), TAR)


def registered():
    """Inspect WSL registrations without starting an existing distribution."""
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Lxss"
    try:
        parent = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        return []
    entries = []
    with parent:
        for i in range(winreg.QueryInfoKey(parent)[0]):
            child = winreg.EnumKey(parent, i)
            with winreg.OpenKey(parent, child) as item:
                name = winreg.QueryValueEx(item, "DistributionName")[0]
                path = winreg.QueryValueEx(item, "BasePath")[0]
                try:
                    version, kind = winreg.QueryValueEx(item, "Version")
                except FileNotFoundError:
                    version = None
                else:
                    if kind != winreg.REG_DWORD:
                        version = None
                entries.append((name, Path(path.removeprefix("\\\\?\\")), version))
    return entries


def probe_diagnostics(stdout, stderr):
    """The probe can report fixed stage names, bounded numbers and categories."""
    for line in REPLIES:
        if line in stdout.splitlines():
            print("Completed", line.decode("ascii"))
    pattern = (rb"probe (assemble|link|arm|create|system|check) (exit|timeout|errno|response) "
               rb"-?[0-9]{1,3} (denied|unsupported|invalid|missing|memory|signal|assertion|other)")
    for line in stderr.splitlines()[:8]:
        if re.fullmatch(pattern, line):
            print("Failed", line.decode("ascii"))


def build_hint(stdout, stderr):
    """Summarize a failed build with fixed labels. Never use hints as proof."""
    progress = ((b"amd64 live started,", "live"), (b"amd64 offline passed in ", "export"),
                (b"amd64 offline started,", "offline"), (b"amd64 provision started,", "provision"),
                (b"Windows signing checks passed.", "inputs"), (b".blastospec | ", "checks"),
                (b"blasto-hw-arm64.deb", "tools"), (b"compiler.tar.gz: OK", "toolchain"))
    issues = ((b"no space left on device", "space"), (b"out of memory", "memory"),
              (b"permission denied", "permission"), (b"not implemented", "unsupported"),
              (b"not supported", "unsupported"), (b"certificate verify failed", "certificate"),
              (b"could not resolve", "network"), (b"curl: (", "download"),
              (b"no such file", "missing"), (b"not found", "missing"),
              (b"timed out", "timeout"), (b"timeoutexpired", "timeout"),
              (b"assertionerror", "assertion"))
    sample = stderr[-16384:].lower()
    stage = next((key for marker, key in progress if marker in stdout), "unknown")
    symptom = next((key for marker, key in issues if marker in sample), "unknown")
    return f"Build hint {stage} {symptom}"


def wsl(args, source=None, timeout=180):
    command = Path(os.environ["SystemRoot"]) / "System32" / "wsl.exe"
    result = subprocess.run([command, *args], input=source, capture_output=True, timeout=timeout,
                            cwd=Path(os.environ["LOCALAPPDATA"]),
                            env={k: v for k, v in os.environ.items() if k.upper() != "WSLENV"})
    if result.returncode:
        # Never relay terminal output or paths from a failed import to the workflow log.
        if args[-3:] == ["/usr/bin/python3", "-IB", "-"] and source == PROBE.read_bytes():
            probe_diagnostics(result.stdout, result.stderr)
        elif args[:1] == ["--distribution"] and args[2:4] == ["--user", "builder"]:
            print(build_hint(result.stdout, result.stderr))
        raise ValueError(f"WSL exited with status {result.returncode}")
    return result.stdout


def build_image(name, commit, profile):
    builder = runpy.run_path(str(Path(__file__).with_name("hyperv_local_builder.py")))
    return builder["build"](wsl, name, commit, profile)


def trial(folder, stage, commit, guest=None):
    require(stage in STAGES, "Select a supported stage")
    require((stage in GUEST_PROFILES) == (guest is not None), "Expected the selected guest check")
    require(not registered(), "Start with an empty hosted WSL account")
    name = "BlastoProbe-" + uuid.uuid4().hex
    archive = folder / "debian.tar"
    distro = folder / "temporary"
    require(not distro.exists() and not distro.is_symlink(), "Need an unused destination")
    print("Checking the pinned Debian 13.8 root archive.", flush=True)
    download(archive)
    distro.mkdir()
    owner = (name, distro)
    try:
        print("Importing a new WSL 2 distribution.", flush=True)
        wsl(["--import", name, str(distro), str(archive), "--version", "2"])
        require(registered() == [(*owner, 2)], "Expected our WSL 2 registration")
        linux = ["--exec", "/usr/bin/env", "-i"]
        env = ["PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C"]
        print("Installing the probe tools inside Debian.", flush=True)
        wsl(["--distribution", name, "--user", "root", *linux, *env, "/bin/sh", "-s"],
            PACKAGES, timeout=720)
        print("Running both checks without Linux root privileges.", flush=True)
        reply = wsl(["--distribution", name, "--user", "probe", *linux, "-C", "/home/probe",
                     *env, "HOME=/home/probe", "USER=probe", "/usr/bin/python3", "-IB", "-"],
                    PROBE.read_bytes(), timeout=300)
        require(reply.splitlines() == REPLIES, "Incomplete Linux probe")
        if stage != "probe":
            require(registered() == [(*owner, 2)], "Check the build account")
            profile = GUEST_PROFILES.get(stage, "core")
            receipt = build_image(name, commit, profile)
            if guest is not None:
                guest.save(name, *receipt)
    finally:
        current = registered()
        if current:
            require(len(current) == 1 and current[0][:2] == owner,
                    "Refusing to remove an unrecognized distribution")
            wsl(["--unregister", name])
        require(not registered(), "WSL registration remains")
        print("No registered test distribution remains.", flush=True)


def main():
    stage = context(os.environ)
    require(sys.platform == "win32" and len(sys.argv) == 1, "Use the Windows runner without arguments")
    # The Actions checkout volume can be ReFS. Use the runner's own local profile.
    root = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    require(root.drive.lower() == os.environ["SystemDrive"].lower(), "Expected a local profile")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    require(sha == os.environ["GITHUB_SHA"] and
            not subprocess.check_output(["git", "status", "--porcelain"]), "Need a clean checkout")
    with ExitStack() as cleanup:
        guest = None
        if stage in GUEST_PROFILES:
            name = "hyperv_import.py" if stage == "core-import" else "hyperv_local_live.py"
            driver = runpy.run_path(str(Path(__file__).with_name(name)))
            guest = cleanup.enter_context(driver["workspace"]())
        folder = Path(tempfile.mkdtemp(dir=root, prefix="blasto-probe-"))
        try:
            trial(folder, stage, sha, guest)
        finally:
            # Never remove a folder while a distribution could still depend on it.
            if not registered():
                shutil.rmtree(folder)
        require(not folder.exists(), "Temporary probe directory remains")
        if guest is not None:
            guest.start()
    print("Verified user emulation, QEMU control and WSL cleanup.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Windows build probe failed with {type(exc).__name__}") from None
