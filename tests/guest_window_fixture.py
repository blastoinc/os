"""Measure the common CLI and graphical view of read-only live guest data."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import guest_report as guest


TITLES = ("", "Preview the installation", "Compare the Windows reservation", "Check the Windows disk",
          "This disk has partitions", "No virtual disk found", "Check the disk model",
          "More than one disk found", "Check the firmware", "Check the VM settings",
          "Live session only", "Use a Windows test VM")


def measure(arch, policy, case):
    with TemporaryDirectory() as temp:
        root = Path(temp)
        vm = {1: "parallels", 2: "vmware", 3: "microsoft", 4: "oracle", 5: "kvm",
              6: "none", 7: "unlisted", 14: "vmware", 36: "none"}.get(case, "qemu")
        machine = {1: "Parallels", 2: "VMware", 3: "Hyper-V", 4: "VirtualBox", 5: "KVM",
                   6: "No VM detected", 7: "VM unknown", 14: "VMware", 36: "No VM detected"}.get(case, "QEMU")
        if case != 8:
            (root / "firmware/efi").mkdir(parents=True)
        desktop = case != 23
        if desktop:
            app = root / "base/usr/bin/startlxqt"
            app.parent.mkdir(parents=True)
            app.touch()
        kind = "windows" if 16 <= case <= 21 or case == 36 else "blank"
        state = {9: "absent", 10: "multiple", 11: "occupied", 12: "readonly", 13: "removable", 14: "model",
                 15: "unknown", 16: "occupied", 18: "occupied", 19: "absent", 20: "multiple",
                 21: "removable"}.get(case, "candidate")
        disk = guest.Storage(state, "nvme", 32769 if case == 2 else 32768, 4096 if case in (18, 22) else 512)
        if state in ("multiple", "absent", "unknown"):
            disk = guest.Storage(state)
        elif case == 0:
            disk = guest.Storage(state, "virtio_blk", 32768, 512)
        display = "efi-framebuffer" if case == 1 else "virtio_gpu"

        def observe(command, *args):
            return {"/usr/bin/dpkg": arch, "/usr/bin/systemd-detect-virt": vm,
                    "/usr/bin/findmnt": "iso9660 /dev/sr0 ro 11:0"}[command]

        with patch.object(guest, "storage", return_value=disk), \
                patch.object(guest, "graphics", return_value=display), \
                patch.object(guest, "drivers", return_value="virtio_net"):
            data = guest.collect(root, root, observe, policy, kind=kind)
            cli = guest.report(root, root, observe, policy, kind=kind)
        assert cli == data.text() and len(cli.splitlines()) == 7
        rows = dict(data.rows())
        assert list(rows) == ["Guest", "Boot", "Disk", "Graphics", "Network"]
        profile = "Desktop" if desktop else "Core"
        assert rows["Guest"] == f"Blasto OS {profile} · {arch} · {machine}"
        assert rows["Graphics"] == display and rows["Network"] == "virtio_net"
        state_label = {"candidate": "No partitions seen", "model": "Model unconfirmed",
                       "removable": "Removable", "readonly": "Read-only", "occupied": "Partitions found"}
        if state in state_label:
            capacity = "32769 MiB" if case == 2 else "32 GiB"
            driver = "VirtIO block" if case == 0 else "NVMe"
            sector = 4096 if case in (18, 22) else 512
            assert rows["Disk"] == f"{state_label[state]} · {driver} · {capacity} · {sector}-byte sectors"
            assert f" | {disk.bus} | {disk.mib} MiB | {sector} byte sectors" in cli
        else:
            assert rows["Disk"] == {
                "unknown": "State unknown · Driver unknown · Size unknown · Sector size unknown",
                "multiple": "Multiple targets detected", "absent": "No target detected",
            }[state]
            assert f"Disk | {state} | unknown | unknown size | unknown sectors" in cli
        assert rows["Boot"].startswith("unknown" if case == 8 else "UEFI")
        assert rows["Boot"].endswith("Windows dual boot" if kind == "windows" else "standard setup")
        assert "read-only ISO" in rows["Boot"] and cli.endswith(data.note)
        if 24 <= case <= 35:
            invalid = {
                24: "", 25: "plain", 26: "[unknown]", 27: "[preview] ",
                28: "[preview] line\nline", 29: "[preview] \x1b[2J",
                30: "[Windows] wrong case", 31: "[windows] wrong installer",
                32: "[reservation] wrong installer", 33: "[preview] wrong installer",
                34: "[occupied] wrong installer", 35: "[preview] wrong marker",
            }
            marker = "windows" if case in (33, 34) else "invalid" if case == 35 else "blank"
            data = replace(data, action=invalid[case], kind=marker)
        try:
            heading, detail = data.summary()
        except ValueError:
            return 0
        assert data.action.endswith("] " + detail)
        return TITLES.index(heading)
