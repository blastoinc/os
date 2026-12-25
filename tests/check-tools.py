#!/usr/bin/env python3
"""Run from the repo root after scripts/build-tools on Linux amd64."""
import itertools
import json
import os
import pathlib
import subprocess
import tempfile

OUT = pathlib.Path("out").resolve()
ARM = ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]


def run(*cmd, **kwargs):
    return subprocess.check_output(cmd, text=True, timeout=10, **kwargs)


def compare():
    domains = [
        ("present", "absent", "unknown"),
        ("open", "blocked", "unknown"),
        ("passed", "failed", "untested"),
        ("verified-usb", "missing", "unknown"),
    ]
    cases = list(itertools.product(*domains))
    for i in range(4):
        args = ["present", "open", "passed", "unknown"]
        args[i] = "invalid"
        cases.append(tuple(args))
    results = set()
    for args in cases:
        native = run(OUT / "adviser-amd64", *args)
        arm = run(*ARM, OUT / "adviser-arm64", *args)
        assert native == arm, (args, native, arm)
        code = native.split()[0]
        results.add(code)
        if "invalid" in args:
            assert code == "[invalid]"
        if code == "[offline]":
            assert args[0] == "absent" and args[3] == "verified-usb"
            assert "Debian firmware" in native and args[1] != "blocked"
        if code == "[scanned]":
            assert args[0] == "present" and args[2:] == ("passed", "unknown")
            assert "unverified" in native and args[1] != "blocked"
    assert results == set("[firmware] [unavailable] [invalid] [absent] [switch] [untested] [failed] [conflict] [scanned] [offline]".split()), results
    print(f"{len(cases)} cross-architecture cases matched, {len(results)} outcomes")


def budgets():
    cases = [
        ("core", 1048576, 786432, 3145728, "within target"),
        ("core", 1048576, 786431, 3145728, "memory above target"),
        ("desktop", 1048576, 262144, 6291457, "disk above target"),
        ("desktop", 1048576, 262143, 6291457, "memory and disk above target"),
        ("core", 1, 2, 3, "invalid sample"),
        ("other", 9, 5, 1, "unknown profile"),
        ("live", 100, 60, 1, "live session, installed disk use unavailable"),
        ("core", 4294967296, 4294967295, 1, "within target"),
    ]
    for profile, total, available, disk, result in cases:
        args = (profile, str(total), str(available), str(disk))
        native = run(OUT / "budget-amd64", *args)
        arm = run(*ARM, OUT / "budget-arm64", *args)
        assert native == arm and native.endswith("| " + result + "\n"), (args, native, arm)
        if total >= available:
            assert f"Memory {total - available} KiB" in native
    print(f"{len(cases)} resource samples matched across architectures")


def recovery():
    for cmd in [[OUT / "recovery-amd64"], [*ARM, OUT / "recovery-arm64"]]:
        report = run(*cmd)
        assert report.startswith("Blasto OS | Recovery check")
        assert "Available | / " in report or "Free space unknown" in report
        assert any(word in report for word in ("unverified", "recovery media", "boot layout", "unavailable"))
    print("Recovery report ran on both architectures")


def packages():
    for arch in ["amd64", "arm64"]:
        package = OUT / f"blasto-hw-{arch}.deb"
        assert run("dpkg-deb", "-f", package, "Architecture").strip() == arch
        contents = run("dpkg-deb", "-c", package)
        assert "plan-fixture" not in contents
        assert "blasto-plan -> ../lib/blasto/install" in contents
        assert "/copyright" in contents and "/NOTICE" in contents
    print("Both guest packages contain the preview and notices without test fixtures")


def install_plans():
    for profile, target, expected in [
        ("core", "missing-blasto-disk", "Cannot verify"),
        ("desktop", "../etc", "Cannot verify"),
        ("cancel", "vda", "Cancelled."),
        ("server", "no-disk", "Choose core"),
    ]:
        x86 = run(OUT / "install-amd64", profile, target)
        arm = run(*ARM, OUT / "install-arm64", profile, target)
        assert x86 == arm and expected in x86
    print("4 read-only installation cases matched across architectures")


