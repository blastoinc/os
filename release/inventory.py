"""Collect binary and source versions and original notices for a distribution review."""
import argparse
from dataclasses import dataclass
from email.parser import Parser
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "live"))
from source import package_installed, verify, require

NAME = r"[a-z0-9][a-z0-9.+-]+"
VERSION = r"(?:[0-9]+:)?[0-9][A-Za-z0-9+.:~-]*"
DOC = "/usr/share/doc"
LINK_FIELDS = ("Built-Using", "Static-Built-Using")
FIELDS = ("Package", "Version", "Architecture", "source:Package", "source:Version", "Status", *LINK_FIELDS)


@dataclass(frozen=True, order=True)
class Package:
    name: str
    version: str
    arch: str
    source: str
    source_version: str
    linked: tuple = ()

    def check(self, arch):
        require(self.arch in (arch, "all") and arch in ("amd64", "arm64"), "Wrong package architecture")
        require(re.fullmatch(NAME, self.name) and re.fullmatch(NAME, self.source), "Invalid package name")
        require(re.fullmatch(VERSION, self.version) and re.fullmatch(VERSION, self.source_version),
                "Invalid package version")
        return self


def capture(*args, cwd=None, stdin=None):
    return subprocess.run(args, check=True, cwd=cwd, input=stdin, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=180, env=dict(os.environ, LC_ALL="C")).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def linked_sources(values):
    """Retain exact additional source requirements from signed or static builds."""
    items = set()
    for kind, value in zip(LINK_FIELDS, values, strict=True):
        if value:
            for piece in value.split(","):
                pair = re.fullmatch(rf"\s*({NAME})\s*\(\s*=\s*({VERSION})\s*\)\s*", piece)
                require(pair, "Expected an exact Debian source package and version")
                items.add((kind, pair[1], pair[2]))
    return tuple(sorted(items))


def records(directory, arch):
    # dpkg handles source names, epochs and explicit versions on binary-only rebuilds.
    # Long dependency fields can wrap across lines in the status database.
    fmt = "\x1f".join("$" + "{" + name + "}" for name in FIELDS) + "\x1e"
    listing = capture("dpkg-query", f"--admindir={directory}", "-W", "-f", fmt).decode()
    packages = {}
    require(listing.endswith("\x1e"), "Incomplete package query")
    for line in listing[:-1].split("\x1e"):
        name, version, cpu, src, source_version, status, *linked = line.split("\x1f")
        if not package_installed(status):
            continue
        record = Package(name, version, cpu, src, source_version, linked_sources(linked)).check(arch)
        require((name, cpu) not in packages, "Duplicate package")
        packages[(name, cpu)] = record
    return sorted(packages.values())


def installed(directory, expected, arch):
    rows = records(directory, arch)
    require(any(p.name == "blasto-hw" and p.arch == arch for p in rows) and
            "".join(f"{p.name}\t{p.version}\t{p.arch}\n" for p in rows) == expected,
            "Disk package records differ from the verified inventory")
    return rows


def control_package(control, arch):
    for key in ("Package", "Version", "Architecture", "Source", *LINK_FIELDS):
        require(len(control.get_all(key, [])) <= 1, "Duplicate Debian package field")
    name, version, cpu = (control.get(key, "") for key in ("Package", "Version", "Architecture"))
    source = re.fullmatch(rf"({NAME})(?: \(({VERSION})\))?", control.get("Source", name))
    require(source, "Unexpected Debian package source")
    extra = linked_sources([control.get(field, "") for field in LINK_FIELDS])
    return Package(name, version, cpu, source[1], source[2] or version, extra).check(arch)


def boot_package(data, arch):
    package = control_package(Parser().parsestr(data), arch)
    require(package.arch == arch, "Unexpected boot package architecture")
    return package


def boot_inputs(arch, manifest, directory):
    allowed = {"busybox-static": "initramfs", f"grub-efi-{arch}-bin": "uefi"}
    results = []
    for line in manifest.read_text().splitlines():
        checksum, path = line.split("  ")
        if not path.endswith(f"_{arch}.deb"):
            continue
        file = directory / Path(path).name
        require(file.is_file() and not file.is_symlink(), "Missing live boot package")
        data = file.read_bytes()
        require(sha(data) == checksum, "Changed live boot package")
        # Read both metadata and notices from the verified bytes, even if the cache changes.
        with TemporaryDirectory() as work:
            captured = Path(work) / "boot.deb"
            captured.write_bytes(data)
            record = boot_package(capture("dpkg-deb", "--field", captured).decode(), arch)
            require(record.name in allowed, "Unknown or duplicate boot package")
            notice = capture("dpkg-deb", "--fsys-tarfile", captured)
        body = capture("tar", "-xOf", "-", f".{DOC}/{record.name}/copyright", stdin=notice)
        results.append((allowed.pop(record.name), record, body, checksum))
    require(not allowed, "Incomplete set of live boot tools")
    return results


