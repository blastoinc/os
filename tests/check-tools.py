#!/usr/bin/env python3
"""Run from the repo root after scripts/build-tools on Linux amd64."""
import itertools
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
            assert "linux-firmware" in native and args[1] != "blocked"
        if code == "[scanned]":
            assert args[0] == "present" and args[2:] == ("passed", "unknown")
            assert "unverified" in native and args[1] != "blocked"
    assert results == set("[firmware] [unavailable] [invalid] [absent] [switch] [untested] [failed] [conflict] [scanned] [offline]".split()), results
    print(f"{len(cases)} cross-architecture cases matched, {len(results)} outcomes")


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
    with tempfile.TemporaryDirectory() as folder:
        fixtures(pathlib.Path(folder))
