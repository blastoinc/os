"""Opt-in upgrade of a single Debian utility in a new, disposable Core VM."""
import base64
import gzip
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

KEY = r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"
VERSION = r"[0-9][0-9A-Za-z.+:~-]*"
PROGRAM = Path("/usr/sbin/iotop-c")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(profile, network, recover):
    require(profile == "core" and network == "internet" and recover,
            "Use a fresh Core test with --network-test internet --recover")


def check(console, phase, failure, folder):
    require(phase in ("installed", "restored"), "Unexpected test phase")
    payload = base64.encodebytes(gzip.compress(Path(__file__).read_bytes(), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTODEB' | gzip -d | python3 -I - " +
                 phase.encode() + failure + b"\n" + payload + b"BLASTODEB")
    if phase == "installed":
        match = console.wait(f"BLASTO_DEB_UPGRADED ({VERSION}) ({VERSION}) ({KEY})\\r?\\n".encode())
        old, new, key = match.groups()
        require(key != (folder / "checkpoint").read_bytes(), "Expected the pre-upgrade checkpoint")
        (folder / "update-checkpoint").write_bytes(key)
        print("Debian iotop-c upgraded", old.decode(), "to", new.decode(), flush=True)
    else:
        console.wait(b"BLASTO_DEB_RESTORED")
        print("Recovered the original Debian utility and package database", flush=True)


def candidate(plan, arch, old):
    actions = [line for line in plan.splitlines() if line.startswith(("Inst ", "Conf ", "Remv ", "Purg "))]
    require(len(actions) == 2 and arch in ("amd64", "arm64"), "Expected one package and no removals")
    previous = r" \[" + re.escape(old) + r"\]" if old else ""
    suffix = rf" \(({VERSION}) [^()]+ \[{arch}\]\)"
    install = re.fullmatch("Inst iotop-c" + previous + suffix, actions[0])
    configure = re.fullmatch("Conf iotop-c" + suffix, actions[1])
    require(install and configure and install[1] == configure[1], "Unexpected APT plan")
    target = install[1]
    require(("~bpo13+" in target) == bool(old), "Expected Trixie followed by Trixie backports")
    if old:
        require(subprocess.run(["dpkg", "--compare-versions", target, "gt", old]).returncode == 0,
                "Expected a newer version")
    return target


def checkpoint(log):
    keys = re.findall(rf"^Blasto checkpoint ({KEY}) verified \(estimate [0-9]+ MiB\)$", log, re.M)
    require(len(keys) == 1, "Missing or ambiguous APT checkpoint")
    return keys[0]


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=600).strip()


def state():
    require(not run("dpkg", "--audit") and not run("dpkg", "--verify", "iotop-c"), "Unclean package state")
    version = run("dpkg-query", "-W", "-f=${Version}", "iotop-c")
    require(re.fullmatch(VERSION, version), "Invalid package version")
    return (version, hashlib.sha256(PROGRAM.read_bytes()).hexdigest(),
            hashlib.sha256(Path("/var/lib/dpkg/status").read_bytes()).hexdigest())


def transaction(arch, old=None):
    suite = "trixie-backports" if old else "trixie"
    options = ["--no-install-recommends", "--no-remove", "-o", "Dpkg::Use-Pty=0",
               "-o", "Acquire::Retries=1", "-o", "APT::Get::AllowUnauthenticated=false"]
    if old:
        options.append("--only-upgrade")
    options += ["install", "iotop-c/" + suite]
    target = candidate(run("apt-get", "-s", *options), arch, old)
    # Pin the simulated version without changing the system release preference.
    options[-1] = "iotop-c=" + target
    result = run("sudo", "-n", "env", "LC_ALL=C", "DEBIAN_FRONTEND=noninteractive",
                 "apt-get", "-y", *options)
    key = checkpoint(result)
    record = state()
    require(record[0] == target, "APT installed a different version")
    return record, key


def guest(phase):
    os.environ["LC_ALL"] = "C"
    require(phase in ("installed", "restored") and run("id", "-un") == "blasto" and
            run("systemd-detect-virt", "--vm") == "qemu" and
            run("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/") == "btrfs /@root" and
            run("lsblk", "-dno", "SERIAL", "/dev/vda") == "BLASTO-TARGET" and
            not Path("/usr/bin/startlxqt").exists(), "Expected the Core owner test VM")
    saved = Path.home() / "debian-package.before"
    marker = Path("/var/tmp/blasto-after-snapshot")
    if phase == "restored":
        require(not marker.exists() and saved.read_text() == "\n".join(state()),
                "The restored package does not match the stable version")
        print("BLASTO_DEB_RESTORED", flush=True)
        return
    require(not PROGRAM.exists() and not saved.exists() and not marker.exists(), "Use a fresh test install")
    arch = run("dpkg", "--print-architecture")
    stable, first = transaction(arch)
    with saved.open("x") as stream:
        stream.write("\n".join(stable))
    upgraded, second = transaction(arch, stable[0])
    require(first != second and stable[1] != upgraded[1], "Missing upgrade or distinct checkpoint")
    with marker.open("x") as stream:
        stream.write("changed")
    print("BLASTO_DEB_UPGRADED", stable[0], upgraded[0], second, flush=True)


if __name__ == "__main__":
    guest(sys.argv[1])
