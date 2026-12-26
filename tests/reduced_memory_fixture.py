"""Exercise the real offline launch arguments and the workload result parser."""
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

import reduced_memory as workload

LAUNCH = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))["launch"]


def launch(arch, case):
    profile = "desktop" if case in (1, 3) else "core"
    if case == 15:
        profile = "other"
    options = {
        5: {"usb": True}, 6: {"network": ["-nic", "user"]}, 7: {"swap": True},
        8: {"windows": True}, 9: {"docker_media": True}, 10: {"kernel_media": True},
        11: {"controller": "scsi"}, 12: {"product_server": "standin"},
        13: {"restore_disk": "other"}, 14: {"desktop_disk": True},
    }
    with tempfile.TemporaryDirectory() as tmp, patch("subprocess.Popen") as start, patch.dict(os.environ):
        folder = Path(tmp)
        variables = folder / "vars.fd"
        variables.touch()
        with variables.open("rb") as channel:
            try:
                LAUNCH(arch, profile, folder, case in (2, 4), channel,
                       reduced=case not in (2, 3), **options.get(case, {}))
            except ValueError:
                start.assert_not_called()
                return 0
        start.assert_called_once()
        args = start.call_args.args[0]
        if (args.count("-m") != 1 or args.count("-nic") != 1 or args[args.index("-nic")+1] != "none"
                or "-netdev" in args or any("netdev=" in x for x in args)):
            raise RuntimeError("Unexpected device configuration")
        return {"512": 1, "1024": 2, "2560": 3}[args[args.index("-m")+1]]


def exercise(arch, case):
    if case < 16:
        return launch(arch, case)
    desktop = case in (17, 19, 30)
    profile = "desktop" if desktop else "core"
    boot = 2 if case in (18, 19) else 1
    fields = [
        f"LOW_BEGIN {profile} {boot}", "LOW_TOTAL 988000" if desktop else "LOW_TOTAL 480000",
        "LOW_FILES_READY", "LOW_TOUCH 262144" if desktop else "LOW_TOUCH 131072",
        "LOW_AVAILABLE 160000", "LOW_MEMORY_OK",
    ]
    if desktop:
        fields.append("LOW_BROWSER_OK")
    fields.extend(["LOW_KILLS 0", "LOW_SWAP 0", "LOW_WORK_OK"])
    replacements = {
        20: (-2, "LOW_SWAP 2048"), 21: (-3, "LOW_KILLS 1"),
        22: (3, "LOW_TOUCH 131071"), 23: (1, "LOW_TOTAL 2400000"),
        24: (1, "LOW_TOTAL 393215"), 25: (4, "LOW_AVAILABLE 0"),
        26: (4, "LOW_AVAILABLE 480000"), 27: (0, "LOW_BEGIN core 2"),
        34: (-2, "LOW_SWAP -1"), 35: (0, "LOW_BEGIN desktop 1"),
        36: (1, "LOW_TOTAL 393216"), 37: (1, "LOW_TOTAL 524288"),
        38: (0, "LOW_BEGIN core 3"), 39: (4, "LOW_AVAILABLE 00001"),
    }
    if case in replacements:
        position, value = replacements[case]
        fields[position] = value
    if case == 28:
        fields[2:4] = reversed(fields[2:4])
    if case == 29:
        fields.insert(1, fields[1])
    if case == 30:
        fields.remove("LOW_BROWSER_OK")
    if case == 31:
        fields.insert(6, "LOW_BROWSER_OK")
    if case == 32:
        fields.pop()
    if case == 33:
        fields.insert(-1, "LOW_TEST_ERROR line 4")
    if case == 38:
        boot = 3
    serial = "boot\n" + "\r\n".join(fields) + "\r\n"
    try:
        observed = workload.read(profile, boot, serial)
        if case >= 40:
            first = {"workload": observed}
            second = {"workload": workload.read(profile, 2, serial.replace("core 1", "core 2"))}
            samples = {40: [first, second], 41: [first], 42: [first, {}],
                       43: [first, second, second], 44: [first, first],
                       45: [second, first], 46: [first, {"workload": {"boot": 2, "profile": "desktop"}}]}[case]
            report = workload.report(profile, samples)
            if report["memory_MiB"] != 512 or len(report["samples"]) != 2:
                raise RuntimeError("Bad workload report")
            return 7
    except ValueError:
        return 0
    if observed["swap_after_KiB"]:
        return 6
    return {131072: 4, 262144: 5}[observed["touched_KiB"]]
