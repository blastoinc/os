"""Exercise the private ZIP reader and offline page writer with actual archives."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import portable_fixture
import preview
import preview_page
import portable


def make(root, cpu, edition, run):
    name = run("download", "installer", cpu, edition)
    folder = root / name[:-4]
    folder.mkdir()
    iso = folder / name
    iso.write_bytes(b"private test ISO " + name.encode())
    portable_fixture.fixtures(folder)
    sha = preview.digest(iso)
    hashes = preview.finish(folder, iso, sha, cpu, edition)
    result = root / (folder.name + "-preview.zip")
    portable.write(folder, name, hashes, result)
    return [str(result), preview.digest(result), sha]


def alter(path, case):
    """Allow the outer checksum to pass so each inner check is independently tested."""
    with zipfile.ZipFile(path) as archive:
        data = [(i, archive.read(i)) for i in archive.infolist()]
    with zipfile.ZipFile(path, "w") as archive:
        for info, body in data:
            name = info.filename.split("/", 1)[1]
            if case == 23 and name.startswith("inventory/notices/"):
                continue
            if case == 24 and name == "README.txt":
                continue
            if case == 25 and name.startswith("inventory/notices/"):
                info.filename = path.stem + "/inventory/notices/" + "f" * 64 + ".txt"
            if case == 28 and name == "packages.tsv":
                body += b"!"
            if name.endswith(".iso"):
                if case == 29:
                    info.compress_type = zipfile.ZIP_DEFLATED
                if case == 31:
                    continue
            if case == 30:
                info.filename = "other/" + name
            if name == "SHA256SUMS":
                lines = body.splitlines(keepends=True)
                if case == 25:
                    body = re.sub(rb"inventory/notices/[0-9a-f]{64}", b"inventory/notices/" + b"f" * 64, body)
                if case == 26:
                    body = b"".join(reversed(lines))
                if case == 27:
                    body = b"".join(lines[:-1])
                if case == 32:
                    body += lines[-1]
                if case == 37:
                    body += b" " * (preview_page.MAX_LIST + 1 - len(body))
            archive.writestr(info, body)
        if case == 22:
            archive.writestr(path.stem + "/BlastoSetup.exe", b"test")
        if case == 33:
            archive.comment = b"test"


def check(page, rows):
    html = page.read_text()
    assert page.stat().st_mode & 0o777 == 0o600
    assert str(page.parent) not in html and "private-directory" not in html
    assert "Unsigned development build." in html and "@@" not in html
    assert "default-src 'none'" in html and "connect-src 'none'" in html
    assert len(re.findall(r"data:image/svg\+xml;base64,", html)) == 2
    script, = re.findall("<script>(.*?)</script>", html, re.S)
    csp, = re.findall("script-src 'sha256-([^']+)'", html)
    assert base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii") == csp
    # The verified script hash is random text and can itself look like an event handler, such as "On...=".
    assert html.count(csp) == 1
    assert not re.search(r"https?:|<form\b|\bon\w+=", html.replace(csp, ""), re.I)
    before, after = (ROOT / "release/preview-page.js").read_text().split("/* INPUT */[]")
    assert script.startswith(before) and script.endswith(after)
    records = json.loads(script[len(before):-len(after)])
    assert len(records) == len(rows)
    for (source, outer, inner), record in zip(sorted(rows), records):
        path = Path(source)
        _, edition, arch, _ = path.stem.split("-")
        iso = f"blasto-{edition}-{arch}.iso"
        with zipfile.ZipFile(path) as archive:
            size = archive.getinfo(path.stem + "/" + iso).file_size
        assert record == {"edition": edition, "arch": arch,
                          "zip": {"name": path.name, "size": path.stat().st_size, "sha256": outer},
                          "iso": {"name": iso, "size": size, "sha256": inner}}
    return len(records)


def exercise(cpu, run, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        dest = root / "comparison.html"
        folder = root / ("private-directory <build>" if case == 43 else "kits")
        folder.mkdir()
        kit = make(folder, cpu, "core" if case == 1 else "desktop", run)
        path = Path(kit[0])
        rows = [kit]
        if case in (2, 3, 4, 15, 38):
            rows.append(make(folder, cpu, "core", run))
        if case in (3, 4):
            other = "arm64" if cpu == "amd64" else "amd64"
            rows.extend(make(folder, other, edition, run) for edition in ("desktop", "core"))
        if case == 5:
            rows.clear()
        if case in (6, 7):
            rows *= 5 if case == 6 else 2
        if case in (8, 9, 10, 36, 42):
            alt = {8: path.name.replace("preview", "windows"), 9: path.stem + ".exe",
                   10: path.name.replace(cpu, "i386"), 36: path.stem + "<x>.zip",
                   42: path.name.replace("desktop", "core")}[case]
            kit[0] = str(path.rename(path.with_name(alt)))
        if case == 11:
            kit[1] = kit[1][:-1]
        if case == 12:
            kit[2] = kit[2].upper()
        if case == 13:
            kit[1] = "0" * 64
        if case == 14:
            kit[2] = "1" * 64
        if case in (15, 38):
            field = 2 if case == 15 else 1
            rows[1][field] = kit[field]
        if case == 16:
            path.symlink_to(path.rename(root / "original.zip"))
        if case in (17, 34):
            path.write_bytes(b"" if case == 17 else b"invalid ZIP")
            kit[1] = hashlib.sha256(path.read_bytes()).hexdigest()
        if case == 18:
            dest.write_bytes(b"keep")
        if case == 19:
            dest.symlink_to("elsewhere")
        if case == 20:
            (root / "link").symlink_to(folder)
            dest = root / "link/comparison.html"
        if case == 21:
            dest = dest.with_suffix(".exe")
        if 22 <= case <= 33 or case == 37:
            alter(path, case)
            kit[1] = preview.digest(path)
        if case == 35:
            with path.open("wb") as handle:
                handle.truncate(preview_page.MAX_FILE + 1)
        if case == 39:
            kit[2] = kit[1]
        if case == 40:
            kit[2] = "g" * 64
        if case == 41:
            path.unlink()
            path.mkdir()

        cmd = [ROOT / "scripts/preview-check-page", "--output", dest]
        for row in rows:
            cmd.extend(["--kit", *row])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        if result.returncode:
            assert result.returncode in (1, 2) and "Traceback" not in result.stderr, result.stderr
            if case == 18:
                assert dest.read_bytes() == b"keep"
            elif case == 19:
                assert dest.is_symlink() and not dest.exists()
            else:
                assert not dest.exists() and not dest.is_symlink()
            if case == 35:
                assert "up to 1 GiB" in result.stderr
            return 0
        assert result.stdout.strip() == "Private comparison page SHA-256 " + preview.digest(dest)
        if case == 4:
            other = root / "same.html"
            preview_page.write(other, list(reversed(rows)))
            assert dest.read_bytes() == other.read_bytes()
        return check(dest, rows)
