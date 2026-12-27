"""Offline package exercise for a disposable Core guest, sent over its serial console."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

VERSION = r"[0-9][0-9A-Za-z.+~-]{0,95}"
KEY = r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"
MOUNT = Path("/run/blasto-apt-test")


def require(value, message):
    if not value:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, text=True, stdin=subprocess.DEVNULL,
                                   stderr=subprocess.STDOUT, timeout=420).strip()


def sudo(*args):
    return run("sudo", "-n", *args)


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def newer(arch, old, new):
    require(arch in ("amd64", "arm64") and re.fullmatch(VERSION, old) and re.fullmatch(VERSION, new),
            "Unexpected tool versions or CPU")
    require(subprocess.run(["dpkg", "--compare-versions", new, "gt", old], timeout=10).returncode == 0,
            "Use a previous Core ISO and a strictly newer tools package")


def plan(log, arch, old, new):
    newer(arch, old, new)
    actions = [s for s in log.splitlines() if s.startswith(("Inst ", "Conf ", "Purg ", "Remv "))]
    suffix = rf" \({re.escape(new)} Blasto(?: OS)?:trixie \[{arch}\]\)"
    require(len(actions) == 2 and re.fullmatch(rf"Inst blasto-hw \[{re.escape(old)}\]" + suffix, actions[0])
            and re.fullmatch("Conf blasto-hw" + suffix, actions[1]), "Unexpected upgrade plan")


def checkpoint(log, version):
    found = re.findall(rf"^Blasto checkpoint ({KEY}) verified \(estimate [0-9]+ MiB\)$", log, re.M)
    require(len(found) == 1 and f"Setting up blasto-hw ({version})" in log,
            "Missing or ambiguous tool upgrade checkpoint")
    return found[0]


def contents(paths):
    records = {}
    for path in paths:
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        require(path.is_relative_to("/usr") and ".." not in path.parts and info.st_uid == info.st_gid == 0,
                "Unexpected package path or ownership")
        if stat.S_ISLNK(info.st_mode):
            records[str(path)] = ["link", os.readlink(path)]
        else:
            require(stat.S_ISREG(info.st_mode), "Expected an ordinary tool file")
            records[str(path)] = ["file", stat.S_IMODE(info.st_mode), sha(path)]
    return fingerprint(records)


def fingerprint(records):
    require("/usr/bin/blasto-status" in records, "Missing tools")
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()


def state(arch):
    require(not run("dpkg", "--audit") and not run("dpkg", "--verify", "blasto-hw"),
            "Unclean package state")
    fields = run("dpkg-query", "-W", "-f=${Status} ${Architecture} ${Version}", "blasto-hw")
    require(re.fullmatch(rf"install ok installed {arch} {VERSION}", fields), "Unexpected installed tools")
    files = run("dpkg-query", "-L", "blasto-hw").splitlines()
    return [fields.split()[-1], sha(Path("/var/lib/dpkg/status")), contents(map(Path, files))]


def apt(directory, key):
    # No source, trust or APT cache settings are installed on the system.
    empty, lists, archives = (directory / name for name in ("empty", "lists", "archives"))
    sudo("mkdir", "-m", "0755", directory, empty, lists, archives)
    config = directory / "fixture.sources"
    source = (f"Types: deb\nURIs: file:{MOUNT}/test-channel/repository\nSuites: trixie\n"
              f"Components: main\nSigned-By: {key}\n")
    subprocess.run(["sudo", "-n", "tee", config], input=source, text=True, stdout=subprocess.DEVNULL,
                   timeout=10, check=True)
    sudo("chmod", "0644", config)
    command = ["sudo", "-n", "env", "LC_ALL=C", "DEBIAN_FRONTEND=noninteractive", "apt-get"]
    for setting in (f"Dir::Etc::sourcelist={config}", f"Dir::Etc::sourceparts={empty}",
                    f"Dir::State::lists={lists}", f"Dir::Cache::archives={archives}",
                    "Dir::Cache::pkgcache=", "Dir::Cache::srcpkgcache=", "Acquire::Languages=none",
                    "APT::Update::Error-Mode=any", "APT::Get::AllowUnauthenticated=false", "Dpkg::Use-Pty=0"):
        command.extend(["-o", setting])
    return command


def transaction(arch, new, package, certificate, release, before):
    key, repo = MOUNT / "test-channel/test.gpg", MOUNT / "test-channel/repository"
    archive = repo / f"pool/main/b/blasto-hw/blasto-hw_{new}_{arch}.deb"
    require(sha(key) == certificate and sha(repo / "dists/trixie/InRelease") == release
            and sha(archive) == package, "Unexpected channel contents")
    ring = Path("/usr/share/keyrings/debian-archive-keyring.pgp")
    if not ring.is_file():
        ring = ring.with_suffix(".gpg")
    require(ring.is_file(), "Missing Debian keyring")
    wrong = apt(Path("/run/blasto-check-debian"), ring)
    result = subprocess.run([*wrong, "update"], text=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    require(result.returncode and "InRelease" in result.stdout and
            any(s in result.stdout for s in ("Missing key", "NO_PUBKEY", "no public key"))
            and state(arch) == before, "Expected refusal without the test publisher")
    print("BLASTO_TOOLS_REFUSED", flush=True)
    client = apt(Path("/run/blasto-check-test"), key)
    log = run(*client, "update")
    require("InRelease" in log and "trixie" in log and "W: " not in log and "E: " not in log,
            "APT did not verify the signed test channel")
    options = ["--only-upgrade", "--no-remove", "--no-install-recommends", "install", "blasto-hw=" + new]
    plan(run(*client, "-s", *options), arch, before[0], new)
    require(state(arch) == before, "The simulated upgrade changed the system")
    return checkpoint(run(*client, "-y", *options), new)


def guest(phase, arch, new, image, package, certificate, release, expected):
    require(os.getuid() == os.geteuid() != 0 and run("id", "-un") == "blasto" and
            run("systemd-detect-virt", "--vm") == "qemu" and run("ls", "/sys/class/net") == "lo"
            and run("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/") == "btrfs /@root" and
            run("lsblk", "-dno", "SERIAL", "/dev/vda") == "BLASTO-TARGET"
            and not Path("/usr/bin/startlxqt").exists(), "Expected an isolated Core test guest")
    require(arch in ("amd64", "arm64") and run("dpkg", "--print-architecture") == arch
            and phase in ("installed", "unchanged", "restored"), "Unexpected tool test phase or CPU")
    marker = Path("/var/tmp/blasto-after-snapshot")
    saved = Path.home() / "tool-versions.json"
    require(not MOUNT.exists() and (Path.home() / "after-snapshot").read_text() == "survived",
            "Missing owner data or stale mount")
    if phase != "installed":
        previous, current = json.loads(saved.read_text())
        restored = phase == "restored"
        require(not Path("/sys/class/block/vdb").exists() and marker.exists() != restored
                and state(arch) == (previous if restored else current),
                "Unexpected tools, package database, root marker or update disk")
        print("BLASTO_TOOLS_OK", phase, flush=True)
        return
    require(not marker.exists() and not saved.exists(), "Use a fresh installation")
    before = state(arch)
    newer(arch, before[0], new)
    require(run("lsblk", "-dno", "SERIAL", "/dev/vdb") == "BLASTO-UPDATE"
            and run("lsblk", "-dno", "LABEL", "/dev/vdb") == "BLASTO_APT"
            and Path("/sys/class/block/vdb/ro").read_text().strip() == "1"
            and sudo("sha256sum", "/dev/vdb").split()[0] == image, "Unexpected update medium")
    sudo("mkdir", "-m", "0755", MOUNT)
    sudo("mount", "-t", "iso9660", "-o", "ro,nosuid,nodev,noexec", "/dev/vdb", MOUNT)
    try:
        key = transaction(arch, new, package, certificate, release, before)
    finally:
        sudo("umount", MOUNT)
    after = state(arch)
    require(after[0] == new and after[1] != before[1] and after[2] == expected,
            "The installed state differs from the new build")
    with saved.open("x") as output:
        json.dump([before, after], output)
    with marker.open("x") as output:
        output.write("changed")
    print("BLASTO_TOOLS_UPGRADED", before[0], key, flush=True)


if __name__ == "__main__":
    os.environ["LC_ALL"] = "C"
    guest(*sys.argv[1:])
