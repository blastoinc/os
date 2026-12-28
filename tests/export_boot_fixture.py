"""Exercise real QEMU disk overlays using 16 MiB fixtures. These tests do not boot a guest."""
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import export_boot


class FailedBoot(Exception):
    pass


def measure(arch, case):
    if case in (25, 26, 27):
        # Test both host paths for each target without invoking a foreign binary.
        machine = {25: "x86_64", 26: "aarch64", 27: "unknown"}[case]
        with patch("os.uname") as uname:
            uname.return_value.machine = machine
            try:
                tool = export_boot.EXPORT["selector"]()
            except SystemExit as error:
                if case == 27 and "Linux build host" in str(error):
                    return 0
                raise
        if case == 27:
            raise AssertionError("Accepted an unknown host")
        expected = "download-amd64" if case == 25 else "download-arm64"
        return int(tool == export_boot.ROOT / "out" / expected)
    if case in (0, 1, 2, 3, 22, 23):
        cpu = "i386" if case == 2 else arch
        profile = {1: "desktop", 3: "cli"}.get(case, "core")
        try:
            if case in (22, 23):
                answer = "other" if case == 22 else "unplanned-platform"
                with patch("subprocess.check_output", return_value=answer):
                    selected = export_boot.formats(cpu, profile)
            else:
                selected = export_boot.formats(cpu, profile)
        except ValueError:
            return 0
        return int(bool(selected))
    with tempfile.TemporaryDirectory() as directory:
        return overlay(Path(directory).resolve(), case)


def overlay(root, case):
    size = 16 << 20
    fmt = {5: "vmdk", 6: "vdi", 7: "vhdx"}.get(case, "qcow2")
    path = root / f"volume.{fmt}"
    record = root / f"{path.name}.sha256"

    def checksum():
        record.write_text(f"{export_boot.digest(path)}  {path.name}\n")

    def io(disk, command):
        subprocess.run(["qemu-io", "-f", "qcow2", "-c", command, disk], check=True,
                       stdout=subprocess.DEVNULL)

    subprocess.run(["qemu-img", "create", "-q", "-f", fmt, path, str(size)], check=True)
    if case in (18, 24):
        base = path.rename(root / "external.qcow2")
        subprocess.run(["qemu-img", "create", "-q", "-f", fmt, "-F", fmt, "-b", base, path],
                       check=True)
        if case == 24:
            base.unlink()
    checksum()
    if case == 8:
        record.unlink()
    elif case == 9:
        io(path, "write -P 0x5a 0 512")
    elif case == 10:
        record.write_text(record.read_text().replace(path.name, "renamed.qcow2"))
    elif case in (11, 12):
        file = path if case == 11 else record
        file.symlink_to(file.rename(root / "original"))
    elif case == 13:
        path.write_bytes(b"")
    elif case == 14:
        size += 512
    elif case == 17:
        record.write_text(record.read_text().strip())
    calls = []

    def boot(folder, phase):
        disk = folder / "test.qcow2"
        calls.append((folder, phase))
        if phase == "installed":
            assert not (folder / "vars.fd").exists()
            (folder / "vars.fd").write_bytes(b"firmware")
            io(disk, "read -P 0 0 512")
            io(disk, "write -P 0x77 0 512")
            if case == 19:
                raise FailedBoot
        elif phase == "unchanged":
            assert (folder / "vars.fd").read_bytes() == b"firmware"
            io(disk, "read -P 0x77 0 512")
            if case == 15:
                record.write_bytes(b"")
            elif case == 16:
                path.chmod(0o600)
                io(path, "write -P 0x33 0 512")
                checksum()
            elif case == 20:
                raise FailedBoot
        else:
            raise AssertionError("Unexpected disk trial phase")

    try:
        export_boot.exercise(path, fmt, size, boot)
        if case == 21:
            export_boot.exercise(path, fmt, size, boot)
            assert calls[0][0] != calls[2][0]
    except (ValueError, SystemExit):
        assert len(calls) == (2 if case in (15, 16) else 0)
        return 0
    except FailedBoot:
        assert len(calls) == (1 if case == 19 else 2)
        return 0
    finally:
        assert not any(folder.exists() for folder, _ in calls)
    assert [phase for _, phase in calls] == ["installed", "unchanged"] * (2 if case == 21 else 1)
    return len(calls) // (2 if case == 21 else 1)
