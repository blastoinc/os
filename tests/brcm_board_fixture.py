"""Exercise the exact Debian board requests through the collector and compiled policy."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cypress_fixture import BRCM, exercise
from firmware_fixture import FW, PKG, RESULT, ROOT

CASES = (
    "lookup",
    "save",
    "target-first",
    "board-package",
    "source-dup",
    "no-owner",
    "other-owner",
    "two-owners",
    "dup-owner",
    "no-link",
    "no-target",
    "empty-target",
    "chain",
    "hardlink",
    "hard-target",
    "duplicate",
    "duplicate-target",
    "slash",
    "wrong-relative",
    "wrong-case",
    "dot",
    "parent",
    "other-file",
    "regular",
    "unexpected-link",
    "bad-blob",
    "no-notice",
    "bad-local",
    "other-cpu",
    "local-owner",
    "unlisted",
    "space",
    "tab",
    "path",
    "native-lookup",
    "native-prepare",
    "native-verify",
    "native-wrong",
    "native-count",
)


def measure(cpu, program, scenario):
    with (ROOT / "evidence/drivers/broadcom-boards.csv").open() as fp:
        boards = list(csv.DictReader(fp))
    assert len(boards) == 9
    assert FW["BRCM_BOARDS"] == {b["request"]: b["link_text"] or None for b in boards}
    with patch.dict(FW["decision"].__globals__, POLICY=program):
        if scenario < len(boards):
            board = boards[scenario]
            case = "offline" if board["archive_type"] == "symlink" else "regular"
        else:
            case = CASES[scenario - len(boards)]
            board = boards[0] if case in ("unexpected-link", "bad-blob") else boards[5]
        if case.startswith("native-"):
            mode = {"native-lookup": "lookup", "native-prepare": "prepare"}.get(case, "verify")
            pkg = PKG if case == "native-wrong" else BRCM
            count = 2 if case == "native-count" else 1
            return RESULT.index(FW["decision"](cpu, mode, count, pkg, "board-request"))
        name = board["request"]
        invalid = {"space": name.replace(" ", "  ", 1), "tab": name.replace(" ", "\t", 1),
                   "unlisted": name.replace("Model B", "Model A"), "path": "brcm/../" + name}
        if case in invalid:
            with patch.dict(FW["resolve"].__globals__, fetch=None):
                try:
                    FW["resolve"](cpu, invalid[case], "lookup")
                except ValueError:
                    return RESULT.index("refuse")
            raise AssertionError("Invalid board name reached the index")
        dest = "brcm/" + boards[5]["link_text"]
        sibling = boards[5]["link_text"]
        link = {"wrong-case": sibling.upper(), "dot": "./" + sibling,
                "parent": "../" + dest, "other-file": sibling.replace("4-model-b", "3-model-b")}.get(case, sibling)
        # Use the common signed-archive fixture. A changed link must preserve the
        # actual sibling and index, so only its text can explain the rejection.
        if case in ("dot", "wrong-case", "parent", "other-file"):
            case = "offline"
        with TemporaryDirectory() as temporary:
            return exercise(Path(temporary).resolve(), cpu, case, name, dest, link_text=link)
