"""Check the live launcher without running QEMU or opening a host device."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def live(target, case):
    arch = {"amd64": ("qemu-system-x86_64", "OVMF/OVMF_VARS_4M.fd", "ide-cd,drive=cd,bus=ide.0"),
            "arm64": ("qemu-system-aarch64", "AAVMF/AAVMF_VARS.fd", "scsi-cd,drive=cd")}[target]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scripts").mkdir()
        for name in ("vm", "build-iso", "iso"):
            shutil.copy2(ROOT / "scripts" / name, root / "scripts")
        profile = ("core", "desktop", "core", "core", "core", "recovery", "core", "core", "core")[case]
        name = target if profile == "core" else f"{profile}-{target}"
        folder = root / "out" / name
        folder.mkdir(parents=True)
        disk = folder / f"{profile}.qcow2"
        disk.write_bytes(b"keep")
        iso = folder / f"blasto-{profile}-{target}.iso"
        if case == 3:
            iso.touch()
        elif case == 4:
            iso.symlink_to(disk)
        elif case != 2:
            iso.write_bytes(b"temporary media")
        if case == 8:
            iso.unlink()
            iso.with_suffix(".iso.sha256").write_text("keep")
        env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                   BLASTO_PROFILE=profile, QEMU_SHARE=tmp, BLASTO_DISPLAY="none")
        emulator = root / arch[0]
        emulator.write_text("#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n")
        emulator.chmod(0o755)
        template = root / arch[1]
        template.parent.mkdir()
        template.write_bytes(b"firmware variables")
        cmd = ["scripts/vm", target, "live"]
        if case == 6:
            cmd = ["scripts/build-iso", target, profile]
        if case in (7, 8):
            cmd = ["scripts/iso", target, profile]
        result = subprocess.run(cmd, cwd=root, capture_output=True, env=env, text=True, timeout=10)
        if disk.read_bytes() != b"keep":
            raise ValueError("Original disk was modified")
        if result.returncode:
            if result.stdout:
                raise ValueError(result)
            if "regular live ISO" in result.stderr:
                return 1
            if case == 5 and result.returncode == 1 and not result.stderr:
                return 2
            if "aside before a new build" in result.stderr:
                return 3
            if "Existing output:" in result.stderr:
                return 4
            raise ValueError(result)
        args = json.loads(result.stdout)
        if (args.count("-accel") != 1 or args[args.index("-accel") + 1] != "tcg,thread=single" or
                args.count("-smp") != 1 or args[args.index("-smp") + 1] != "2"):
            raise ValueError("Wrong live CPU configuration")
        drives = [args[n+1] for n, opt in enumerate(args) if opt == "-drive"]
        expected = f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={iso.relative_to(root)}"
        if (len(drives) != 3 or expected not in drives or arch[2] not in args or
                not all(arg.startswith("if=pflash,") for arg in drives[:2]) or
                any(opt in args for opt in ("-netdev", "-net", "-nic", "-hda", "-blockdev")) or
                "-nodefaults" not in args or not (folder / "live-vars.fd").is_file()):
            raise ValueError(args)
        return 0


def source(target, case):
    import hashlib

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        disk = root / "desktop.qcow2"
        prefix = ["qemu-img", "create", "-q", "-f", "qcow2"]
        if case == 5:
            backing = root / "base"
            backing.write_bytes(bytes(1024))
            subprocess.run([*prefix, "-F", "raw", "-b", backing, disk], check=True)
        else:
            subprocess.run([*prefix, disk, "1M"], check=True)
        (root / "seed.img").write_bytes(b"setup")
        versions = ["6.12.122+deb13-" + target]
        if case == 1:
            versions = ["6.12.140+deb13-" + target]
        elif case == 7:
            versions.append("6.12.117+deb13-" + target)
        elif case == 9:
            versions = []
        cpu = ("amd64" if target == "arm64" else "arm64") if case == 6 else target
        inventory = root / "packages.tsv"
        inventory.write_text("".join(f"linux-image-{v}\t1\t{cpu}\n" for v in versions + [target]))
        rows = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}" for path in
                (disk, root / "seed.img", inventory)]
        if case == 2:
            rows[0] += ".unrelated"
        elif case == 3:
            inventory.write_bytes(b"changed")
        elif case == 4:
            disk.rename(root / "elsewhere")
            disk.symlink_to("elsewhere")
        elif case == 8:
            rows.append(rows[0])
        if case != 10:
            (root / "SHA256SUMS").write_text("\n".join(rows) + "\n")
        result = subprocess.run(["python3", ROOT / "live/source.py", root, "desktop", target],
                                capture_output=True, text=True, timeout=15)
        if result.returncode == 1 and result.stderr.startswith("Cannot build media."):
            return 1
        result.check_returncode()
        if [result.stdout.strip()] != versions:
            raise ValueError("Wrong kernel selected")
        return 0
