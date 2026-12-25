"""Offline, explicit desktop product choices. No account or service credentials."""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import tempfile

from checkpoints import require
from stack import PRODUCTS, TRIAL_PAGES, decide, packages, write_links
from target import LIVE, MIB

BUNDLE = LIVE / "media/blasto/apps"
BASE = LIVE / "base"
ESTIMATOR = "/usr/lib/blasto-live/installed/usr/lib/blasto/transaction"
TRIAL = "https://blasto.dev/trial/"


@dataclass(frozen=True)
class Plan:
    apps: dict
    links: dict
    trial: bool


def catalogue(profile, arch):
    if profile != "desktop":
        return {}, ""
    try:
        inventory = packages(BUNDLE, arch)
    except (ValueError, OSError, subprocess.SubprocessError):
        # The base system must remain installable offline. Never treat
        # verification failure as permission to fetch a package elsewhere.
        return {}, "The app bundle failed verification. Only links are available."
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


def simulate(apps, arch, base):
    """Ask APT about the immutable target package set without any online sources."""
    wanted = {name + "-desktop" for name in apps}
    with tempfile.TemporaryDirectory() as work:
        empty = Path(work)
        (empty / "empty.list").touch()
        args = ["apt-get", "--simulate", "--no-download", "--no-remove", "--no-install-recommends",
                "-o", f"APT::Architecture={arch}", "-o", f"Dir::Etc::sourcelist={empty}/empty.list",
                "-o", f"Dir::Etc::sourceparts={empty}", "-o", f"Dir::State::lists={empty}",
                "-o", f"Dir::State::status={base}/var/lib/dpkg/status",
                "-o", "Dir::Cache::pkgcache=", "-o", "Dir::Cache::srcpkgcache=",
                "install", *(app.file for app in apps.values())]
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"), timeout=120)
    def actions(action):
        return [row.split()[1].split(":")[0] for row in result.stdout.splitlines()
                if row.startswith(action + " ")]
    order = actions("Inst")
    require(result.returncode == 0 and not actions("Remv") and len(order) == len(wanted)
            and set(order) == wanted == set(actions("Conf")),
            "These apps cannot be installed together offline. Check dependencies or skip the apps.")
    return order


def prepare(actions, trial, disk, arch, inventory):
    plan = select(actions, trial, disk.profile, arch, inventory, ("/usr/lib/blasto/app-choice",))
    if not plan.apps:
        return plan
    stats = os.statvfs(BASE)
    used = (stats.f_blocks - stats.f_bfree) * stats.f_frsize
    installed = sum(p.kib for p in plan.apps.values())
    archives = sum((p.file.stat().st_size + 1023) // 1024 for p in plan.apps.values())
    estimate = int(subprocess.check_output([ESTIMATOR, str(len(plan.apps)), str(installed), str(archives)],
                                            timeout=15))
    # Leave room for EFI, filesystem overhead and a later system checkpoint.
    require(estimate > 0 and used + (estimate + 128 + 1024) * MIB <= disk.size,
            "Use a larger disk or select fewer apps.")
    order = simulate(plan.apps, arch, BASE)
    names = [pkg.removesuffix("-desktop") for pkg in order]
    return Plan({name: plan.apps[name] for name in names}, plan.links, plan.trial)


def apply(root, plan, progress):
    """Install authenticated packages into the new root before the first checkpoint."""
    if plan.apps:
        progress("Installing " + ", ".join(PRODUCTS[name] for name in plan.apps))
        # Only trusted publishers can supply maintainer scripts. Isolate their
        # networking, give them no UI input and never start services in setup.
        policy = root / "usr/sbin/policy-rc.d"
        require(not policy.exists() and not policy.is_symlink(), "Existing service policy on target.")
        with policy.open("x") as stream:
            stream.write("#!/bin/sh\nexit 101\n")
        policy.chmod(0o755)
        try:
            args = ["unshare", "--net", "--", "dpkg", f"--root={root}", "--install",
                    *(item.file for item in plan.apps.values())]
            subprocess.run(args, env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
                           check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=900)
        finally:
            policy.unlink()
        for name, item in plan.apps.items():
            status = subprocess.check_output(
                ["dpkg-query", f"--admindir={root}/var/lib/dpkg", "-W",
                 "-f=${Status} ${Version} ${Architecture}", name + "-desktop"], text=True)
            require(status == f"install ok installed {item.version} {item.arch}", "Incomplete app install.")
    write_links(root, plan.links)
    if plan.trial:
        write_links(root, {"trial": TRIAL})
