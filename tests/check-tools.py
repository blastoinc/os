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
        ("present", "absent", "unknown", "radio"),
        ("open", "blocked", "unknown", "disabled"),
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
        if args[0] == "radio":
            if args[2:] != ("untested", "unknown"):
                assert code == "[conflict]"
            else:
                assert code == {"disabled": "[disabled]", "blocked": "[switch]"}.get(args[1], "[absent]")
                assert "No Wi-Fi interface" in native
        elif args[1] == "disabled":
            expected = "[disabled]" if args[0] == "present" and args[2] != "passed" and args[3] == "unknown" else "[conflict]"
            assert code == expected, args
        if code == "[disabled]":
            assert args[1] == "disabled" and "software" in native and "hardware" not in native
        if code == "[offline]":
            assert args[0] == "absent" and args[3] == "verified-usb"
            assert "Debian firmware" in native and args[1] != "blocked"
        if code == "[scanned]":
            assert args[0] == "present" and args[2:] == ("passed", "unknown")
            assert "unverified" in native and args[1] != "blocked"
    assert results == set("[firmware] [unavailable] [invalid] [absent] [switch] [untested] [failed] [conflict] [scanned] [offline] [disabled]".split()), results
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
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            run("dpkg-deb", "--extract", package, root)
            assert (root / "usr/bin/blasto-hw").read_bytes() == pathlib.Path("scripts/blasto-hw").read_bytes()
            assert (root / "usr/lib/blasto/adviser").read_bytes() == (OUT / f"adviser-{arch}").read_bytes()
            assert (root / "usr/bin/blasto-firmware").read_bytes() == pathlib.Path("scripts/blasto-firmware").read_bytes()
            assert (root / "usr/lib/blasto/firmware-action").read_bytes() == (OUT / f"firmware-action-{arch}").read_bytes()
            # The package hook refuses a missing or invalid Installed-Size.
            seen = set()
            kib = 1
            for item in root.rglob("*"):
                stat = item.lstat()
                key = (stat.st_dev, stat.st_ino)
                if key not in seen:
                    seen.add(key)
                    kib += (stat.st_size + 1023) // 1024 if item.is_symlink() or item.is_file() else 1
            assert int(run("dpkg-deb", "-f", package, "Installed-Size")) == kib
        contents = run("dpkg-deb", "-c", package)
        assert "plan-fixture" not in contents
        assert "/usr/bin/blasto-vm-host" in contents and "/usr/lib/blasto/virtualization" in contents
        assert "blasto-plan -> ../lib/blasto/install" in contents
        assert "/copyright" in contents and "/NOTICE" in contents
        assert "/rust/COPYRIGHT-library.html" in contents and "/rust/licenses/MIT.txt" in contents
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


def vm_hosts(root):
    # Redirect only the unpacked reporter to fixtures. Never use the host
    # hypervisor, require group changes or start a guest to test the probe.
    run("dpkg-deb", "-x", OUT / "blasto-hw-amd64.deb", root)
    reporter = root / "usr/bin/blasto-vm-host"
    device = root / "kvm"
    reporter.write_text(reporter.read_text().replace("/usr/", f"{root}/usr/").replace(
        "/dev/kvm", str(device)))
    expected = (root / "usr/lib/blasto/virtualization").read_bytes()
    assert expected == (OUT / "virtualization-amd64").read_bytes()
    env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"])

    def command(path, code):
        path.write_text("#!/bin/sh\n" + code + "\n")
        path.chmod(0o755)

    command(root / "uname", "echo x86_64")
    command(root / "systemd-detect-virt", "echo none; exit 1")
    result = run(reporter, env=env)
    assert "[emulator]" in result and "virsh missing" in result and "virt-manager missing" in result
    for name in ("qemu-system-x86_64", "qemu-system-aarch64", "virsh", "virt-manager"):
        command(root / "usr/bin" / name, 'touch "' + str(root / "unexpected") + '"')
    assert "[device]" in run(reporter, env=env)
    command(root / "systemd-detect-virt", "echo qemu")
    text = run(reporter, env=env)
    assert "[nested]" in text and "virsh present" in text and "virt-manager present" in text
    assert "[cross]" in run(reporter, "arm64", env=env)
    command(root / "uname", "echo aarch64")
    assert "[nested]" in run(reporter, "arm64", env=env)
    command(root / "systemd-detect-virt", "exit 127")
    assert "[unknown]" in run(reporter, env=env)
    device.touch()
    assert "[unknown]" in run(reporter, env=env)
    device.unlink()
    device.symlink_to("/dev/null")
    assert "[unknown]" in run(reporter, env=env)
    for args in [("",), ("mips",), ("amd64", "arm64")]:
        result = subprocess.run([reporter, *args], env=env, text=True, capture_output=True, timeout=10)
        assert result.returncode == 2 and not result.stdout and "Usage:" in result.stderr
    assert not (root / "unexpected").exists()
    print("11 read-only VM hosting observations and input checks passed")


