"""Check the real package selector for the offline Docker recovery test."""
from pathlib import Path
from tempfile import TemporaryDirectory
import docker_recovery as recovery


def measure(arch, case):
    with TemporaryDirectory() as name:
        root = Path(name) / ("build,one" if case == 16 else "build")
        directory = root / "out/cache" / ("docker-" + arch)
        directory.mkdir(parents=True)
        image = directory / "apps.img"
        index = directory / "packages.sha256"
        image.write_bytes(b"test")
        names = ["docker.io", "docker-cli", "docker-buildx", "docker-compose", "containerd", "runc", "tini"]
        if case == 1:
            names.extend(["btrfs-progs", "liblzo2-2", "libreiserfscore0t64"])
        if case == 2:
            names.remove("runc")
        if case == 4:
            names.append("other")
        if case == 5:
            names.append("docker.io")
        rows = ["7" * 64 + f"  ./{pkg}_1.0+ds-1~deb13_{arch}.deb\n" for pkg in names]
        if case == 3:
            rows[0] = rows[0].replace(arch, "arm64" if arch == "amd64" else "amd64")
        if case == 6:
            rows[0] = rows[0][1:]
        if case == 7:
            rows[0] = rows[0].replace("./", "./../")
        if case == 8:
            rows[0] = rows[0].replace("1.0", "1.0|")
        index.write_text("".join(rows))
        if case == 9:
            image.unlink()
        if case == 10:
            image.write_bytes(b"")
        if case in (11, 12):
            file = image if case == 11 else index
            file.symlink_to(file.rename(root / "copy"))
        if case == 13:
            index.write_bytes(b"7" * 8193)
        if case == 14:
            index.write_bytes(b"")
        if case == 15:
            arch = "unsupported"
        if case == 17:
            index.unlink()
        try:
            selected = recovery.index(directory, arch)
            command = recovery.command(root, arch)
        except (ValueError, FileNotFoundError):
            return 1
        assert selected.decode() == "".join(sorted(rows[:7]))
        expected = "if=none,id=dockerpkgs,format=raw,readonly=on,file=" + str(image).replace(",", ",,")
        assert command == ["-drive", expected, "-device", "virtio-blk-pci,drive=dockerpkgs,serial=BLASTO-DOCKER"]
        return 0
