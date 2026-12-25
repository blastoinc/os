"""Exercise the shipping inventory reader on synthetic dpkg, .deb and ext4 fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import inventory as inv


def fields(name, arch, version="1", source="", links=""):
    text = f"Package: {name}\nArchitecture: {arch}\nVersion: {version}\n"
    if source:
        text += f"Source: {source}\n"
    return (text + "Maintainer: Test fixture <fixture@example.invalid>\n" +
            links + "Description: Inventory check\n")


def row(name, arch, version="1", source="", links="", status="install ok installed"):
    return fields(name, arch, version, source, links) + f"Status: {status}\n"


def guest(folder, arch, mode):
    status = "hold ok installed" if mode == 1 else "install ok installed"
    if mode == 5:
        status = "install ok half-configured"
    status = {25: "deinstall ok installed", 26: "purge ok installed",
              27: "unknown ok installed", 28: "purge reinstreq installed",
              29: "deinstall ok half-installed"}.get(mode, status)
    cpu = "all" if mode == 2 else arch
    if mode == 6:
        cpu = "arm64" if arch == "amd64" else "amd64"
    version = "1:1.2-3+b1"
    extra = ""
    if mode in (4, 9):
        extra = ("Built-Using: loader (= 1.2),\n code (= 2:1.0-1)\n"
                 "Static-Built-Using: other (= 3+1)\n")
        if mode == 9:
            extra = extra.replace("loader (= 1.2)", "loader (>= 1.2)")
    name = "tool" if mode == 8 else "blasto-hw"
    records = [row(name, arch), row("guest", cpu, version, "original (1:1.2-3)", extra, status),
               row("old", arch, status="deinstall ok config-files")]
    (folder / "status").write_text("\n".join(records))
    expected = f"{name}\t1\t{arch}\nguest\t{version}\t{cpu}\n"
    if mode == 7:
        expected = expected.replace(version, "3")
    result = inv.installed(folder, expected, arch)
    assert len(result) == 2 and result[0].name == "blasto-hw" and result[1].name == "guest"
    if mode == 3:
        assert (result[1].source, result[1].source_version) == ("original", "1:1.2-3")
    if mode == 4:
        assert set(result[1].linked) == {("Built-Using", "loader", "1.2"), ("Built-Using", "code", "2:1.0-1"),
                                         ("Static-Built-Using", "other", "3+1")}
    return result


def boot(folder, arch, mode):
    pins = []
    for name, source in (("busybox-static", "busybox (1:1.37.0-6)"), (f"grub-efi-{arch}-bin", "grub2")):
        package = folder / name
        meta = package / "DEBIAN"
        meta.mkdir(parents=True)
        meta.chmod(0o755)
        cpu = ("arm64" if arch == "amd64" else "amd64") if mode == 11 else arch
        (meta / "control").write_text(fields(name, cpu, "1:1.37.0-6+b9", source))
        notice = package / "usr/share/doc" / name / "copyright"
        notice.parent.mkdir(parents=True)
        notice.write_text("Test notice for " + name)
        file = folder / f"{name}_1_{arch}.deb"
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", package, file], check=True,
                       timeout=30, stdout=subprocess.DEVNULL)
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        if mode == 12:
            digest = "a" * 64
        if mode == 15:
            target = file.rename(file.with_suffix(".old"))
            file.symlink_to(target)
        pins.append(f"{digest}  pool/main/b/{file.name}")
    if mode == 13:
        pins.pop()
    if mode == 14:
        pins.append(pins[0])
    manifest = folder / "manifest"
    manifest.write_text("\n".join(pins) + "\n")
    records = inv.boot_inputs(arch, manifest, folder)
    assert len(records) == 2 and records[0][1].source_version == "1:1.37.0-6"
    assert records[0][2] == b"Test notice for busybox-static"
    return 1


def notices(folder, arch, mode):
    packages = guest(folder, arch, 4)
    tree = folder / "tree"
    docs = tree / "usr/share/doc"
    main = docs / "blasto-hw"
    second = docs / "guest"
    main.mkdir(parents=True)
    if mode != 21:
        (main / "copyright").write_bytes(b"First notice\n")
    if mode == 17:
        second.symlink_to("blasto-hw")
    elif mode == 19:
        second.symlink_to("../../outside")
    elif mode == 22:
        second.symlink_to("guest")
    else:
        second.mkdir()
        if mode not in (18, 21):
            (second / "copyright").write_bytes(b"First notice\n" if mode == 20 else b"Second notice\n")
    disk = folder / "test.ext4"
    with disk.open("xb") as file:
        file.truncate(16 * 1024 * 1024)
    subprocess.run(["mkfs.ext4", "-q", "-F", "-d", tree, disk], check=True, timeout=45)
    result = inv.notices(disk, packages, folder)
    report = inv.report(folder, arch, "core", "a" * 64, packages, result, [])
    assert report["qualification"] == "review required"
    assert report["sources"] == 5 and report["additional_source_references"] == 3
    for name in (folder / "notices").iterdir():
        assert name.stem == hashlib.sha256(name.read_bytes()).hexdigest()
    if report["missing_notices"]:
        assert report["missing_notices"] == [f"disk/guest/{arch}"]
        return 2
    assert report["unique_notices"] == (1 if mode in (17, 20) else 2)
    return 1


def measure(arch, scenario):
    with TemporaryDirectory() as name:
        folder = Path(name)
        try:
            if scenario <= 9 or 25 <= scenario <= 29:
                guest(folder, arch, scenario)
                return 1
            if scenario <= 15:
                return boot(folder, arch, scenario)
            if scenario <= 22:
                return notices(folder, arch, scenario)
            if scenario == 23:
                inv.boot_package(fields("../bad", arch), arch)
            elif scenario == 24:
                inv.boot_package(fields("name", arch) + "Source: a\nSource: b\n", arch)
            else:
                raise AssertionError(scenario)
            return 1
        except (ValueError, FileNotFoundError):
            return 0
