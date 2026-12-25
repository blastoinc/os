"""Offline, explicit desktop product choices. No account or service credentials."""
from dataclasses import dataclass, field
from itertools import groupby
import os
import re
from pathlib import Path
import subprocess
import tempfile

from checkpoints import require
import engine_setup
import home_setup
from stack import (POLICY, PRODUCTS, TRIAL_PAGES, Package, checksum, control,
                   decide, packages, regular, write_links)
from target import LIVE, MIB

BASE = LIVE / "base"
LIBRARIES = {"libnotify4", "libnss3"}
ESTIMATOR = "/usr/lib/blasto-live/installed/usr/lib/blasto/transaction"
TRIAL = "https://blasto.dev/trial/"


@dataclass(frozen=True)
class Plan:
    apps: dict
    links: dict
    trial: bool
    files: dict = field(default_factory=dict)
    steps: tuple = ()
    docker: bool = False
    system_mib: int = 0


def catalogue(profile, arch, *, verified_download=None):
    # Never look for products or publisher keys on installation media.
    # A command from the live UI cannot supply a package path.
    if profile != "desktop" or verified_download is None:
        return {}, ""
    try:
        inventory = packages(verified_download, arch)
    except (ValueError, OSError, subprocess.SubprocessError):
        # The base system must remain installable offline. Never treat
        # verification failure as permission to fetch a package elsewhere.
        return {}, "The product download failed verification. Only links are available."
    return inventory, ""


def choices(profile, inventory):
    if profile != "desktop":
        return {}
    return {name: {"label": label, "trial": name in TRIAL_PAGES,
                   "version": inventory[name].version if name in inventory else None}
            for name, label in PRODUCTS.items()}


def select(actions, trial, profile, arch, inventory, policy):
    require(type(trial) is bool and (not trial or profile == "desktop"),
            "The trial signup link requires Desktop.")
    apps, links = decide(actions, profile, arch, inventory, policy)
    return Plan(apps, links, trial)


def dependencies(apps, arch, base, runtime):
    """Only add selected dependencies absent from the immutable base."""
    needed = set()
    for app in apps.values():
        requirements = ",".join(control(app.file, field) for field in ("Pre-Depends", "Depends"))
        for dep in requirements.split(","):
            name = re.split(r"[\s:(]", dep.strip(), maxsplit=1)[0]
            if name in LIBRARIES:
                needed.add(name)
    for name in list(needed):
        state = subprocess.run(["dpkg-query", f"--admindir={base}/var/lib/dpkg", "-W",
                                "-f=${db:Status-Status}", name], capture_output=True,
                               text=True, timeout=15)
        if state.returncode == 0 and state.stdout == "installed":
            needed.remove(name)
    if not needed:
        return {}
    require(runtime is not None, "Missing runtime library download")
    index = regular(runtime / "SHA256SUMS")
    require(index.stat().st_size < 4096, "Invalid library inventory")
    found = {}
    for row in index.read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-z0-9]+)_[a-zA-Z0-9.+~-]+_(arm64|amd64)\.deb", row)
        require(match, "Invalid library record")
        digest, name, cpu = match.groups()
        require(name in LIBRARIES and cpu == arch and name not in found, "Unexpected runtime library")
        file = regular(runtime / row.split("  ")[1])
        require(checksum(file) == digest and control(file, "Package") == name
                and control(file, "Architecture") == arch, "Changed runtime library")
        kib = int(control(file, "Installed-Size"))
        require(0 < kib <= 4294967295, "Invalid library size")
        found[name] = Package(file, arch, digest, control(file, "Version"), kib)
    require(needed <= found.keys(), "Missing runtime library")
    return {name: item for name, item in found.items() if name in needed}


def simulate(files, arch, base):
    """Ask APT about the immutable target package set without any online sources."""
    wanted = set(files)
    with tempfile.TemporaryDirectory() as work:
        empty = Path(work)
        (empty / "empty.list").touch()
        args = ["apt-get", "--simulate", "--no-download", "--no-remove", "--no-install-recommends",
                "-o", f"APT::Architecture={arch}", "-o", f"Dir::Etc::sourcelist={empty}/empty.list",
                "-o", f"Dir::Etc::sourceparts={empty}", "-o", f"Dir::State::lists={empty}",
                "-o", f"Dir::State::status={base}/var/lib/dpkg/status",
                "-o", "Dir::Cache::pkgcache=", "-o", "Dir::Cache::srcpkgcache=",
                "install", *(app.file for app in files.values())]
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"), timeout=120)

    require(result.returncode == 0,
            "These packages cannot be installed together offline. Check dependencies or change the selection.")
    return operations(result.stdout, wanted, arch)


