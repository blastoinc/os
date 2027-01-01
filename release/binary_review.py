"""Compare inventory records with signed Debian binary indexes. Never execute or install a package."""
from collections import defaultdict
from email.parser import Parser
import re

import inventory
from inventory import require
from version_review import VersionReview

DIGEST = re.compile("[a-f0-9]{64}")
HEADER = "image\tscope\tpackage\tversion\tarchitecture\tsource\tsource_version\tstatus\tsuites\tsha256\tbytes"


class BinaryReview:
    def __init__(self, *, check_versions=False):
        self.versions = VersionReview() if check_versions else None
        self.entries = {}
        self.wanted = defaultdict(set)
        self.matches = defaultdict(list)
        self.archives = {}
        self.notices = {}
        self.filenames = {}

    def add(self, image, cpu, records, linked, folder):
        """Use the same inventory bytes as the source check, including every linked source."""
        references = defaultdict(list)
        for scope, name, kind, source, version in linked:
            references[scope, name].append((kind, source, version))
        boot = {"initramfs": "busybox-static", "uefi": f"grub-efi-{cpu}-bin"}
        local = 0
        debian = 0
        for scope, name, version, arch, source, srcver, notice, digest in records:
            key = image, scope, name
            require(key not in self.entries, "Ambiguous binary package references")
            refs = references[scope, name]
            require(len(set(refs)) == len(refs), "Duplicate linked source")
            package = inventory.Package(name, version, arch, source, srcver, tuple(sorted(refs))).check(cpu)
            require(not digest or DIGEST.fullmatch(digest), "Invalid package archive checksum")
            if scope in boot:
                require(arch == cpu and name == boot[scope] and digest, "Unexpected live boot package")
            if name == "blasto-hw":
                require(scope in ("disk", "copied") and arch == cpu and source == name and version == srcver
                        and not refs and (scope != "copied" or digest), "Unexpected local tool record")
                local += 1
            else:
                require(source != "blasto-hw" and all(ref[1] != "blasto-hw" for ref in refs),
                        "Debian records cannot use the local tool exception")
                self.wanted[cpu].add((name, version, arch))
                debian += 1
            self.entries[key] = (cpu, package, digest)
            self.notices[key] = folder, notice
        require(local == 1 and debian, "Expected Debian packages and one local tool package")

    def check(self, cpu, suite, blocks):
        """An all-architecture binary still needs an exact entry in each relevant CPU index."""
        names = {f"Package: {key[0]}\n".encode() for key in self.wanted[cpu]}
        seen = set()
        parser = Parser()
        for block in blocks:
            if names.isdisjoint(block):
                continue
            control = parser.parsestr(b"".join(block).decode("utf-8"))
            require(not control.defects, "Malformed binary package record")
            package = inventory.control_package(control, cpu)
            key = package.name, package.version, package.arch
            if self.versions is None and key not in self.wanted[cpu]:
                continue
            require(key not in seen, "Duplicate binary package version in a suite")
            seen.add(key)
            for field in ("Size", "SHA256"):
                require(len(control.get_all(field, [])) == 1, "Expected one binary archive descriptor")
            checksum, size = control["SHA256"], control["Size"]
            require(DIGEST.fullmatch(checksum) and re.fullmatch("[1-9][0-9]{0,10}", size)
                    and int(size) <= 16 * 1024**3, "Invalid binary archive descriptor")
            value = package, checksum, size
            if self.versions is not None:
                self.versions.observe(cpu, suite, key, value)
                if key not in self.wanted[cpu]:
                    continue
            require(self.archives.setdefault(key, value) == value, "Conflicting signed binary records")
            self.matches[cpu, key].append(suite)
            self.filenames[cpu, key, suite] = control.get_all("Filename", [])

    def report(self, dest):
        rows = [HEADER]
        counts = {"indexed": 0, "unresolved": 0, "local": 0}
        for (image, scope, name), (cpu, package, digest) in sorted(self.entries.items()):
            key = name, package.version, package.arch
            suites = self.matches[cpu, key]
            status = "local" if name == "blasto-hw" else "unresolved"
            checksum = size = ""
            if suites:
                signed, checksum, size = self.archives[key]
                require(package == signed, f"Incorrect direct or linked source for {image} {name}")
                require(not digest or digest == checksum, f"Archive checksum differs for {image} {name}")
                status = "indexed"
            counts[status] += 1
            rows.append("\t".join((image, scope, *key, package.source, package.source_version,
                                   status, ",".join(suites), checksum, size)))
        (dest / "binary-matches.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
        if self.versions is not None:
            counts["version_check"] = self.versions.report(dest, self.entries)
        return {**counts, "distinct_indexed": len(self.archives)}
