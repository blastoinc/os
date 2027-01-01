"""Exercise the optional Debian description check with isolated source archives."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import source_archive as archive
import source_description


def description(case, version, files):
    def row(name, hash_list):
        data = files[name]
        digest = sha256(data).hexdigest() if hash_list else "a" * 32
        return f" {digest} {len(data)} {name}"

    fmt = {2: "3.0 (native)", 3: "1.0"}.get(case, "3.0 (quilt)")
    lead = f"Format: {fmt}\nSource: one\nVersion: {version}\n"
    hashes = [row(n, True) for n in files]
    legacy = [row(n, False) for n in files]
    first = next(iter(files))
    sha = sha256(files[first]).hexdigest()
    size = str(len(files[first]))
    if case in (26, 27, 28, 29, 30, 31):
        rows = hashes if case % 2 == 0 else legacy
        if case <= 27:
            rows.append(rows[0])
        elif case <= 29:
            rows.pop()
        else:
            rows.append(rows[0].replace(first, "extra.tar.xz"))
    if case == 6:
        legacy.reverse()
    if case == 35:
        hashes[0] = hashes[0].replace(" " + size + " ", " 42 ")
    if case == 36:
        legacy[0] = legacy[0].replace(" " + size + " ", " 42 ")
    text = lead + "Checksums-Sha256:\n" + "\n".join(hashes) + "\nFiles:\n" + "\n".join(legacy) + "\n"
    if case in (1, 25, 54, 60):
        # Simulate framing only. The index is replaced by a local test fixture.
        text = ("-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA256\n\n" + text +
                "\n-----BEGIN PGP SIGNATURE-----\n\nZml4dHVyZQ==\n-----END PGP SIGNATURE-----\n")
    if case in (62, 63):
        data = (text + "Notes: ").encode()
        size = 16 * 1024 ** 2 + int(case == 63)
        return data + b"x" * (size - len(data) - 1) + b"\n"
    if case == 24:
        return text.encode() + b"\xff"
    if case == 25:
        return text.split("-----END")[0].encode()
    if case == 52:
        return (text.split("Files:")[0] + "Files:\n").encode()
    if case == 60:
        return (text + "\nVersion: other\n").encode()
    if case in (46, 47, 59):
        case = 32
    replace = {
        4: ("\n", "\r\n"), 5: (lead, lead + "Extra: value\n more\n"),
        7: (" " + size + " ", "\t" + size + "  "),
        8: ("Source: one", "Source: different"), 9: ("Version: 1:", "Version: "),
        10: (version, "1:2.0-8"), 11: (fmt, "4.0"),
        12: ("Format:", "Extra:"), 13: ("Source:", "Extra:"), 14: ("Version:", "Extra:"),
        15: ("Checksums-Sha256:", "Extra:"), 16: ("Files:", "Extra:"),
        17: (lead, lead + "SOURCE: one\n"), 18: (lead, lead + "Checksums-Sha256:\n"),
        19: (version, version + "\n more"), 20: ("Source:", "Source"),
        21: (lead, " Extra\n" + lead), 22: (lead, lead + "\nAnother: paragraph\n"),
        23: ("Source:", "Source:\0"), 32: (sha, "0" * 64), 33: (sha, sha[1:]),
        34: ("a" * 32, "x" * 32), 37: (" " + size + " ", " 0 "),
        38: (" " + size + " ", " 0" + size + " "),
        39: (first, "../" + first), 40: (first, first + ".old"), 41: (first, first + " more"),
        50: ("Checksums-Sha256:", " Checksums-Sha256:"), 51: (hashes[-1], "\n" + hashes[-1]),
        53: ("Source:", "source:"), 54: (lead, lead + "\nSource: one\n"), 55: (lead, lead + "\r")
    }
    if case in replace:
        old, new = replace[case]
        assert old in text
        text = text.replace(old, new)
    return text.encode()


def dataset(arch, case):
    table = [archive.HEADER]
    files = {}
    numbers = [3, 4] if case == 45 else [3]
    for revision in numbers:
        version = f"1:2.0-{revision}"
        items = {"one_2.0.orig.tar.xz": arch.encode()}
        if case == 2:
            items = {"one_2.0-3.tar.xz": arch.encode()}
        elif case == 3:
            items = {"one_2.0.orig.tar.gz": arch.encode(), "one_2.0-3.diff.gz": b"changes"}
        else:
            items[f"one_2.0-{revision}.debian.tar.xz"] = str(revision).encode()
        if case == 61:
            items.update({"one_2.0.orig-doc.tar.xz": b"guide", "one_2.0.orig.tar.xz.asc": b"signature"})
        desc = description(case, version, items)
        if case == 44:
            items = {}
        if case != 43:
            items[f"one_2.0-{8 if case == 42 else revision}.dsc"] = desc
        for filename, data in items.items():
            directory = "other" if case == 57 and filename.endswith(".dsc") else "one"
            url = archive.MIRROR + "debian/pool/main/o/" + directory + "/" + filename
            files[url] = data
            table.append("\t".join(("one", version, "trixie", sha256(data).hexdigest(), str(len(data)), url)))
    if case == 49:
        table.append("two\t2\ttrixie\t" + "0" * 64 + "\t1\t" + archive.MIRROR + "debian/pool/main/t/two/two_2.dsc")
    if case == 56:
        table.append(table[1])
    return files, "\n".join(table) + "\n"


def exercise(root, arch, case):
    data, table = dataset(arch, case)
    files = root / "collected"
    cache = root / "cache"
    signed = root / "indexes"
    folders = [root / "inventory"]
    selection = ["one"] if case == 49 else []

    def report(inventories, indexes, dest):
        assert indexes == signed and inventories == folders
        dest.mkdir()
        (dest / "source-files.tsv").write_text(table)
        return {"unresolved": 0}

    def copy(url, dest, limit):
        assert len(data[url]) == limit
        dest.write_bytes(data[url])

    original = source_description.check

    def compare(folder, manifest):
        if case == 48:
            dsc, = folder.rglob("*.dsc")
            dsc.unlink()
            dsc.write_bytes(b"x")
        return original(folder, manifest)

    with patch.object(archive, "build", side_effect=report), patch.object(archive, "download", side_effect=copy), \
            patch.object(source_description, "check", side_effect=compare) as check:
        if case in (58, 59):
            args = ["source-archive", "--fetch", "--check-descriptions", "--all", "--indexes", str(signed),
                    "--archive", str(files), str(folders[0])]
            with patch.object(archive, "ROOT", root), patch.object(sys, "argv", args), redirect_stdout(StringIO()):
                archive.main()
            check.assert_called_once()
            assert files.is_dir()
            return
        total, size = archive.archive(folders, signed, files, selection, True, cache,
                                      descriptions=case not in (46, 47))
        assert (total, size) == (len(data), sum(map(len, data.values())))
        if case in (46, 47):
            check.assert_not_called()
        else:
            check.assert_called_once()
        check.reset_mock()
        with patch.object(archive, "download", side_effect=AssertionError("Offline recheck")):
            assert archive.archive(folders, signed, files, selection, False, None,
                                   descriptions=case != 46) == (total, size)
        assert check.call_count == int(case != 46)


def measure(arch, scenario):
    if not 0 <= scenario <= 63:
        raise AssertionError("Unknown description scenario")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        try:
            exercise(root, arch, scenario)
        except ValueError:
            # A failed collection cannot publish a partial tree. An existing
            # archive must still be present after an offline refusal.
            assert (root / "collected").exists() == (scenario == 47)
            return 0
    return 1