def disk_states(root):
    # A real sysfs directory contains both files (e.g. uevent) and subdirectories.
    checks = []
    for name, state in [
        ("vda", "unverified"), ("vdb", "readonly"), ("vdc", "partitioned"),
        ("vdd", "busy"), ("vde", "unknown"),
    ]:
        disk = root / name
        (disk / "holders").mkdir(parents=True)
        (disk / "uevent").write_text("DEVTYPE=disk\n")
        if state != "unknown":
            (disk / "ro").write_text("1\n" if state == "readonly" else "0\n")
        if state == "partitioned":
            (disk / "vdc1").mkdir()
            (disk / "vdc1/partition").write_text("1\n")
        if state == "busy":
            (disk / "holders/dm-0").mkdir()
        checks.append(f'test(diskStateAt({json.dumps(str(root))}, "{name}") === "{state}");')
    # Blasto 0.7.0 does not combine --extra-tests with module imports.
    source = root / "install.blasto"
    (root / "plan.blasto").write_bytes(pathlib.Path("src/plan.blasto").read_bytes())
    source.write_text(pathlib.Path("src/install.blasto").read_text() + "\n".join(checks) + "\n")
    run("blasto", "test", source)
    print(f"{len(checks)} Blasto disk fixtures passed")


def status_reports(root):
    df = root / "df"
    env = dict(os.environ, BLASTO_BUDGET=str(OUT / "budget-amd64"),
               PATH=str(root) + os.pathsep + os.environ["PATH"])
    for rows, code, expected in [
        ("/ 1024\n/boot 144\n/boot/efi 32", 0, "Disk 1200 KiB"),
        ("/ 400\n/run/live/media 2048\n/run/live/base 8192", 0, "Temporary storage 400 KiB"),
        ("/ 400\n/run/live/medium 2048", 0, "Temporary storage 400 KiB"),
        ("/ 400\n/run/live/medium-backup 2048", 0, "Disk 400 KiB"),
        ("/ 1024", 1, None), ("/boot 100", 0, None), ("/ bad", 0, None),
    ]:
        df.write_text(f"#!/bin/sh\necho '{rows}'\nexit {code}\n")
        df.chmod(0o755)
        result = subprocess.run(["scripts/blasto-status"], env=env, capture_output=True,
                                text=True, timeout=10)
        if expected:
            assert result.returncode == 0 and expected in result.stdout, result
            if "Temporary" in expected:
                assert "within target" not in result.stdout
        else:
            assert result.returncode != 0 and "within target" not in result.stdout
    print("7 status fixtures passed")


def probe(root):
    env = dict(os.environ, BLASTO_SYSFS=str(root), BLASTO_ADVISER=str(OUT / "adviser-amd64"))
    lines = run("scripts/blasto-hw", env=env).splitlines()
    assert all("private" not in line for line in lines)
    return [line.split()[0] for line in lines]


def fixtures(root):
    net = root / "class/net"
    assert probe(root) == ["[unavailable]"]
    (net / "lo").mkdir(parents=True)
    (net / "eth0").mkdir()
    assert probe(root) == ["[absent]"]
    radio = net / "private0/phy80211/rfkill0"
    radio.mkdir(parents=True)
    (radio / "hard").write_text("0\n")
    assert probe(root) == ["[untested]"]
    (radio / "hard").write_text("1\n")
    assert probe(root) == ["[switch]"]
    (net / "private1/wireless").mkdir(parents=True)
    assert probe(root) == ["[switch]", "[untested]"]
    print("5 sysfs fixtures passed")


if __name__ == "__main__":
    compare()
    budgets()
    recovery()
    packages()
    install_plans()
    with tempfile.TemporaryDirectory() as folder:
        fixtures(pathlib.Path(folder))
        disk_states(pathlib.Path(folder) / "block")
        status_reports(pathlib.Path(folder))
