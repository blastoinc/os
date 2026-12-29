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
          ("simple-framebuffer", "r8169"), ("none", "ath9k_htc"), ("none", "ath12k_pci"),
          ("none", "rtw_8822be"), ("none", "mt7921u, rtw89_8852ce"), ("none", "mt7921u, unknown"))

# Each fixture supplies a driver, its bus, a different bus and a similar name.
RADIOS = (
    ("iwlwifi", "pci", "usb", "iwlmvm"),
    ("ath10k_pci", "pci", "usb", "ath10k_core"),
    ("ath11k_pci", "pci", "usb", "ath11k"),
    ("mt7921e", "pci", "usb", "mt7921u"),
    ("brcmfmac", "pci", "platform", "brcmfmac_wcc"),
    ("brcmfmac", "sdio", "platform", "brcmfmac_cyw"),
    ("brcmfmac", "usb", "platform", "brcmf_usbdrvr"),
    ("ath9k_htc", "usb", "pci", "ath9k_hif_usb"),
    ("ath12k_pci", "pci", "usb", "ath12k"),
    ("mt7921u", "usb", "pci", "mt7921e"),
    ("mt7925e", "pci", "usb", "mt7925_common"),
    ("rtw_8822be", "pci", "usb", "rtw88_8822be"),
    ("rtw89_8852ae", "pci", "usb", "rtw89_8852a"),
    ("rtw89_8852be", "pci", "usb", "rtw89_8852BE"),
    ("rtw89_8852ce", "pci", "usb", "rtw89_8852ce-private"),
)
BINDINGS = ("unknown", "iwlwifi", "ath10k_pci", "ath11k_pci", "mt7921e", "brcmfmac",
            "ath9k_htc", "ath12k_pci", "mt7921u", "mt7925e", "rtw_8822be",
            "rtw89_8852ae", "rtw89_8852be", "rtw89_8852ce")


def tree(root, case, radio):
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
        driver = (root if case in (19, 54) else subsystem) / "drivers" / label
        driver.parent.mkdir(parents=True, exist_ok=True)
        if case == 34:
            driver.touch()
        else:
            driver.mkdir(exist_ok=True)
        if case == 16:
            subsystem = path / "usb"
            subsystem.mkdir()

        def link(src, dest):
            src.symlink_to(os.path.relpath(dest, src.parent) if case in (36, 44) else dest)

        if case != 22:
            link(adapter / "device", dev)
        if case != 18:
            link(dev / "subsystem", subsystem)
        if case == 20:
            (dev / "driver").symlink_to("driver")
        elif case == 21:
            (dev / "driver").mkdir()
        elif case != 17:
            link((dev.parent if case in (24, 53) else dev) / "driver", driver)

    if radio is not None:
        index, variant = radio
        label, bus, wrong_bus, other = RADIOS[index]
        add("net", other if variant == 2 else label, wrong_bus if variant == 1 else bus)
    elif case <= 3:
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
    elif case in (44, 48, 51, 54):
        add("net", "ath9k_htc", "usb")
    elif case == 45:
        add("net", "rtw89_8852ce")
        add("net", "mt7921u", "usb", number=1)
    elif case == 46:
        add("net", "mt7921u", "usb")
        add("net", "PRIVATE", number=1)
    elif case == 47:
        add("net", "ath12k_pci")
        add("net", "ath12k_pci", number=1)
    elif case in (49, 50, 52, 53):
        add("net", "rtw_8822be")
    elif case == 55:
        add("drm", "rtw89_8852be")
    elif case != 30:
        add("net", {23: "PRIVATE", 25: "amdgpu", 38: "r8152"}.get(case, "iwlwifi"))
    return sysfs


def measure(arch, policy, case, *, radio=None):
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        sysfs = tree(root, case, radio)
        live = root / "live"
        vm = {31: "qemu", 32: "", 42: "vmware", 43: "PRIVATE",
              48: "qemu", 49: "vmware", 50: "PRIVATE", 51: ""}.get(case, "none")
        queries = {
            ("/usr/bin/dpkg", "--print-architecture"): arch,
            ("/usr/bin/systemd-detect-virt", "--vm"): vm,
            ("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media"): "iso9660 /dev/sr0 ro 11:0",
        }
        kind = "windows" if case in (33, 52) else "blank"
        data = guest.collect(sysfs, live, lambda *cmd: queries.pop(cmd), policy, kind=kind)
        heading, message = data.summary()
        text = data.text()
        lines = text.splitlines()
        rows = dict(data.rows())
        assert not queries and len(lines) == 7 and str(root) not in text
        assert "private" not in text.lower() and "\x1b" not in text
        assert lines[3:5] == ["Graphics | " + rows["Graphics"], "Network | " + rows["Network"]]
        assert data.disk.state == "absent" and "unverified" in data.note
        if case in (31, 42, 48, 49):
            assert lines[5].startswith("[absent] ")
        elif case in (32, 43, 50, 51):
            assert lines[5].startswith("[platform] ")
        elif case == 40:
            assert lines[5].startswith("[firmware] ") and "UEFI" in message and "unavailable" in message
        elif case in (33, 52):
            assert lines[5].startswith("[physical] ") and "disposable Windows VM" in message
            assert heading == "Use a Windows test VM"
        else:
            assert lines[5].startswith("[physical] ") and "blasto-hw" in message
            assert "Physical disk installation is unavailable" in message and heading == "Live session only"
        if radio is not None:
            assert rows["Graphics"] == "none" and kind == "blank" and vm == "none"
            return BINDINGS.index(rows["Network"])
        return LABELS.index((rows["Graphics"], rows["Network"]))
