"""Measure the live driver labels against isolated sysfs layouts and native policy."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import guest_report as guest


LABELS = (("none", "none"), ("i915", "none"), ("xe", "none"), ("amdgpu", "none"),
          ("nouveau", "none"), ("none", "iwlwifi"), ("none", "ath10k_pci"), ("none", "ath11k_pci"),
          ("none", "mt7921e"), ("none", "igb"), ("none", "igc"), ("none", "brcmfmac"), ("none", "r8152"),
          ("unknown", "none"), ("none", "unknown"), ("amdgpu, i915", "igc, iwlwifi"),
          ("none", "iwlwifi, unknown"), ("unknown", "unknown"), ("amdgpu", "brcmfmac"),
          ("simple-framebuffer", "r8169"))


def tree(root, case):
    sysfs = root / "sys"
    for path in ("block/sr0", "class/net/lo", "class/drm/card0-HDMI-A-1", "class/graphics"):
        (sysfs / path).mkdir(parents=True)
    if case != 40:
        (sysfs / "firmware/efi").mkdir(parents=True)

    def add(category, label, bus="pci", number=0):
        name = f"card{number}" if category == "drm" else f"private{number}"
        adapter = sysfs / "class" / category / name
        if case == 39:
            adapter = sysfs / "class/drm/card0-HDMI-A-1"
        adapter.mkdir(exist_ok=True)
        base = root if case == 14 else sysfs / "devices"
        dev = base / name / "PRIVATE"
        dev.mkdir(parents=True)
        path = root / "bus" if case == 35 else sysfs / "bus"
        subsystem = path / bus
        driver = (root if case == 19 else subsystem) / "drivers" / label
        driver.parent.mkdir(parents=True, exist_ok=True)
        if case == 34:
            driver.touch()
        else:
            driver.mkdir(exist_ok=True)
        if case == 16:
            subsystem = path / "usb"
            subsystem.mkdir()

        def link(src, dest):
            src.symlink_to(os.path.relpath(dest, src.parent) if case == 36 else dest)

        if case != 22:
            link(adapter / "device", dev)
        if case != 18:
            link(dev / "subsystem", subsystem)
        if case == 20:
            (dev / "driver").symlink_to("driver")
        elif case == 21:
            (dev / "driver").mkdir()
        elif case != 17:
            link((dev.parent if case == 24 else dev) / "driver", driver)

    if case <= 3:
        add("drm", ("i915", "xe", "amdgpu", "nouveau")[case], number=21 if case == 1 else 0)
    elif case <= 10:
        add("net", ("iwlwifi", "ath10k_pci", "ath11k_pci", "mt7921e", "igb", "igc", "brcmfmac")[case - 4])
    elif case in (11, 12, 13):
        add("net", "r8152" if case == 13 else "brcmfmac", "sdio" if case == 11 else "usb")
    elif case in (14, 15, 26, 37, 39):
        add("drm", {26: "iwlwifi", 37: "PRIVATE\x1b[2J"}.get(case, "amdgpu"), "usb" if case == 15 else "pci")
    elif case in (27, 28, 29):
        add("net", "iwlwifi")
        add("net", {27: "iwlwifi", 28: "igc", 29: "PRIVATE"}[case], number=1)
        if case == 28:
            add("drm", "i915")
            add("drm", "amdgpu", number=1)
    elif case in (31, 32, 33, 42, 43):
        add("drm", "amdgpu")
        add("net", "brcmfmac", "sdio")
    elif case == 41:
        add("drm", "simple-framebuffer", "platform")
        add("net", "r8169")
    elif case != 30:
        add("net", {23: "PRIVATE", 25: "amdgpu", 38: "r8152"}.get(case, "iwlwifi"))
    return sysfs


def measure(arch, policy, case):
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        sysfs = tree(root, case)
        live = root / "live"
        vm = {31: "qemu", 32: "", 42: "vmware", 43: "PRIVATE"}.get(case, "none")
        queries = {
            ("/usr/bin/dpkg", "--print-architecture"): arch,
            ("/usr/bin/systemd-detect-virt", "--vm"): vm,
            ("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media"): "iso9660 /dev/sr0 ro 11:0",
        }
        kind = "windows" if case == 33 else "blank"
        data = guest.collect(sysfs, live, lambda *cmd: queries.pop(cmd), policy, kind=kind)
        heading, message = data.summary()
        text = data.text()
        lines = text.splitlines()
        rows = dict(data.rows())
        assert not queries and len(lines) == 7 and str(root) not in text
        assert "private" not in text.lower() and "\x1b" not in text
        assert lines[3:5] == ["Graphics | " + rows["Graphics"], "Network | " + rows["Network"]]
        assert data.disk.state == "absent" and "unverified" in data.note
        if case in (31, 42):
            assert lines[5].startswith("[absent] ")
        elif case in (32, 43):
            assert lines[5].startswith("[platform] ")
        elif case == 40:
            assert lines[5].startswith("[firmware] ") and "UEFI" in message and "unavailable" in message
        elif case == 33:
            assert lines[5].startswith("[physical] ") and "disposable Windows VM" in message
            assert heading == "Use a Windows test VM"
        else:
            assert lines[5].startswith("[physical] ") and "blasto-hw" in message
            assert "Physical disk installation is unavailable" in message and heading == "Live session only"
        return LABELS.index((rows["Graphics"], rows["Network"]))
