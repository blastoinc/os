"""Compare every selected live installer entry with a fresh local stage."""
from pathlib import Path
import stat
import subprocess
import tempfile

from inventory import require, sha

ROOT = Path(__file__).resolve().parents[1]
# scripts/iso creates the outer directories with umask 077. The staging
# script chooses the modes inside install/ (including the privileged action).
DIRECTORIES = {".", "bin", "dev", "proc", "sys", "run", "newroot", "modules"}
NATIVE = ("snapshot install-action guest-check storage-action home-action account-action efi-action "
          "kernel-action app-choice stack-action engine-choice").split()
OWNER = "install/usr/lib/blasto-live/installed/"


def programs(cpu, *, windows=False):
    require(cpu in ("amd64", "arm64"), "Unknown installer CPU")
    paths = {"install/usr/lib/blasto/" + name: name for name in NATIVE}
    for name in ("snapshot", "transaction", "kernel-action", "common-app"):
        paths[OWNER + "usr/lib/blasto/" + name] = name
    if windows:
        paths["install/usr/lib/blasto/windows-action"] = "windows-action"
    builds = {}
    for name in set(paths.values()):
        path = ROOT / "out" / f"{name}-{cpu}"
        require(path.resolve() == path and path.is_file() and 64 <= path.stat().st_size <= 8 * 1024**2,
                "Build the native installer tools for " + cpu)
        data = path.read_bytes()
        require(data[:7] == b"\x7fELF\x02\x01\x01" and
                int.from_bytes(data[18:20], "little") == {"amd64": 62, "arm64": 183}[cpu],
                "Unexpected installer tool architecture for " + name)
        builds[name] = data
    return {path: builds[name] for path, name in paths.items()}


def stage(cpu, edition, *, windows=False):
    require(edition in ("core", "desktop"), "Choose Core or Desktop")
    native = programs(cpu, windows=windows)
    kind = "windows" if windows else "blank"
    out = ROOT / "out"
    require(out.is_dir() and out.resolve() == out, "Use a local build directory")
    with tempfile.TemporaryDirectory(prefix="live.", dir=out) as work:
        early = Path(work) / "early"
        early.mkdir()
        # Run only the staging script from the trusted checkout. Nothing
        # taken from the ISO is executed, mounted or extracted into this tree.
        subprocess.run(["installer/stage", cpu, early.relative_to(ROOT), edition, kind],
                       cwd=ROOT, stdin=subprocess.DEVNULL, timeout=120, check=True,
                       env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
        result = {}
        for path in sorted(early.rglob("*")):
            name = path.relative_to(early).as_posix()
            require((name == "install" or name.startswith("install/")) and path.resolve() == path,
                    "Unexpected staged installer entry")
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                result[name] = (info.st_mode, b"")
            else:
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 8 * 1024**2,
                        "Expected an ordinary staged file")
                data = path.read_bytes()
                require((name in native) == data.startswith(b"\x7fELF"), "Unexpected native installer program")
                result[name] = (info.st_mode, data)
        require(all(result.get(key) == (0o100755, data) for key, data in native.items()),
                "Staged programs differ from the CPU build")
        require(result.get("install/usr/lib/blasto-live/target-kind") == (0o100644, (kind + "\n").encode()),
                "Installer target differs from the requested mode")
    return result


def verify(items, startup, cpu, edition, *, windows=False):
    # early_files has already checked owner, filenames, load order, init,
    # regular files and the BusyBox shell link. Reject extra paths as well.
    staged = stage(cpu, edition, windows=windows)
    modes = {"bin/sh": 0o120777, "init": 0o100755, "bin/busybox": 0o100755, "modules/load": 0o100600}
    modes.update({name: 0o100600 for name in startup if name.startswith("modules/")})
    require(set(items) == DIRECTORIES | set(modes) | set(staged), "Different live archive file list")
    for name in DIRECTORIES:
        mode, links, body = items[name]
        require(mode == 0o40700 and links > 0 and not body, "Unexpected live directory " + name)
    for name, expected in modes.items():
        mode, links, _ = items[name]
        require((mode, links) == (expected, 1), "Unexpected live file mode or links for " + name)
    files = {}
    for name, (expected, data) in staged.items():
        mode, links, body = items[name]
        require(mode == expected and body == data and links > 0, "Installer differs for " + name)
        if stat.S_ISREG(mode):
            require(links == 1, "Unexpected installer hard link")
            files[name] = {"bytes": len(data), "mode": f"{stat.S_IMODE(mode):04o}", "sha256": sha(data)}
    return {"files": files, "entries": len(staged), "native_paths": sum(
        data.startswith(b"\x7fELF") for _, data in staged.values())}
