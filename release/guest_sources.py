"""Rebuild the first-party Debian guest tools from committed Blasto sources."""
import argparse
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
from channel import ARCHES, control, digest, read, require

NOTICES = ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md")
SCRIPTS = ("scripts/build-tools", "scripts/blasto-hw", "scripts/blasto-status",
           "scripts/blasto-vm-host", "scripts/blasto-firmware", "scripts/rust_notices.py")
# The disk planner is an imported module. Every other Blasto input builds a program.
LIBRARIES = {"src/plan.blasto"}
PACKAGES = tuple(f"out/blasto-hw-{arch}.deb" for arch in ARCHES)
ARCHIVE = "blasto-hw-sources.tar"
LIMIT = 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT,
                                   stdin=subprocess.DEVNULL, timeout=30)


def selection(tree):
    names = {}
    for entry in tree.decode("ascii").split("\0"):
        if not entry:
            continue
        metadata, name = entry.split("\t")
        mode, kind, oid = metadata.split()
        require(name in NOTICES + SCRIPTS or re.fullmatch("src/[a-z][a-z0-9-]*[.]blasto", name),
                "Review unexpected files under src before archiving")
        require(kind == "blob" and mode == ("100755" if name in SCRIPTS else "100644")
                and re.fullmatch("[0-9a-f]{40}", oid) and name not in names, "Unexpected source entry")
        names[name] = oid
    require(set(NOTICES + SCRIPTS + ("src/adviser.blasto", "src/plan.blasto", "src/common-app.blasto",
                                     "src/firmware-action.blasto")) <= names.keys(),
            "Missing guest source or notice")
    return names


def sources():
    commit = git("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    require(re.fullmatch("[0-9a-f]{40}", commit), "Expected a Git commit")
    tree = git("ls-tree", "-rz", commit, "--", *NOTICES, *SCRIPTS, "src")
    inputs = {}
    for name, oid in selection(tree).items():
        path = ROOT / name
        require(path.resolve() == path, "Use local files for the guest source")
        data = read(path, LIMIT)
        require(git("cat-file", "blob", oid) == data, f"Commit or restore the changes to {name} first")
        inputs[name] = data
    require(sum(map(len, inputs.values())) <= 4 * LIMIT, "Review the source set size")
    return commit, inputs


def confirm(root, build, inputs):
    versions = set()
    outputs = {}
    for name, arch in zip(PACKAGES, ARCHES):
        original = read(root / name)
        require(original == read(build / name), f"Clean rebuild differs for {arch}")
        versions.add(control(original, arch)[1])
        outputs[name] = original
    require(len(versions) == 1, "Both guest packages must have the same version")
    # scripts/build-tools also produces programs used outside the Debian packages.
    # Start with the committed inputs so a missing compilation cannot go unnoticed
    # when the original and clean builds both omit the same program.
    programs = {Path(name).stem for name in inputs if name.startswith("src/") and name not in LIBRARIES}
    for program in sorted(programs):
        name = f"out/{program}.rs"
        outputs[name] = read(build / name, LIMIT)
        require(read(root / name, LIMIT) == outputs[name], f"Generated Rust changed for {program}")
        for arch in ARCHES:
            binary = f"out/{program}-{arch}"
            outputs[binary] = read(build / binary)
            require(read(root / binary) == outputs[binary], f"Native program changed for {binary}")
    require({f"out/{p.name}" for p in (build / "out").iterdir()} == outputs.keys(),
            "Unexpected file in clean build output")
    return versions.pop(), outputs


def checksums(files):
    return "".join(f"{digest(data)}  {name}\n" for name, data in sorted(files.items())).encode()


def bundle(commit, inputs, version, outputs):
    note = f"""Blasto OS guest tool sources for blasto-hw {version}
https://github.com/blastoinc/os/commit/{commit}

These sources rebuild the guest packages and the native Blasto programs
for amd64 and arm64, including the installer and Common Apps policies.
Review the scripts on a trusted Linux build host. Use the toolchain and
host prerequisites from BUILD.md at the revision above. Then run

    sha256sum -c SOURCES.sha256
    scripts/build-tools
    sha256sum -c REBUILD.sha256

REBUILD.sha256 covers both Debian packages, generated Rust and each native
program for both CPUs. The archive contains source and checksums only.
Compiler, linker and dependency versions can affect the resulting bytes.
Check the archive's provenance separately before running any script.
The included checksums cannot identify its publisher. This archive omits
third-party toolchains, Debian source packages and installation media.
"""
    material = {**inputs, "SOURCE.txt": note.encode("ascii"), "REBUILD.sha256": checksums(outputs)}
    material["SOURCES.sha256"] = checksums(material)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as target:
        for name, data in sorted(material.items()):
            entry = tarfile.TarInfo("blasto-hw-sources/" + name)
            entry.mode = 0o755 if name in SCRIPTS else 0o644
            entry.size = len(data)
            target.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def rebuild(root, work, inputs):
    for name, data in inputs.items():
        path = work / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755 if name in SCRIPTS else 0o644)
    subprocess.run(["scripts/build-tools"], cwd=work, stdin=subprocess.DEVNULL, check=True)
    return confirm(root, work, inputs)


def finish(mode, work, path, expected):
    if mode == "verify":
        require(read(path, len(expected)) == expected, "Source archive differs from this clean build")
    else:
        require(mode == "prepare", "Unknown guest source command")
        stage = work / "sources.tar"
        with stage.open("xb") as output:
            output.write(expected)
        os.link(stage, path)
    require(read(path, len(expected)) == expected, "Source archive changed")
    return digest(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify"))
    args = parser.parse_args()
    os.umask(0o077)
    out = ROOT / "out"
    require(os.geteuid() != 0 and out.is_dir() and out.resolve() == out,
            "Build the guest tools first in a trusted checkout as an ordinary user")
    path = out / ARCHIVE
    if args.mode == "prepare":
        require(not path.exists() and not path.is_symlink(), "Refusing to overwrite a source archive")
    commit, inputs = sources()
    with TemporaryDirectory(dir=out, prefix="rebuild-") as folder:
        work = Path(folder)
        version, outputs = rebuild(ROOT, work, inputs)
        require(sources() == (commit, inputs), "Source revision changed during build")
        expected = bundle(commit, inputs, version, outputs)
        result = finish(args.mode, work, path, expected)
    generated = sum(name.endswith(".rs") for name in outputs)
    native = len(outputs) - len(PACKAGES) - generated
    print(f"Matched both blasto-hw {version} packages, {generated} Rust files and {native} native programs")
    print(f"{result}  out/{ARCHIVE}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Guest source check stopped. {error}")
