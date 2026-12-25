"""Exercise the login helper on synthetic guest devices without changing a desktop."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def measure(target, scenario):
    assert target in ("amd64", "arm64")
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)
        sysfs, proc, home = base / "sys", base / "proc", base / "home"
        ps = sysfs / "class/power_supply"
        lid = proc / "acpi/button/lid"
        if scenario != 12:
            (sysfs / "class").mkdir(parents=True)
        if scenario != 13:
            (proc / "self").mkdir(parents=True)
        if scenario not in (12, 21):
            ps.mkdir()
        if scenario not in (13, 21):
            lid.mkdir(parents=True)
        home.mkdir()
        machine = {
            1: "kvm", 2: "vmware", 3: "parallels", 4: "microsoft", 5: "oracle",
            6: "none", 7: "unknown", 8: "",
        }.get(scenario, "qemu")
        args = [machine, sysfs, proc]
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
        if scenario in (9, 11):
            (ps / ("BAT0" if scenario == 9 else "AC")).mkdir()
        elif scenario == 10:
            (lid / "LID0").mkdir()
        elif scenario == 14:
            ps.rmdir()
            ps.touch()
        elif scenario in (15, 16):
            device = base / "battery"
            if scenario == 16:
                device.mkdir()
            (ps / "BAT0").symlink_to(device)
        elif scenario in (17, 18, 19, 25):
            config = home / (".config" if scenario != 18 else "My preferences")
            if scenario == 18:
                env["XDG_CONFIG_HOME"] = str(config)
            prefs = config / "lxqt/lxqt-powermanagement.conf"
            prefs.parent.mkdir(parents=True)
            if scenario == 19:
                prefs.symlink_to(base / "absent")
            elif scenario == 25:
                prefs.write_text("[General]\n__userfile__=true\n")
            else:
                prefs.write_text("[General]\nenableBatteryWatcher=true\n")
        elif scenario == 20:
            env["XDG_CONFIG_DIRS"] = "/test/system settings:/etc/xdg"
        elif scenario == 22:
            args = []
        elif scenario == 24:
            assert (ROOT / "desktop/vm-power.conf").read_text().splitlines() == [
                "[General]", "runCheckLevel=1", "enableBatteryWatcher=false",
                "enableLidWatcher=false", "enableIdlenessWatcher=true",
            ]

        def run():
            result = subprocess.run(["/bin/sh", ROOT / "desktop/vm-power", *args],
                                    cwd=base, env=env, capture_output=True, text=True, timeout=5)
            assert not result.stderr and result.returncode in (0, 1)
            if result.returncode:
                assert not result.stdout
                return 0
            dirs = env.get("XDG_CONFIG_DIRS", "/etc:/etc/xdg:/usr/share")
            assert result.stdout == dirs + ":/usr/share/blasto/vm-defaults\n"
            return 1

        def contents():
            return {path.relative_to(home): os.readlink(path) if path.is_symlink()
                    else path.read_bytes() if path.is_file() else None for path in home.rglob("*")}

        before = contents()
        if scenario == 23:
            assert run() == 1
            (ps / "BAT0").mkdir()
        answer = run()
        assert before == contents()
        return answer
