"""Check a closed list of wireless aliases with the signed archive fixture."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cypress_fixture import BRCM, exercise
from firmware_fixture import FW, RESULT, ROOT

ATHEROS = "firmware-atheros"
CASES = (
    "regular",
    "regular-board",
    "target-first",
    "wrong-relative",
    "dot",
    "other-file",
    "other-board",
    "unlisted",
    "unlisted-board",
    "other-package",
    "no-target",
    "empty-target",
    "chain",
    "duplicate-target",
    "no-owner",
    "other-owner",
    "dup-owner",
    "bad-package",
    "no-notice",
    "native-prepare",
    "native-verify",
    "native-lookup",
    "native-count",
    "native-wrong",
    "native-other",
)


def measure(cpu, program, scenario):
    with (ROOT / "evidence/drivers/firmware-aliases.csv").open() as fp:
        files = list(csv.DictReader(fp))
    assert len(files) == len(FW["ALIASES"]) == 39
    assert FW["ALIASES"] == {(d["package"], d["request"]): (d["link_text"], d["target"]) for d in files}
    assert sum(f["package"] == ATHEROS for f in files) == 4
    case = "offline" if scenario < 39 else CASES[scenario - 39]
    with patch.dict(FW["decision"].__globals__, POLICY=program):
        if case.startswith("native-"):
            mode = {"native-lookup": "lookup", "native-prepare": "prepare"}.get(case, "verify")
            pkg = {"native-wrong": BRCM, "native-other": "firmware-ath9k-htc"}.get(case, ATHEROS)
            count = 2 if case == "native-count" else 1
            return RESULT.index(FW["decision"](cpu, mode, count, pkg, "ath11k-pair"))

        row = files[scenario] if scenario < 39 else files[-1 if case.endswith("-board") or case == "dot" else 0]
        name, dest, link = row["request"], row["target"], row["link_text"]
        if case in ("unlisted", "unlisted-board"):
            name = name.replace("amss.bin", "other.bin").replace("rock960", "rock961")
            assert (row["package"], name) not in FW["ALIASES"]
            case = "offline"
        elif case in ("dot", "other-file", "other-board"):
            link = {"dot": "./" + link, "other-file": "../hw2.0/m3.bin",
                    "other-board": "brcmfmac43430-sdio.AP6212.txt"}[case]
            assert link != row["link_text"]
            case = "offline"
        elif case == "regular-board":
            case = "regular"
        with TemporaryDirectory() as folder:
            return exercise(Path(folder).resolve(), cpu, case, name, dest, link_text=link, source=row["package"])
