"""Compare each image with the highest binary version in its authenticated indexes."""
from collections import defaultdict
from functools import cmp_to_key, lru_cache
import subprocess

from inventory import require

HEADER = ("image\tscope\tpackage\tversion\tarchitecture\tstatus\thighest_version\thighest_architecture"
          "\tsuites\tsha256\tbytes\tsource\tsource_version")


@lru_cache(maxsize=4096)
def validate(version):
    result = subprocess.run(["dpkg", "--validate-version", version], stdin=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, timeout=10)
    require(result.returncode == 0, f"Invalid Debian binary version {version}")


@lru_cache(maxsize=4096)
def compare(left, right):
    """Compare previously validated binary versions using Debian ordering."""
    if left == right:
        return 0
    for op, order in (("gt", 1), ("lt", -1)):
        result = subprocess.run(["dpkg", "--compare-versions", left, op, right],
                                stdin=subprocess.DEVNULL, timeout=10)
        require(result.returncode in (0, 1), "Cannot compare Debian binary versions")
        if result.returncode == 0:
            return order
    return 0


class VersionReview:
    def __init__(self):
        self.records = {}
        self.indexes = defaultdict(dict)

    def observe(self, cpu, suite, key, value):
        package, _, _ = value
        validate(package.version)
        require(self.records.setdefault(key, value) == value, "Conflicting signed binary versions")
        self.indexes[cpu, package.name].setdefault(key, []).append(suite)

    @staticmethod
    def highest(choices):
        ordered = sorted(choices, key=cmp_to_key(lambda a, b: compare(a[1], b[1])), reverse=True)
        require(len(ordered) == 1 or compare(ordered[0][1], ordered[1][1]) > 0,
                f"Ambiguous highest version of {ordered[0][0]}")
        return ordered[0]

    def report(self, dest, entries):
        counts = dict.fromkeys(("same", "higher", "lower", "equivalent", "absent", "local"), 0)
        highest = {key: self.highest(choices) for key, choices in self.indexes.items()}
        rows = [HEADER]
        for (image, scope, name), (cpu, package, _) in sorted(entries.items()):
            details = ("",) * 7
            if name == "blasto-hw":
                status = "local"
            else:
                validate(package.version)
                key = highest.get((cpu, name))
                status = "absent"
                if key:
                    signed, checksum, size = self.records[key]
                    order = compare(signed.version, package.version)
                    status = {-1: "lower", 0: "equivalent", 1: "higher"}[order]
                    if key == (name, package.version, package.arch):
                        status = "same"
                    suites = self.indexes[cpu, name][key]
                    details = (signed.version, signed.arch, ",".join(suites), checksum, size,
                               signed.source, signed.source_version)
            counts[status] += 1
            rows.append("\t".join((image, scope, name, package.version, package.arch, status, *details)))
        (dest / "binary-versions.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
        return counts
