"""Export installed dpkg packages, including packages on hold."""
from email.parser import Parser
from pathlib import Path
import sys
records = Path(sys.argv[1]).read_text().strip().split("\n\n")
packages = []
for record in records:
    data = Parser().parsestr(record)
    if (data["Status"] or "").split()[2:] == ["installed"]:
        packages.append((data["Package"], data["Version"], data["Architecture"]))
if not any(package[0] == "blasto-hw" for package in packages):
    raise SystemExit("Missing Blasto tools on disk")
for item in sorted(packages):
    print(*item, sep="\t")
