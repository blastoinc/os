"""Check the CLI report against generated archives and the actual native tool package."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from inventory_fixture import row
import cli_inventory as cli
from cli_inventory import archive, inv


def rootfs(arch, case, work):
    root = work / "root"
    source = cli.ROOT / "out" / f"blasto-hw-{arch}.deb"
    inv.capture("dpkg-deb", "--extract", source, root)
    other = "amd64" if arch == "arm64" else "arm64"
    if case == 1:
        source = cli.ROOT / "out" / f"blasto-hw-{other}.deb"
    shutil.copy(cli.ROOT / "container/status", root / cli.STATUS)
    stamp = root / cli.DOC / "architecture"
    stamp.write_text((other if case == 2 else arch) + "\n")
    if 3 <= case <= 7:
        path = root / (*cli.DEB_FILES, cli.STATUS)[case - 3]
        path.write_text("changed")
    if case == 8:
        binary = root / cli.ADVISER
        binary.rename(work / "elsewhere")
        binary.symlink_to(work / "elsewhere")
    notice = root / cli.DOC / "rust"
    if case == 27:
        (notice / "licenses/Apache-2.0.txt").unlink()
    if case == 28:
        library = notice / "COPYRIGHT-library.html"
        library.write_bytes(b"!" + library.read_bytes()[1:])
    if case == 29:
        (notice / "licenses/unknown.txt").write_text("unreviewed")
    if case == 30:
        (notice / "licenses/MIT.txt").unlink()
        (notice / "licenses/MIT.txt").symlink_to(cli.ROOT / "LICENSE")
    docs = root / "usr/share/doc"
    state = root / "var/lib/dpkg/status"
    state.parent.mkdir(parents=True)
    package = row("libc6", other if case == 9 else arch, version="1:1.2-3+b1",
                  source="glibc (1:1.2-3)", links="Built-Using: example (= 5)\n",
                  status="install ok unpacked" if case == 10 else "hold ok installed")
    rows = [package, row("dpkg", arch), row("base-files", arch)]
    if case == 11:
        rows.pop()
    if case == 12:
        rows.append(row("blasto-hw", arch))
    state.write_text("\n".join(rows))
    if case == 13:
        state.rename(work / "other-status")
        state.symlink_to(work / "other-status")
    for name in ("libc6", "dpkg"):
        (docs / name).mkdir()
        (docs / name / "copyright").write_text("notice " + name)
    (docs / "base-files").symlink_to("dpkg")
    if case == 14:
        (docs / "libc6/copyright").unlink()
    if case == 15:
        (docs / "libc6/copyright").write_bytes(b"")
    if case == 16:
        (docs / "libc6/copyright").unlink()
        (docs / "libc6/copyright").symlink_to(cli.ROOT / "LICENSE")
    common = root / cli.COMMON
    common.mkdir()
    if case != 17:
        (common / "GPL-3").write_text("common")
        (common / "GPL").symlink_to(cli.ROOT / "LICENSE" if case == 18 else "GPL-3")
    destination = work / "review"
    data = cli.collect(root, arch, source, work, destination)
    assert data["qualification"] == "review required"
    assert data["common_licenses"] == 2 and (destination / "common-licenses/GPL").read_text() == "common"
    assert data["installed"] == 3 and data["copied_blasto_files"] == 19
    assert data["additional_source_references"] == 1 and data["sources"] == 5
    sources = (destination / "source-packages.tsv").read_text()
    assert "example\t5\n" in sources and "glibc\t1:1.2-3\n" in sources
    entries = (destination / "binary-packages.tsv").read_text()
    assert "copied\tblasto-hw\t" in entries and cli.digest(source) in entries
    assert (destination / "NOTICE").read_bytes() == (cli.ROOT / "NOTICE").read_bytes()
    assert len((destination / "blasto-files.tsv").read_text().splitlines()) == 20
    assert cli.rust_notices.checked(destination / "rust") == cli.rust_notices.checked(notice)
    if data["missing_notices"]:
        assert data["missing_notices"] == [f"container/libc6/{arch}"]
        return 2
    return 1


def save(arch, file, *, substitute=False, bad_tag=False):
    with tarfile.open(file, "w") as output:
        def blob(kind, data):
            digest = inv.sha(data)
            entry = tarfile.TarInfo("blobs/sha256/" + digest)
            entry.size = len(data)
            output.addfile(entry, BytesIO(data))
            return {"mediaType": kind, "digest": "sha256:" + digest, "size": len(data)}

        config = blob(archive.CONFIG, archive.encode({"os": "linux", "architecture": arch,
                                                     "config": {"User": "65534:65534"}}))
        layer = blob("application/vnd.oci.image.layer.v1.tar", b"alternate" if substitute else b"original")
        manifest = blob(archive.MANIFEST, archive.encode({"mediaType": archive.MANIFEST, "schemaVersion": 2,
                                                         "config": config, "layers": [layer]}))
        tag = "other" if bad_tag else "local-" + arch
        manifest["annotations"] = {"org.opencontainers.image.ref.name": tag}
        archive.write_file(output, "oci-layout", {"imageLayoutVersion": "1.0.0"})
        archive.write_file(output, "index.json", {"schemaVersion": 2, "mediaType": archive.INDEX,
                                                   "manifests": [manifest]})


def pair(arch, case, work):
    paths = {cpu: work / f"blasto-cli-{cpu}.docker.tar" for cpu in cli.CPUS}
    for cpu in cli.CPUS:
        save(cpu, paths[cpu])
    with redirect_stdout(StringIO()):
        archive.combine(work)
    if case == 20:
        save(arch, paths[arch], substitute=True)
    if case == 21:
        save(arch, paths[arch], bad_tag=True)
    names = sorted([*paths.values(), work / cli.OCI])
    text = "".join(f"{cli.digest(p)}  ./{p.name}\n" for p in names)
    if case == 22:
        text += text
    if case == 23:
        text = text.upper()
    (work / "SHA256SUMS").write_text(text)
    if case == 24:
        paths[arch].write_bytes(b"changed")
    if case == 25:
        (work / cli.OCI).rename(work / "moved")
        (work / cli.OCI).symlink_to(work / "moved")
    if case == 26:
        paths[arch].unlink()
    cli.checksums(work)
    with tarfile.open(work / cli.OCI, "r:") as oci, tarfile.open(paths[arch], "r:") as docker:
        assert len(cli.platform(oci, docker, arch)) == 3
    return 3


def measure(arch, case):
    with TemporaryDirectory() as name:
        try:
            return (rootfs if case < 19 or case >= 27 else pair)(arch, case, Path(name).resolve())
        except (ValueError, OSError, subprocess.CalledProcessError):
            return 0
