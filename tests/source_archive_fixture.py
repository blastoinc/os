"""Exercise Debian source selection and archive integrity with tiny local files."""
from hashlib import sha256
from pathlib import Path
import tempfile
from unittest.mock import patch

import source_archive as source


def dataset(arch, case):
    descriptions = [
        ("one", "1:1.0-1", "trixie", "debian/pool/main/o/one/one_1.0-1.dsc"),
        ("one", "1:1.0-1", "trixie", "debian/pool/main/o/one/one_1.0.orig.tar.xz"),
        ("one", "1:1.0-2", "trixie-updates", "debian/pool/main/o/one/one_1.0-2.dsc"),
        ("one", "1:1.0-2", "trixie-updates", "debian/pool/main/o/one/one_1.0.orig.tar.xz"),
        ("two", "3", "trixie-security", "debian-security/pool/updates/main/t/two/two_3.dsc"),
        ("two", "3", "trixie-security", "debian-security/pool/updates/main/t/two/two_3.tar.xz"),
    ]
    table = [source.HEADER]
    data = {}
    for number, (name, version, suite, path) in enumerate(descriptions):
        url = source.MIRROR + path
        body = (arch + ":" + path).encode()
        data[url] = body
        digest = sha256(body).hexdigest()
        size = str(len(body))
        if case == 8 and number == 3:
            digest = "e" * 64
        table.append("\t".join((name, version, suite, digest, size, url)))
    text = "\n".join(table) + "\n"
    if case == 9:
        text = text.replace(source.MIRROR, "https://other.invalid/")
    if case == 10:
        text = text.replace("/o/one/", "/../one/")
    if case == 11:
        text = text.replace("/debian-security/", "/debian/")
    if case == 12:
        text = text.replace("sha256", "ignored")
    return data, text


def exercise(root, arch, case):
    cache = root / "cache"
    destination = root / "sources"
    inventory, indexes = [root / "inventory"], root / "indexes"
    data, table = dataset(arch, case)
    first_url = next(iter(data))
    first = destination / first_url.removeprefix(source.MIRROR)
    sha = sha256(data[first_url]).hexdigest()
    calls = []
    reviews = []
    selected = {1: ["one"], 2: ["two"], 3: ["two", "one"], 4: ["local"],
                5: ["one", "one"], 6: ["one", "missing"]}.get(case, [])

    def report(folders, signed, path):
        assert folders == inventory and signed == indexes
        reviews.append(1)
        path.mkdir()
        (path / "source-files.tsv").write_text(table)
        return {"unresolved": int(case == 7)}

    def transfer(url, part, limit):
        assert len(data[url]) == limit and url not in calls
        calls.append(url)
        value = data[url]
        if case == 13 or (case == 30 and len(calls) == 2):
            value = b"!" + value[1:]
        if case == 14:
            value = value[:-1]
        if case == 15:
            value += b"!"
        if case == 16:
            destination.mkdir(exist_ok=True)
        part.write_bytes(value)

    def collect(path, fetch, names=None):
        return source.archive(inventory, indexes, path, selected if names is None else names, fetch, cache)

    if case == 17:
        destination.mkdir()
        (destination / "keep").write_text("prior")
    if case in (18, 19):
        cache.mkdir()
        if case == 18:
            (cache / sha).write_bytes(b"changed")
        else:
            (cache / sha).symlink_to(root / "missing")
    if case == 20:
        cache.symlink_to(root)
    if case == 21:
        destination.symlink_to(root / "absent")

    with patch.object(source, "build", side_effect=report), patch.object(source, "download", side_effect=transfer):
        try:
            count, size = collect(destination, True)
        except FileExistsError:
            if case != 16:
                raise
            assert destination.is_dir() and not list(destination.iterdir())
            return 0
        except ValueError:
            if case == 17:
                assert (destination / "keep").read_text() == "prior"
            elif case == 21:
                assert destination.is_symlink()
            else:
                assert not destination.exists()
            if case in range(4, 13) or case in (17, 20, 21):
                assert not calls
            if case in (13, 14, 15):
                assert len(calls) == 1 and not list(cache.iterdir())
            if case != 30:
                return 0
            assert len(calls) == 2 and len(list(cache.iterdir())) == 1
            # Recover a partial fetch. Download the failed file again but
            # never request an already completed object.
            calls.pop()
            case = 0
            count, size = collect(destination, True)
    assert count == len(calls) and size == sum(len(data[url]) for url in calls)
    assert {url for url in data if not selected or any(f"/{n}/" in url for n in selected)} == set(calls)
    assert count == len((destination / "SHA256SUMS").read_text().splitlines())
    for url in calls:
        actual = destination / url.removeprefix(source.MIRROR)
        assert actual.read_bytes() == data[url]
        assert actual.samefile(cache / sha256(data[url]).hexdigest())
    if case == 22:
        first.unlink()
    if case == 23:
        first.chmod(0o600)
        first.write_bytes(b"!" + data[first_url][1:])
    if case == 24:
        (destination / "extra").write_text("another")
    if case == 25:
        (destination / "empty").mkdir()
    if case == 26:
        first.unlink()
        first.symlink_to(cache / sha)
    if case == 27:
        (destination / "SHA256SUMS").write_text("other")
    if case == 28:
        (destination / "source-files.tsv").write_text("other")
    if case == 29:
        (destination / "other").symlink_to(root)
    if case == 31:
        table = table.replace(sha, "f" * 64)
    if case == 32:
        selected = ["one"]
    if case == 33:
        alias = root / "alias"
        alias.symlink_to(destination)
        destination = alias
    if case == 34:
        case = 7
    before = len(reviews)
    with patch.object(source, "build", side_effect=report), \
            patch.object(source, "download", side_effect=AssertionError("Unexpected network")):
        try:
            if case == 35:
                assert collect(root / "second", True) == (count, size)
            actual = collect(destination, False)
        except ValueError:
            assert len(reviews) > before
            return 0
    assert actual == (count, size) and len(reviews) > before
    return actual[0]


def measure(arch, case):
    with tempfile.TemporaryDirectory() as tmp:
        return exercise(Path(tmp), arch, case)
