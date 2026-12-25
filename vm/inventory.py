"""Export complete installed dpkg records, including packages on hold."""
from email.parser import Parser
from pathlib import Path
import re
import sys


def listing(path, arch=None):
    if arch not in (None, "amd64", "arm64"):
        raise ValueError("Unexpected guest CPU")
    packages = {}
    for record in path.read_text().strip().split("\n\n"):
        data = Parser().parsestr(record)
        if len(data.get_all("Status", [])) != 1:
            raise ValueError("Invalid package status")
        if data["Status"] in ("deinstall ok config-files", "purge ok not-installed", "unknown ok not-installed"):
            continue
        if data["Status"] not in ("hold ok installed", "install ok installed"):
            raise ValueError("Incomplete guest package transaction")
        fields = ("Package", "Version", "Architecture")
        if any(len(data.get_all(key, [])) != 1 for key in fields):
            raise ValueError("Missing or repeated package field")
        name, version, cpu = (data[key] for key in fields)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9.+-]+", name)
                or not re.fullmatch(r"(?:[0-9]+:)?[0-9][A-Za-z0-9+.:~-]*", version)
                or cpu not in ("all", "amd64", "arm64")
                or (arch and cpu not in (arch, "all")) or (name, cpu) in packages):
            raise ValueError("Unexpected package name, version or CPU")
        packages[name, cpu] = (name, version, cpu)
    if not any(name == "blasto-hw" and cpu != "all" for name, cpu in packages):
        raise ValueError("Missing native Blasto tools on disk")
    return sorted(packages.values())


if __name__ == "__main__":
    try:
        for item in listing(Path(sys.argv[1]), *sys.argv[2:]):
            print(*item, sep="\t")
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot export guest packages. {error}")