def stat_paths(image, paths):
    # Only include whitelisted package paths. Never mount, traverse a host
    # symlink or use a file from the image as an output pathname.
    commands = "".join(f"stat {path}\n" for path in sorted(paths))
    contents = capture("debugfs", "-f", "-", image, stdin=commands.encode()).decode(errors="replace")
    records = {}
    for block in re.split(r"(?m)^debugfs:\s+stat ", contents)[1:]:
        path, _, detail = block.partition("\n")
        if path not in paths:
            continue
        kind = re.search(r"(?m)^Inode: +[0-9]+ +Type: +(\w+)", detail)
        size = re.search(r"(?m)^User: .*?Size: +([0-9]+)", detail)
        target = re.search(r'(?m)^Fast link dest: "([^"]+)"$', detail)
        if kind:
            records[path] = (kind[1], int(size[1]) if size else 0, target[1] if target else "")
    return records


def notices(image, packages, scratch):
    dirs = {f"{DOC}/{p.name}" for p in packages}
    entries = stat_paths(image, dirs)
    candidates = {}
    for p in packages:
        name = p.name
        folder = f"{DOC}/{name}"
        for _ in range(8):
            kind, _, target = entries.get(folder, ("", 0, ""))
            if kind == "directory":
                candidates[p] = folder + "/copyright"
                break
            if kind != "symlink" or not re.fullmatch(NAME, target):
                break
            folder = f"{DOC}/{target}"
    paths = set(candidates.values())
    records = stat_paths(image, paths)
    outputs = {path: f"notice-{i}" for i, path in enumerate(sorted(paths))
               if path in records and records[path][0] == "regular" and 0 < records[path][1] <= 16*1024*1024}
    require(outputs, "No ordinary package notices found on disk")
    commands = "".join(f"dump {path} {name}\n" for path, name in outputs.items())
    capture("debugfs", "-f", "-", image, stdin=commands.encode(), cwd=scratch)
    contents = {}
    for p, path in candidates.items():
        if path in outputs:
            data = (scratch / outputs[path]).read_bytes()
            require(len(data) == records[path][1], "Incomplete copyright notice on disk")
            contents[p] = data
    return contents


def tables(dest, rows):
    folder = dest / "notices"
    folder.mkdir()
    table = ["scope\tpackage\tversion\tarchitecture\tsource\tsource_version\tcopyright_sha256\tarchive_sha256"]
    linked = ["scope\tpackage\tfield\tsource\tversion"]
    missing = []
    sources = set()
    for scope, p, body, checksum in rows:
        sources.add((p.source, p.source_version))
        for field, source, version in p.linked:
            sources.add((source, version))
            linked.append("\t".join((scope, p.name, field, source, version)))
        notice = ""
        if body:
            notice = sha(body)
            (folder / f"{notice}.txt").write_bytes(body)
        else:
            missing.append(f"{scope}/{p.name}/{p.arch}")
        table.append("\t".join((scope, p.name, p.version, p.arch, p.source, p.source_version, notice, checksum)))
    (dest / "linked-sources.tsv").write_text("\n".join(linked) + "\n")
    (dest / "binary-packages.tsv").write_text("\n".join(table) + "\n")
    (dest / "source-packages.tsv").write_text("source\tversion\n" +
        "".join(f"{name}\t{version}\n" for name, version in sorted(sources)))
    return {"sources": len(sources),
            "additional_source_references": len(linked) - 1,
            "unique_notices": len(list(folder.iterdir())), "missing_notices": missing,
            "qualification": "review required"}


def report(dest, arch, profile, disk_hash, packages, docs, tools):
    rows = [("disk", p, docs.get(p), "") for p in packages] + tools
    summary = {"format": 1, "cpu": arch, "profile": profile, "disk_sha256": disk_hash,
               "installed": len(packages), "boot_inputs": len(tools), **tables(dest, rows)}
    (dest / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def build(arch, profile):
    require(profile in ("core", "desktop") and arch in ("amd64", "arm64"), "Unexpected live image")
    directory = ROOT / "out" / (arch if profile == "core" else f"desktop-{arch}")
    destination = ROOT / "out" / f"inventory-{profile}-{arch}"
    require(directory.is_dir() and directory.resolve() == directory, "Use a local guest directory")
    with (directory / "vm.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not destination.is_symlink() and not destination.exists(), "Move the old inventory aside")
        verify(directory, profile, arch)
        disk = directory / f"{profile}.qcow2"
        checksum, = [line.split()[0] for line in (directory / "SHA256SUMS").read_text().splitlines()
                     if line.endswith("  " + disk.name)]
        tools = boot_inputs(arch, ROOT / "live/boot.sha256", ROOT / "out/cache" / f"boot-{arch}")
        with TemporaryDirectory() as raw, TemporaryDirectory(dir=destination.parent) as tmp:
            temp = Path(tmp)
            image = Path(raw).resolve() / "system.img"
            capture("qemu-img", "convert", "--image-opts", "-O", "raw",
                    "driver=raw,offset=134217728,file.driver=qcow2,file.file.driver=file,file.file.filename=" +
                    str(disk).replace(",", ",,"), image)
            capture("debugfs", "-R", "dump /var/lib/dpkg/status status", image, cwd=temp)
            require((temp / "status").stat().st_size > 0, "Missing Debian package database")
            packages = installed(temp, (directory / "packages.tsv").read_text(), arch)
            docs = notices(image, packages, temp)
            candidate = temp / "review"
            candidate.mkdir()
            summary = report(candidate, arch, profile, checksum, packages, docs, tools)
            candidate.rename(destination)
            return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("profile", choices=("core", "desktop"))
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.arch, args.profile), sort_keys=True))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Cannot prepare the inventory. {error}")