def probe(root):
    env = dict(os.environ, BLASTO_SYSFS=str(root), BLASTO_ADVISER=str(OUT / "adviser-amd64"))
    lines = run("scripts/blasto-hw", env=env).splitlines()
    assert all("private" not in line for line in lines)
    return [line.split()[0] for line in lines]


def platform_switches(root):
    # A platform switch may be visible before the interface appears.
    net = root / "class/net"
    switch = root / "class/rfkill/rfkill2"
    switch.mkdir(parents=True)
    (switch / "type").write_text("wlan\n")
    (switch / "name").write_text("private laptop model\n")
    (switch / "hard").write_text("1\n")
    (switch / "soft").write_text("1\n")
    assert probe(root) == ["[unavailable]"]
    (net / "lo").mkdir(parents=True)
    assert probe(root) == ["[switch]"]
    for hard, soft, expected in (
        ("1", "0", "[switch]"), ("1", "?", "[switch]"), ("0", "1", "[disabled]"),
        ("0", "0", "[absent]"), ("?", "1", "[absent]"), ("1/0", "0", "[absent]"),
        ("0", "0/1", "[absent]"), ("0", "yes", "[absent]"), ("0", "1\n0", "[absent]"),
    ):
        (switch / "hard").write_text(hard + "\n")
        (switch / "soft").write_text(soft + "\n")
        assert probe(root) == [expected], (hard, soft)
    (switch / "hard").unlink()
    (switch / "soft").write_text("1\n")
    assert probe(root) == ["[absent]"]
    (switch / "hard").write_text("1\n")
    (switch / "soft").unlink()
    assert probe(root) == ["[switch]"]
    (switch / "type").write_text("bluetooth\n")
    assert probe(root) == ["[absent]"]
    other = root / "class/rfkill/rfkill9"
    other.mkdir()
    (other / "type").write_text("wlan\n")
    (other / "soft").write_text("1\n")
    (other / "hard").write_text("0\n")
    assert probe(root) == ["[disabled]"]
    (switch / "type").unlink()
    assert probe(root) == ["[absent]"]
    (switch / "type").write_text("wlan\n")
    assert probe(root) == ["[absent]"]
    (switch / "type").write_text("wwan\n")
    (net / "private1/wireless").mkdir(parents=True)
    assert probe(root) == ["[untested]"]
    local = net / "private1/phy80211/rfkill2"
    local.mkdir(parents=True)
    (local / "hard").write_text("1/0\n")
    (local / "soft").write_text("0/1\n")
    assert probe(root) == ["[untested]"]
    (local / "hard").write_text("1\n")
    assert probe(root) == ["[switch]"]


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
    (radio / "soft").write_text("1\n")
    assert probe(root) == ["[disabled]"]
    (radio / "hard").write_text("1\n")
    assert probe(root) == ["[switch]"]
    (net / "private1/wireless").mkdir(parents=True)
    assert probe(root) == ["[switch]", "[untested]"]
    # A later open switch cannot hide a software block. Any hardware block wins.
    (radio / "hard").write_text("0\n")
    other = radio.parent / "rfkill9"
    other.mkdir()
    (other / "hard").write_text("0\n")
    (other / "soft").write_text("0\n")
    assert probe(root) == ["[disabled]", "[untested]"]
    (other / "hard").write_text("1\n")
    assert probe(root) == ["[switch]", "[untested]"]
    (other / "hard").unlink()
    (radio / "hard").unlink()
    assert probe(root) == ["[disabled]", "[untested]"]
    (radio / "soft").write_text("invalid\n")
    assert probe(root) == ["[untested]", "[untested]"]
    # Each PHY gets its own result, even when the first has incomplete data.
    second = net / "private1/phy80211/rfkill2"
    second.mkdir(parents=True)
    (second / "soft").write_text("1\n")
    assert probe(root) == ["[untested]", "[disabled]"]
    (radio / "soft").write_text("0\n")
    (radio / "hard").write_text("1\n")
    assert probe(root) == ["[switch]", "[disabled]"]
    print("12 sysfs fixtures passed")


if __name__ == "__main__":
    compare()
    budgets()
    recovery()
    packages()
    install_plans()
    with tempfile.TemporaryDirectory() as folder:
        fixtures(pathlib.Path(folder))
        platform_switches(pathlib.Path(folder) / "switches")
        disk_states(pathlib.Path(folder) / "block")
        status_reports(pathlib.Path(folder))
        vm_hosts(pathlib.Path(folder) / "hosting")
