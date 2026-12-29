"""Check native ZIP transfer with fixed test data. No argument selects a real preview."""
import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

HOSTS = {"macos-15": ("Darwin", "arm64", "arm64"),
         "macos-15-intel": ("Darwin", "x86_64", "amd64"),
         "windows-2022": ("Windows", "AMD64", "amd64")}
EDITIONS = ("core", "desktop")
DOCS = ("README.txt", "LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "packages.tsv",
        "inventory/binary-packages.tsv", "inventory/source-packages.tsv",
        "inventory/linked-sources.tsv", "inventory/summary.json")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contents(cpu, edition):
    require(cpu in ("amd64", "arm64") and edition in EDITIONS, "Unknown preview")
    name = f"blasto-{edition}-{cpu}.iso"
    files = {n: f"Test data for {n}\n".encode() for n in DOCS}
    files[name] = b"Nonbootable file transfer test\n" + name.encode() + bytes(range(256))
    for data in (b"First test notice\n", b"Second test notice\n"):
        files[f"inventory/notices/{digest(data)}.txt"] = data
    files["SHA256SUMS"] = "".join(f"{digest(files[n])}  {n}\n" for n in sorted(files)).encode()
    return name, files


def build(cpu, edition):
    # Only the Linux producer imports build tools. Use the standard ZIP writer.
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / part) for part in ("release", "live")]
    import portable
    iso, files = contents(cpu, edition)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve() / "input"
        for name, data in files.items():
            path = folder / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        target = folder.parent / (Path(iso).stem + "-preview.zip")
        portable.write(folder, iso, {n: digest(d) for n, d in files.items()}, target)
        blob = target.read_bytes()
        return {"zip": base64.b64encode(blob).decode("ascii"), "sha": digest(blob)}


def samples(cpu):
    raw = json.dumps({ed: build(cpu, ed) for ed in EDITIONS}, separators=(",", ":"))
    require(len(raw) < 24000, "Unexpected transfer size")
    return raw


def unpack_input(record, iso, files):
    require(isinstance(record, dict) and set(record) == {"zip", "sha"} and
            isinstance(record["zip"], str) and len(record["zip"]) < 12000, "Unexpected sample")
    blob = base64.b64decode(record["zip"], validate=True)
    require(digest(blob) == record["sha"], "Wrong ZIP checksum")
    # Compare every entry with the fixed data before invoking a native extractor.
    prefix = Path(iso).stem + "-preview/"
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        require(archive.namelist() == [prefix + n for n in sorted(files)], "Unexpected file list")
        for name, data in files.items():
            entry = archive.getinfo(prefix + name)
            require(entry.file_size == len(data) and stat.S_ISREG(entry.external_attr >> 16) and
                    not entry.extra and archive.read(entry) == data, "Wrong preview entry")
    return blob


def native(host):
    require(host in HOSTS, "Unknown host")
    system, machine, cpu = HOSTS[host]
    require((platform.system(), platform.machine()) == (system, machine), "Wrong host CPU")
    if system == "Darwin":
        apple = subprocess.check_output(["/usr/sbin/sysctl", "-in", "hw.optional.arm64"],
                                        timeout=15, text=True).strip()
        require(apple in ("", "0", "1") and (apple == "1") == (cpu == "arm64"), "Check Mac CPU")
    return cpu


def windows(script, archive):
    # The host job can start in PowerShell 7. Let Windows PowerShell discover
    # its own built-in modules instead of inheriting the other edition's paths.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    env["SAMPLE_FILE"] = archive.name
    return subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "$ErrorActionPreference = 'Stop'\n" + script],
        cwd=archive.parent, env=env, timeout=90, text=True)


def matches(host, path, expected):
    if host == "windows-2022":
        value = windows("(Get-FileHash -LiteralPath $env:SAMPLE_FILE -Algorithm SHA256).Hash", path).strip()
    else:
        value = subprocess.check_output(["/usr/bin/shasum", "-a", "256", path.name],
                                        cwd=path.parent, timeout=30, text=True).split()[0]
    value = value.lower()
    require(len(value) == 64 and all(c in "0123456789abcdef" for c in value), "Invalid host digest")
    return value == expected


def extract(host, archive):
    if host == "windows-2022":
        windows("Expand-Archive -LiteralPath $env:SAMPLE_FILE -DestinationPath extracted", archive)
    else:
        subprocess.run(["/usr/bin/ditto", "-x", "-k", archive.name, "extracted"],
                       cwd=archive.parent, timeout=90, check=True)


def check_folder(folder, prefix, files):
    expected = {prefix, prefix + "/inventory", prefix + "/inventory/notices"}
    expected.update(prefix + "/" + n for n in files)
    entries = list(folder.rglob("*"))
    require(folder.resolve() == folder and {p.relative_to(folder).as_posix() for p in entries} == expected
            and all(p.resolve() == p and not p.is_symlink() for p in entries), "Unexpected extracted paths")
    for name, data in files.items():
        path = folder / prefix / name
        require(path.is_file() and path.read_bytes() == data, "Changed extracted content")


def check(host, cpu, edition, record):
    iso, files = contents(cpu, edition)
    prefix = Path(iso).stem + "-preview"
    blob = unpack_input(record, iso, files)
    with TemporaryDirectory(prefix="Blasto OS transfer ") as tmp:
        root = Path(tmp).resolve()
        archive = root / (prefix + ".zip")
        archive.write_bytes(blob)
        require(matches(host, archive, record["sha"]), "Host rejected intact ZIP")
        extract(host, archive)
        check_folder(root / "extracted", prefix, files)
        media = root / "extracted" / prefix / iso
        expected = digest(files[iso])
        require(matches(host, media, expected), "Host rejected intact media")
        media.write_bytes(files[iso] + b"x")
        archive.write_bytes(blob[:-1])
        require(not matches(host, media, expected) and not matches(host, archive, record["sha"]),
                "Host missed changed test data")
    return len(files)


def main(args):
    if args == ["build"]:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as output:
            for cpu in ("amd64", "arm64"):
                print(f"{cpu}={samples(cpu)}", file=output)
        print("Prepared four synthetic preview ZIPs. No real media or Windows kits.")
        return
    require(len(args) == 1, "Select a test host")
    host = args[0]
    cpu = native(host)
    raw = os.environ.pop("TRANSFER")
    require(len(raw) < 24000, "Unexpected transfer")
    records = json.loads(raw)
    require(list(records) == list(EDITIONS), "Missing preview")
    for edition in EDITIONS:
        count = check(host, cpu, edition, records[edition])
        print(f"{host} {cpu} {edition} checked {count} files. Refused changed ZIP and media.")


if __name__ == "__main__":
    main(sys.argv[1:])
