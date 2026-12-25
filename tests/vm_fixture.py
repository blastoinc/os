"""Measure launcher arguments on a throwaway tree. No real VM starts here."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def connection(target, mode, disk):
    executable = {"amd64": "qemu-system-x86_64", "arm64": "qemu-system-aarch64"}[target]
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "scripts").mkdir()
        shutil.copy2(ROOT / "scripts/vm", root / "scripts/vm")
        image = root / "out" / target / "core.qcow2"
        image.parent.mkdir(parents=True)
        if disk == 1:
            image.write_bytes(b"keep")
        elif disk == 2:
            image.symlink_to("missing")
        emulator = root / executable
        emulator.write_text("#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
        emulator.chmod(0o755)
        env = {"PATH": temp + os.pathsep + os.environ["PATH"], "BLASTO_PROFILE": "core"}
        cmd = ["scripts/vm", target, ("offline", "isolated", "provision", "unknown")[mode]]
        result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True,
                                input="", timeout=10)
        if disk == 1 and (image.is_symlink() or image.read_bytes() != b"keep"):
            raise ValueError("Disk changed")
        if disk == 2 and (not image.is_symlink() or image.readlink() != Path("missing") or image.exists()):
            raise ValueError("Symlink changed")
        if result.returncode == 1 and "aside before creating a fresh VM" in result.stderr:
            return 2
        if result.returncode == 2 and not result.stdout and mode == 3:
            return 3
        result.check_returncode()
        args = json.loads(result.stdout)
        if "-nodefaults" not in args or "virtio-blk-pci,drive=os,addr=0x1,bootindex=1" not in args:
            raise ValueError(args)
        options = [args[i + 1] for i, arg in enumerate(args) if arg in ("-net", "-netdev", "-nic")]
        cards = [arg for arg in args if arg.startswith("virtio-net-")]
        if not options and not cards:
            return 0
        if options == ["user,id=n1,restrict=on"] and cards == ["virtio-net-pci,netdev=n1,romfile="]:
            return 1
        raise ValueError(args)
