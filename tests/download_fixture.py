"""Cross-check the native filenames and the bytes covered by the download signature."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import downloads

TAG = "v0.1.0-rc.1"


def exercise(folder, arch, run, case):
    # Use the native selector for this CPU, including host-specific aliases.
    products = ("parallels", "installer", "utm", "qemu", "fusion", "workstation",
                "hyper-v", "virtualbox", "docker")
    product = products[case] if case < len(products) else "parallels"
    edition = "cli" if product == "docker" else "core" if product in ("installer", "utm") else "desktop"
    if product in ("workstation", "hyper-v", "virtualbox"):
        arch = "amd64"
    name = run("download", product, arch, edition)
    if case == 9:
        name = "blasto-cli.oci.tar"
    elif case == 10:
        name = "blasto-desktop-arm64.vmdk"
    elif case == 11:
        name = "blasto-core-arm64.vhdx"
    elif case == 12:
        name = "blasto-desktop-arm64.vdi"
    elif case == 13:
        name = "blasto-core-sparc.iso"
    elif case == 14:
        name = "blasto-private-" + arch + ".iso"
    elif case == 15:
        name += "\nextra"
    file = folder / name
    extra = folder / "blasto-cli.oci.tar"
    data = ("sample " + arch).encode("ascii")
    file.write_bytes(b"" if case == 16 else data)
    files = [file]
    if case == 17:
        file.unlink()
    if case == 18:
        moved = file.rename(folder / "original")
        file.symlink_to(moved)
    if case == 19:
        files.append(file)
    if case == 20:
        files.clear()
    if case in (21, 22, 23):
        extra.write_bytes(b"stand-in archive")
        files.insert(0, extra)
    report = folder / "report"
    if case == 24:
        report.mkdir()
        (report / "SHA256SUMS").write_bytes(b"existing")
        try:
            downloads.prepare(TAG, report, files)
        finally:
            assert (report / "SHA256SUMS").read_bytes() == b"existing"
        raise AssertionError("Replaced an existing index")
    tag = {25: "latest", 26: "v0.1.0-../", 27: "v1.0.0-" + "a"*58}.get(case, TAG)
    downloads.prepare(tag, report, files)
    index, sums = [(report / key).read_bytes() for key in ("downloads.json", "SHA256SUMS")]
    expected = json.loads(index)["files"]
    assert [row["name"] for row in expected] == sorted(x.name for x in files)
    entry, = [row for row in expected if row["name"] == name]
    assert entry["cpu"] == ("multi" if case == 9 else arch)
    assert entry["edition"] == ("cli" if case == 9 else edition)
    assert entry["bytes"] == len(data) and entry["sha256"] == hashlib.sha256(data).hexdigest()
    assert f'{entry["sha256"]}  {name}\n'.encode() in sums
    if case == 21:
        other = folder / "reverse"
        downloads.prepare(tag, other, files[::-1])
        assert (other / "SHA256SUMS").read_bytes() == sums
    if case in (22, 23):
        files = [file]
    if case == 28:
        file.write_bytes(b"x" * len(data))
    if case == 29:
        index += b" "
    if case == 30:
        sums = b"0" * 64 + sums[64:]
    if case == 31:
        tag = "v1.0.0"
    if case == 32:
        files.append(file)
    if case == 33:
        extra.write_bytes(data)
        files = [extra]
    if case == 34:
        files.clear()
    if case == 35:
        file.unlink()
    if case == 36:
        original = file.rename(folder / "original")
        file.symlink_to(original)
    if case == 37:
        index = index.replace(b"blastoinc/os", b"other/os")
        sums = sums.splitlines(keepends=True)[0] + f"{hashlib.sha256(index).hexdigest()}  downloads.json\n".encode()
    if case == 38:
        sums += b"extra\n"
    count = downloads.verify_files(tag, index, sums, files, case != 22)
    assert count == len(files)
    return 2 if len(expected) > count else 1


def measure(arch, run, case):
    with TemporaryDirectory() as tmp:
        try:
            return exercise(Path(tmp), arch, run, case)
        except (ValueError, FileNotFoundError):
            return 0
