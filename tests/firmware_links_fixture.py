"""Check exact firmware pairs in signed packages, including the local reader."""
import csv
from pathlib import Path
import posixpath
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cypress_fixture import exercise
from firmware_fixture import FW, RESULT, ROOT

COUNTS = {
    "iwlwifi": 63,
    "atheros": 49,
    "brcm80211": 2,
    "mediatek": 12,
    "realtek": 16,
}
CASES = (
    "save",
    "lookup",
    "regular",
    "target-first",
    "dot",
    "changed",
    "parent",
    "slash",
    "same-location",
    "different-suffix",
    "other-package",
    "no-link",
    "hardlink",
    "empty-target",
    "no-target",
    "chain",
    "hard-target",
    "duplicate",
    "duplicate-target",
    "no-notice",
    "linked-notice",
    "empty-notice",
    "dup-notice",
    "no-owner",
    "other-owner",
    "two-owners",
    "dup-owner",
    "source-dup",
    "bad-package",
    "bad-blob",
    "bad-local",
    "bad-contents",
    "other-cpu",
    "symlink",
    "local-bad-link",
    "local-missing",
    "local-owner",
)
NATIVE = ("prepare", "verify", "lookup", "count", "wrong", "install")


def table():
    with (ROOT / "evidence/drivers/firmware-links.csv").open() as fp:
        files = list(csv.DictReader(fp))
    pairs = {(r["package"], r["request"]): (r["link_text"], r["target"]) for r in files}
    assert len(files) == len(pairs) == sum(COUNTS.values())
    assert pairs == FW["PACKAGE_LINKS"]
    assert pairs.keys().isdisjoint(FW["ALIASES"])
    for (pkg, name), (text, target) in pairs.items():
        assert name not in FW["BRCM_BOARDS"] and FW["request"](name) not in FW["BRCM_PAIRS"]
        # Independently check the recorded spelling against the target column.
        # The reader never resolves or normalizes the archive's link.
        assert posixpath.normpath(posixpath.join(posixpath.dirname(name), text)) == target
        assert (pkg, target) not in pairs and FW["request"](target)
    return files


def native(cpu, index):
    group, variant = divmod(index, len(NATIVE))
    kind, mode = list(COUNTS)[group], NATIVE[variant]
    pkg = "firmware-" + kind
    if mode == "wrong":
        packages = ("iwlwifi", "atheros", "ath9k-htc", "brcm80211", "mediatek", "realtek")
        owners = ["firmware-" + name for name in packages if name != kind]
    else:
        owners = [pkg]
    count = 2 if mode == "count" else 1
    request = "verify" if mode in ("wrong", "count") else mode
    decisions = [FW["decision"](cpu, request, count, p, kind + "-pair") for p in owners]
    assert len(set(decisions)) == 1
    return RESULT.index(decisions[0])


def measure(cpu, program, kind, scenario):
    files = table()
    with patch.dict(FW["decision"].__globals__, POLICY=program):
        if kind == "policy":
            return native(cpu, scenario)
        if kind == "checks":
            case = CASES[scenario]
            row = files[0]
            if case == "same-location":
                row = next(r for r in files if r["link_text"].startswith("../"))
        else:
            selected = [r for r in files if r["package"] == "firmware-" + kind]
            assert len(selected) == COUNTS[kind]
            case = "unlisted" if scenario == len(selected) else "offline"
            row = selected[0] if case == "unlisted" else selected[scenario]

        name, dest = row["request"], row["target"]
        pkg, link = row["package"], row["link_text"]
        if case in ("unlisted", "different-suffix"):
            name += ".other" if case == "unlisted" else "-001"
            assert (pkg, name) not in FW["PACKAGE_LINKS"]
            case = "offline"
        if case in ("dot", "changed", "parent", "same-location"):
            link = {"dot": "./" + link, "changed": link + ".new", "parent": "../" + link,
                    "same-location": link.replace("../", ".././", 1)}[case]
            assert link != row["link_text"]
            case = "offline"

        observed = []
        decide = FW["decision"]

        def watch(*args):
            observed.append(args)
            return decide(*args)

        with TemporaryDirectory() as folder, patch.dict(FW["resolve"].__globals__, decision=watch):
            result = exercise(Path(folder).resolve(), cpu, case, name, dest, link_text=link, source=pkg)
        if kind != "checks" and scenario < COUNTS[kind]:
            assert observed == [(cpu, mode, 1, pkg, payload)
                                for mode in ("prepare", "verify")
                                for payload in ("pending", kind + "-pair")]
        return result
