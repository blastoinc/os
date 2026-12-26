"""Capture the real VM launcher and CPU probe with synthetic processor records."""
import base64
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from unittest.mock import patch

import boot
import live_cpu

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "amd64": ("Nehalem-v1", "EPYC-v1"),
    "arm64": ("cortex-a53", "neoverse-n1"),
}


def launch(arch, case):
    small, large = MODELS[arch]
    foreign = MODELS["amd64" if arch == "arm64" else "arm64"][0]
    mode, extra = {
        0: ("live", [small]), 1: ("live", [large]), 2: ("live", []),
        3: ("live", [foreign]), 4: ("live", ["host"]), 5: ("live", [small + ",+extra"]),
        6: ("live", [""]), 7: ("live", [small, large]), 8: ("live-kvm", [large]),
        9: ("live-usb", [small]), 10: ("offline", [large]), 11: ("provision", [small]),
        36: ("live", ["devices-0123456789abcdef"]),
    }[case]
    profile = "desktop" if case in (1, 36) else "core"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("scripts/vm", "tests/live_cpu.py"):
            (root / name).parent.mkdir()
            shutil.copy2(ROOT / name, root / name)
        iso = root / "out" / (f"desktop-{arch}" if profile == "desktop" else arch) / f"blasto-{profile}-{arch}.iso"
        iso.parent.mkdir(parents=True)
        iso.write_bytes(b"example")
        if arch == "amd64":
            vm, variables = "qemu-system-x86_64", "OVMF/OVMF_VARS_4M.fd"
        else:
            vm, variables = "qemu-system-aarch64", "AAVMF/AAVMF_VARS.fd"
        (root / variables).parent.mkdir()
        (root / variables).touch()
        emulator = root / vm
        emulator.write_text("#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
        emulator.chmod(0o700)
        env = {"PATH": tmp + os.pathsep + os.environ["PATH"], "BLASTO_PROFILE": profile, "QEMU_SHARE": tmp}
        result = subprocess.run(["scripts/vm", arch, mode, *extra], cwd=root, env=env,
                                input="", capture_output=True, text=True, timeout=10)
        if result.returncode:
            if result.stdout or (iso.parent / "vm.lock").exists():
                raise RuntimeError("Invalid CPU choice reached the guest setup")
            return 0
        args = json.loads(result.stdout)
        if (args.count("-cpu") != 1 or args[args.index("-smp")+1] != "2"
                or args[args.index("-accel")+1] != "tcg,thread=single"
                or any(item in args for item in ("-netdev", "-nic", "-net"))
                or not any("readonly=on,media=cdrom" in item and item.endswith(iso.name) for item in args)
                or any("qcow2" in item for item in args)):
            raise RuntimeError("Unexpected CPU test devices")
        return {small: 1, large: 2, "max": 3}[args[args.index("-cpu")+1]]


def records(arch, case):
    other = case == 13
    if arch == "amd64":
        brand, family, model = ("AuthenticAMD", 23, 1) if other else ("GenuineIntel", 6, 26)
        props = f"vendor_id\t: {brand}\ncpu family\t: {family}\nmodel\t\t: {model}\n"
    else:
        part = "0xd0c" if other else "0xd03"
        props = f"CPU implementer : 0x41\nCPU part\t: {part}\n"
    model = MODELS[arch][other]
    payload = boot.checks(arch, "core", 0, "none", "live", cpu_model=model)
    guest = gzip.decompress(base64.decodebytes(payload.split(b"bash -s\n")[1].split(b"BLASTOTEST")[0]))
    if not guest.startswith(live_cpu.PROBE) or not guest.endswith((ROOT / "tests/guest-check").read_bytes()):
        raise RuntimeError("Missing CPU probe or regular live checks")
    awk = re.search(rb"awk -F: '([^']+)' /proc/cpuinfo", live_cpu.PROBE)[1]
    rows = [f"processor\t: {n}\n{props}Serial: OMIT\n\n" for n in (0, 1)]
    observation = subprocess.run(["awk", "-F:", awk], input="".join(rows).encode(),
                                 capture_output=True, check=True, timeout=5).stdout
    if b"OMIT" in observation:
        raise RuntimeError("Unexpected identifier in CPU observations")
    # A partial prompt can precede the check while the guest shell is echoing.
    lines = (b"prompt " + observation).splitlines()[1:]
    if case == 14:
        lines = lines[:len(lines)//2]
    if case == 15:
        lines[-1] += b"0"
    if case == 16:
        lines[len(lines)//2] = lines[0]
    if case == 17:
        lines.append(lines[-1])
    if case == 18:
        lines[1] = lines[1].split(b"=")[0] + b"=0"
    if case == 19:
        lines = []
    if case == 20:
        lines.pop(2)
    if case == 21:
        model = MODELS[arch][1]
    if case == 22:
        lines[0], lines[1] = lines[1], lines[0]
    if case == 23:
        lines.append(b"BLASTO_CPU unknown=0")
    serial = b"other console text\n" + b"\r\n".join(lines) + b"\r\n"
    try:
        live_cpu.verify(arch, model, serial)
    except ValueError:
        return 0
    return 4


def exercise(arch, case):
    if case < 12 or case == 36:
        return launch(arch, case)
    if case < 24:
        return records(arch, case)
    if case == 24:
        plain = boot.checks(arch, "core", 0, "none", "live")
        body = gzip.decompress(base64.decodebytes(plain.split(b"bash -s\n")[1].split(b"BLASTOTEST")[0]))
        return 5 if body == (ROOT / "tests/guest-check").read_bytes() else 0
    options = {
        25: {"mode": "offline"}, 26: {"usb": True}, 27: {"kvm": True},
        28: {"probe": lambda _: []}, 29: {"profile": "docker"}, 30: {"profile": "recovery"},
        31: {"kernel": "previous"}, 32: {"sample": 1}, 33: {"ethernet": True},
        34: {"cpu_model": "../invalid"}, 35: {"mode": "provision"},
    }[case]
    options.setdefault("cpu_model", MODELS[arch][0])
    with patch("boot.subprocess.Popen", side_effect=RuntimeError("Unexpected launch")):
        try:
            boot.boot(arch, options.pop("mode", "live"), 1, **options)
        except ValueError:
            return 0
    raise RuntimeError("Expected refusal before launch")
