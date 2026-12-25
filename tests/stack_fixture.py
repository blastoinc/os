"""Make harmless, reproducible data-only packages for the local app bundle tests."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
import stack

FIXTURES = ROOT / "tests/fixtures/apps"


def sample(root, arch, product):
    source = root / "package"
    meta = source / "DEBIAN"
    meta.mkdir(parents=True)
    name = product + "-desktop"
    (meta / "control").write_text(f"""Package: {name}
Version: 1
Architecture: {arch}
Installed-Size: 1
Maintainer: Test only <fixture@example.invalid>
Description: Data-only OS installer test fixture
""")
    payload = source / "usr/share/doc" / name / "fixture"
    payload.parent.mkdir(parents=True)
    payload.write_text("Test file. This is not a Blasto application.\n")
    for path in (source, *source.rglob("*")):
        path.chmod(0o755 if path.is_dir() else 0o644)
        os.utime(path, (1756728000, 1756728000))
    file = root / f"{name}_{arch}.deb"
    subprocess.run(["dpkg-deb", "-Znone", "--root-owner-group", "--build", source, file],
                   env=dict(os.environ, SOURCE_DATE_EPOCH="1756728000"), check=True,
                   stdout=subprocess.DEVNULL)
    shutil.rmtree(source)
    return file


def incomplete(file, mode):
    """A publisher can accidentally sign intact control fields and an incomplete final archive."""
    data = file.read_bytes()
    member = data.index(b"data.tar ")
    file.write_bytes(data[:member if mode == 13 else member + 60 + 512])


def unsigned(root, arch):
    root.mkdir()
    lines = []
    for product in ("vibe", "pulse"):
        file = sample(root, arch, product)
        lines.append(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}")
    return "\n".join(lines) + "\n"


def fixture(root, arch):
    unsigned(root, arch)
    shutil.copyfile(FIXTURES / (arch + ".asc"), root / "InRelease")


def verify(arch, scenario):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        source = work / "source"
        key = FIXTURES / "publisher.asc"
        dest = work / "out"
        fixture(source, arch)
        first = source / f"vibe-desktop_{arch}.deb"
        if scenario in (9, 10, 11, 12):
            (source / "InRelease").unlink()
            key = FIXTURES / "detached.asc"
            for file in source.glob("*.deb"):
                shutil.copyfile(FIXTURES / (file.stem + ".asc"), source / (file.name + ".asc"))
            if scenario == 10:
                (source / (first.name + ".asc")).unlink()
            elif scenario == 11:
                with first.open("ab") as f:
                    f.write(b"modified")
            elif scenario == 12:
                key = FIXTURES / "publisher.asc"
        if scenario in (13, 14):
            incomplete(first, scenario)
            key = FIXTURES / "incomplete.asc"
            signed = FIXTURES / f"incomplete-{arch}-{scenario}.asc"
            shutil.copyfile(signed, source / "InRelease")
            # Prove the refusal occurs after authentication, not because a fixture drifted.
            records = stack.read_index(source, arch, key)
            assert len(records) == 2 and all(stack.checksum(file) == digest for digest, file in records.values())
            assert stack.control(first, "Package") == "vibe-desktop"
        if scenario == 1:
            with first.open("ab") as payload:
                payload.write(b"changed")
        elif scenario == 2:
            signed = source / "InRelease"
            signed.write_bytes(signed.read_bytes().replace(b"vibe-desktop", b"bots-desktop"))
        elif scenario == 3:
            arch = "amd64" if arch == "arm64" else "arm64"
        elif scenario == 4:
            first.rename(work / "other")
            first.symlink_to(work / "other")
        elif scenario == 5:
            shutil.copyfile(key, source / "publisher.asc")
            key = source / "publisher.asc"
        elif scenario == 6:
            dest.mkdir()
            (dest / "keep").write_text("prior")
        elif scenario == 7:
            first.unlink()
        elif scenario == 8:
            (source / "irrelevant.deb").write_text("unlisted")
        try:
            files = stack.stage(source, arch, key, dest)
        except (ValueError, subprocess.CalledProcessError):
            if scenario == 6:
                if [f.name for f in dest.iterdir()] != ["keep"] or (dest / "keep").read_text() != "prior":
                    raise AssertionError("Existing output changed")
            elif dest.exists():
                raise AssertionError("Refused output leaked")
            return 1
        if files != ["pulse", "vibe"] or (dest / "irrelevant.deb").exists():
            raise AssertionError("Unexpected packages")
        verified = stack.packages(dest, arch)
        if set(verified) != set(files) or any(item.arch != arch for item in verified.values()):
            raise AssertionError("Wrong app or CPU")
        return 0
