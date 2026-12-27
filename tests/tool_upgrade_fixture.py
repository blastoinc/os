"""Exercise the tool-upgrade guards with isolated test files and no guest or host changes."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory, TemporaryFile
from unittest.mock import patch

import tool_upgrade as host
import upgrade_guest as guest


def media(arch, case):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        image = folder / "update.iso"
        image.write_bytes(b"fixture")
        digest = host.sha(image)
        if case == 37:
            image.write_bytes(b"changed")
        elif case == 38:
            actual = folder / "other"
            image.rename(actual)
            image.symlink_to(actual)
        elif case == 39:
            image.unlink()
        elif case == 40:
            folder = folder / "a,b"
            folder.mkdir()
            image.rename(folder / image.name)
        if case <= 40:
            args = host.drive(folder, digest)
            return int("readonly=on,file=" + str(image) in args[1] and args[3].endswith("serial=BLASTO-UPDATE"))

        vm = runpy.run_path(str(host.TESTS / "install-vm.py"))
        # Stand in for the guest and firmware. Inspect the exact isolated command.
        (folder / "vars.fd").touch()
        with TemporaryFile() as channel, patch("subprocess.Popen") as start:
            vm["launch"](arch, "desktop" if case == 43 else "core", folder, case == 42, channel,
                         network=["-nic", "user" if case == 44 else "none"],
                         usb=case == 45, kernel_media=case == 46, docker_media=case == 47,
                         controller="nvme" if case == 48 else None, windows=case == 49, tool_digest=digest)
            args = start.call_args.args[0]
        return int(args[args.index("-nic") + 1] == "none" and args[-4:] == host.drive(folder, digest)
                   and not any("media=cdrom" in s for s in args))


def measure(arch, case):
    other = "arm64" if arch == "amd64" else "amd64"
    old, new = "0.6.1-1", "0.6.2-1"
    try:
        if case <= 14:
            hashes = ["f" * 64] * 5
            if case == 12:
                hashes[-1] = "g" * 64
            elif case == 13:
                hashes.pop()
            tools = [other if case == 9 else arch, "bad" if case == 14 else new, *hashes]
            phase = host.PHASES[case] if case < 5 else "repair" if case == 5 else "installed"
            host.validate(tools, arch, phase, "desktop" if case == 6 else "core",
                          "internet" if case == 7 else "offline", case != 8, case != 10, case == 11)
        elif case <= 30:
            old = {24: new, 25: "0.6.3-1", 26: "invalid", 30: "0.6.2~rc1-1"}.get(case, old)
            suffix = f"({new} Blasto OS:trixie [{arch}])"
            first = f"Inst blasto-hw [{old}] {suffix}\n"
            second = f"Conf blasto-hw {suffix}\n"
            plan = first + second
            changed = {16: plan.replace(arch, other), 17: first + second.replace(arch, other),
                       18: plan.replace("Blasto OS", "Other"), 19: plan.replace("trixie", "unknown"),
                       20: first, 21: plan + "Remv another\n", 22: plan + "Purg another\n",
                       23: plan + "Inst another\n", 27: plan.replace(old, "0.6.1-2"),
                       28: first + second.replace(new, "0.6.2-2"), 29: plan.replace("blasto-hw", "other")}
            guest.plan(changed.get(case, plan), arch, old, new)
        elif case <= 35:
            key = "20261226T102200Z-111111aaaaaa"
            line = f"Blasto checkpoint {key} verified (estimate 64 MiB)\n"
            log = {32: "", 33: line + line, 34: line.replace(key, "unknown")}.get(case, line)
            if case != 35:
                log += f"Setting up blasto-hw ({new}) ..."
            return int(guest.checkpoint(log, new) == key)
        elif case <= 49:
            return media(arch, case)
        elif case <= 53:
            records = {"/usr/bin/blasto-status": ["file", 493, "d" * 64],
                       "/usr/bin/blasto-plan": ["link", "../lib/blasto/install"]}
            digest = guest.fingerprint(records)
            if case == 50:
                records = dict(reversed(list(records.items())))
            elif case == 51:
                records["/usr/bin/blasto-status"][1] = 420
            elif case == 52:
                records["/usr/bin/blasto-status"][2] = "e" * 64
            else:
                records["/usr/bin/blasto-plan"][1] += ".another"
            return int(guest.fingerprint(records) == digest)
        else:
            raise AssertionError("Unknown tool upgrade test")
    except ValueError:
        return 0
    return 1