def operations(output, wanted, arch):
    """Keep APT's early configuration steps, including Pre-Depends barriers."""
    unpacked, configured, steps = set(), set(), []
    for line in output.splitlines():
        row = line.split()
        if not row or row[0] not in ("Inst", "Conf", "Remv", "Purg"):
            continue
        require(row[0] in ("Inst", "Conf") and len(row) >= 2,
                "Unexpected package operation.")
        name, sep, cpu = row[1].partition(":")
        require(name in wanted and (not sep or cpu == arch), "Unexpected package in the offline plan.")
        if row[0] == "Inst":
            require(name not in unpacked, "Duplicate package unpack.")
            unpacked.add(name)
        else:
            require(name in unpacked and name not in configured, "Unexpected package configuration.")
            configured.add(name)
        steps.append((row[0], name))
    require(wanted and unpacked == configured == wanted, "Incomplete offline package plan.")
    return tuple(steps)


def batches(plan):
    for action, items in groupby(plan.steps, key=lambda step: step[0]):
        names = [name for _, name in items]
        if action == "Inst":
            yield ["--unpack", *(plan.files[name].file for name in names)]
        else:
            require(action == "Conf", "Unexpected package operation.")
            yield ["--configure", *names]


def prepare(actions, trial, disk, arch, inventory, *, policy=(POLICY,), estimator=(ESTIMATOR,),
            docker=False, login="review", runtime=None, encrypted=False):
    plan = select(actions, trial, disk.profile, arch, inventory, policy)
    require(type(docker) is bool, "Invalid Docker choice.")
    require(type(encrypted) is bool and (not encrypted or login in ("owner", "review")),
            "Encrypted home requires a password-protected owner.")
    if not plan.apps and not docker and not encrypted:
        return plan
    files = dependencies(plan.apps, arch, BASE, runtime)
    files.update({name + "-desktop": item for name, item in plan.apps.items()})
    if docker:
        files.update(engine_setup.packages(arch, login))
    system_mib = 0
    if encrypted:
        storage = home_setup.packages(arch)
        system_mib = home_setup.select(disk.size, len(storage)).system_mib
        files.update(storage)
    stats = os.statvfs(BASE)
    used = (stats.f_blocks - stats.f_bfree) * stats.f_frsize
    installed = sum(p.kib for p in files.values())
    archives = sum((p.file.stat().st_size + 1023) // 1024 for p in files.values())
    estimate = int(subprocess.check_output([*estimator, str(len(files)), str(installed), str(archives)],
                                            timeout=15))
    # Leave room for EFI, filesystem overhead and a later system checkpoint.
    usable = system_mib * MIB if encrypted else disk.size - 128 * MIB
    require(estimate > 0 and used + (estimate + 1024) * MIB <= usable,
            "Use a larger disk or select fewer packages.")
    return Plan(plan.apps, plan.links, plan.trial, files, simulate(files, arch, BASE), docker, system_mib)


def apply(root, plan, progress):
    """Install authenticated packages into the new root before the first checkpoint."""
    if plan.apps or plan.docker or plan.system_mib:
        expected = {name + "-desktop" for name in plan.apps}
        labels = [PRODUCTS[name] for name in plan.apps]
        if plan.docker:
            expected.update(engine_setup.NAMES)
            labels.append("Docker Engine, Compose and Buildx")
        if plan.system_mib:
            expected.update(home_setup.NAMES)
            labels.append("encrypted home support")
        require(plan.steps and set(plan.files) - LIBRARIES == expected,
                "The package plan has not passed dependency checks.")
        progress("Installing " + ", ".join(labels))
        # Only trusted publishers can supply maintainer scripts. Isolate their
        # networking, give them no UI input and never start services in setup.
        policy = root / "usr/sbin/policy-rc.d"
        require(not policy.exists() and not policy.is_symlink(), "Existing service policy on target.")
        with policy.open("x") as stream:
            stream.write("#!/bin/sh\nexit 101\n")
        policy.chmod(0o755)
        try:
            # An isolated procfs lets standard maintainer scripts observe the
            # guest kernel without binding the live system's processes or devices.
            args = ["unshare", "--net", "--pid", "--fork", "--kill-child",
                    f"--mount-proc={root}/proc", "--", "dpkg", f"--root={root}"]
            for batch in batches(plan):
                subprocess.run([*args, *batch], env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
                               check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=900)
        finally:
            policy.unlink()
        for name, item in plan.files.items():
            status = subprocess.check_output(
                ["dpkg-query", f"--admindir={root}/var/lib/dpkg", "-W",
                 "-f=${Status} ${Version} ${Architecture}", name], text=True)
            require(status == f"install ok installed {item.version} {item.arch}", "Incomplete app install.")
    if plan.docker:
        engine_setup.finish(root)
    write_links(root, plan.links)
    if plan.trial:
        write_links(root, {"trial": TRIAL})
