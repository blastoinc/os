"""Measure the installed guide with native choices, fake authorization and private files."""
from contextlib import redirect_stdout
from functools import lru_cache
from io import StringIO
import os
from pathlib import Path
import pwd
import runpy
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for component in ("installer", "recovery", "apps"):
    sys.path.insert(0, str(ROOT / component))
import common_apps as apps
import common_desktop as desktop
import install
from checkpoints import Refused

with patch.object(sys, "path", sys.path.copy()):
    CLI = runpy.run_path(str(ROOT / "installer/blasto-apps"))
    HELPER = runpy.run_path(str(ROOT / "installer/install-common"))


@lru_cache(maxsize=4)
def catalog(policy, edition):
    return apps.catalog(edition, policy)


def code(plan):
    return len(plan.install) + 10 * len(plan.shortcuts)


def guide(target, policy, case, tmp):
    items = catalog(policy, "core" if case in (1, 3, 22) else "desktop")
    present = {"firefox-esr", "qterminal"}
    if case in (0, 1):
        goals = apps.activities(items)
        assert goals[0] == "browse" and goals[-1] == "all"
        return len(goals)
    if case == 2:
        browsers = apps.choices(items, "browse")
        assert [a.package for a in browsers] == ["firefox-esr", "chromium", "epiphany-browser"]
        return len(browsers)
    if case in (3, 4):
        assert case != 3 or all(not a.launcher for a in items)
        return len({a.key for a in apps.choices(items, "all")})
    if case == 5:
        other = "arm64" if target == "amd64" else "amd64"
        lines = (f"first\tinstalled\t{target}\nsecond\tinstalled\tall\nthird\tinstalled\t{other}\n"
                 f"fourth\tconfig-files\t{target}\nfifth\tunpacked\t{target}\n")
        with patch.object(subprocess, "check_output", side_effect=[target, lines]):
            state = apps.installed()
            assert state == {"first", "second"}
            return len(state)
    if 6 <= case <= 15:
        picks, pins = [
            ("vlc", ""), ("web vlc writer", ""), ("firefox", ""), ("other", ""),
            ("", ""), ("", "vlc"), ("git", "git"), ("", "firefox"),
            ("chromium", "chromium"), ("chromium", "chromium firefox"),
        ][case - 6]
        return code(apps.review(items, present, set(picks.split()), set(pins.split())))
    if 16 <= case <= 24 or case == 37:
        answers = {
            16: [""], 17: ["1", "", ""], 18: ["1", "1", "2", ""],
            19: ["1", "", "1", "yes"], 20: ["1", "2,1", "2", "y"],
            21: ["1", "1", "", "Y"], 22: ["1", "1", "y"], 23: ["9"], 24: ["1 2"],
            37: ["1", "2,1,2", "", "yes"],
        }
        output = StringIO()
        with patch.object(apps, "apply") as apply, redirect_stdout(output), \
                patch("builtins.input", side_effect=answers[case]), patch.object(apps, "installed", return_value=present):
            CLI["terminal"](items)
        assert output.getvalue().strip().startswith("What would you like to do first?")
        if not apply.called:
            return 0
        assert apply.call_count == 1
        plan, gui, _ = apply.call_args.args
        assert not gui
        if case in (20, 37):
            assert [a.key for a in plan.install] == ["chromium", "web"]
        if case == 22:
            assert plan.install[0].package == "w3m" and "shortcuts" not in output.getvalue()
        return code(plan)
    if case in (27, 28, 29, 36):
        with patch.object(install, "LIVE", tmp):
            if case == 29:
                lxqt = tmp / "base/usr/bin/startlxqt"
                lxqt.parent.mkdir(parents=True)
                lxqt.touch()
            names = set(install.installed_files({27: "preview", 36: "other"}.get(case, "owner")))
        extra = names.difference(install.REQUIRED)
        if not extra:
            return 0
        assert {"usr/bin/blasto-apps", "usr/lib/blasto/install-common", "usr/lib/blasto/common.list",
                "usr/lib/blasto/common-app", "usr/lib/blasto/common_apps.py"} <= extra
        if "etc/profile.d/blasto-apps.sh" in extra:
            assert len(extra) == 6
            return 1
        assert {"usr/lib/blasto/common_gui.py", "usr/lib/blasto/common_desktop.py",
                "usr/local/share/applications/blasto-apps.desktop", "etc/xdg/autostart/blasto-welcome.desktop"} <= extra
        return 2
    if case == 38:
        return len(apps.choices(items, "unknown"))
    if case == 39:
        picks = {a.key for a in apps.choices(items, "all") if a.package not in present}
        plan = apps.review(items, present, picks, set())
        assert not plan.shortcuts and len({a.key for a in plan.install}) == len(picks)
        return len(plan.install)
    user = SimpleNamespace(pw_name="other" if case == 31 else "blasto", pw_dir=str(tmp))
    marker = tmp / ".blasto-common-apps-seen"
    with patch.object(pwd, "getpwuid", return_value=user):
        if case in (25, 26):
            if case == 26:
                marker.symlink_to(tmp / "absent")
            visits = int(CLI["first_visit"]()) + int(CLI["first_visit"]())
            assert not (tmp / "absent").exists()
            return visits
        flag = {30: "--list", 33: "--first-login"}.get(case, "--hint")
        output = StringIO()
        with patch.object(sys, "argv", ["blasto-apps", flag]), patch.dict(os.environ, {"DISPLAY": ""}), \
                patch.object(os, "geteuid", return_value=0 if case == 35 else 1000), \
                patch.object(os, "getuid", return_value=0 if case == 35 else 1000), \
                patch.object(sys.stdin, "isatty", return_value=case != 32), redirect_stdout(output), \
                patch.object(apps, "catalog", return_value=items), patch.object(apps, "profile", return_value="desktop"), \
                patch.object(apps, "installed", return_value=present), patch.object(apps, "apply") as apply:
            CLI["main"]()
            if case == 34:
                CLI["main"]()
            assert not apply.called
        if case == 30:
            assert "Firefox ESR | firefox-esr | installed" in output.getvalue()
        elif case != 34:
            assert not marker.exists()
        return len(output.getvalue().splitlines())


def debian(target, policy, case, tmp):
    requested = HELPER["requested"]
    if case < 13:
        requests = [
            ["calculator"], ["writer", "firefox", "web"], [], ["web", "web"], ["--allow-unauthenticated"],
            ["/tmp/app.deb"], ["epiphany-browser"], ["vibe"], ["chromium"], ["w3m"], ["git"],
            [str(i) for i in range(len(apps.LABELS) + 1)], ["firefox"],
        ]
        profile = {8: "core", 9: "core", 10: "other"}.get(case, "desktop")
        packages = requested(requests[case], profile, {"firefox-esr"}, policy)
        if case in (0, 1, 9):
            assert packages == {0: ["galculator"], 1: ["libreoffice-writer", "epiphany-browser"], 9: ["w3m"]}[case]
        return len(packages)
    if case == 13:
        lines = (ROOT / "installer/common.list").read_text().splitlines()
        prefix = "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.pgp] https://deb.debian.org/"
        assert lines == [prefix + p + " main" for p in ("debian trixie", "debian trixie-updates",
                                                        "debian-security trixie-security")]
        return len(lines)
    if case in (14, 15):
        update, install_cmd = HELPER["apt_commands"](tmp, ["galculator"])
        for cmd in (update, install_cmd):
            assert cmd[0] == "/usr/bin/apt-get"
            assert {"Dir::Etc::sourcelist=/usr/lib/blasto/common.list", "Dir::Etc::sourceparts=-",
                    "Dir::State::lists=" + str(tmp / "lists"), "Dir::Cache::archives=" + str(tmp / "archives"),
                    "Acquire::AllowInsecureRepositories=false", "APT::Get::AllowUnauthenticated=false",
                    "--no-remove", "--no-install-recommends"} <= set(cmd)
        if case == 14:
            return int(update[-2:] == ["--error-on=any", "update"])
        return int(install_cmd[-3:] == ["-y", "install", "galculator"])
    hook = 'DPkg::Pre-Install-Pkgs:: "/usr/sbin/blasto-checkpoint --apt";'
    if case == 16:
        conf = (ROOT / "recovery/10blasto-checkpoint").read_text()
        return int('DPkg::Pre-Install-Pkgs {"/usr/sbin/blasto-checkpoint --apt";};' in conf)
    if case < 24 or case in (35, 36, 37):
        calls = []
        volumes = []

        def run(cmd):
            if cmd[:2] == ["btrfs", "subvolume"]:
                directory = Path(cmd[3])
                assert directory.parent == tmp and directory.name.startswith("blasto-common-")
                if cmd[2] == "create":
                    assert not calls and not volumes
                    volumes.append(directory)
                    if case == 35:
                        return 1
                    directory.mkdir()
                else:
                    assert cmd[2] == "delete" and volumes == [directory]
                    volumes.append(directory)
                    if case == 36:
                        return 1
                    shutil.rmtree(directory)
                return 0
            work, = volumes
            assert cmd[0] == "/usr/bin/apt-get" and (work / "lists/partial").is_dir()
            assert "Dir::State::lists=" + str(work / "lists") in cmd
            assert "Dir::Cache::archives=" + str(work / "archives") in cmd
            assert (work / "archives/partial").is_dir() and stat.S_IMODE(work.stat().st_mode) == 0o755
            calls.append(cmd[-1])
            if case == 37:
                raise OSError("test APT unavailable")
            return 100 if (case == 20 or (case == 21 and len(calls) == 2)) else 0

        main = HELPER["main"]
        present = {"galculator"} if case in (23, 36) else set()
        with patch.dict(main.__globals__, {"requested": lambda *a: ["galculator"], "run": run, "CACHE": tmp}), \
                patch.object(os, "getuid", return_value=int(case == 19)), patch.object(os, "geteuid", return_value=0), \
                patch.object(os, "umask"), patch.object(os, "access", return_value=True), \
                patch.object(Path, "is_file", return_value=case != 18), \
                patch.object(subprocess, "check_output", return_value="" if case == 17 else hook), \
                patch.object(apps, "installed", side_effect=[set(), present]):
            try:
                result = main(["calculator"])
            except apps.Problem:
                assert not calls and not volumes
                raise
            except OSError:
                assert case == 37 and calls == ["update"] and len(volumes) == 2
                return int(not volumes[0].exists())
        if case == 35:
            assert not calls and len(volumes) == 1
        else:
            assert calls == (["update"] if case == 20 else ["update", "galculator"])
            assert len(volumes) == 2 and volumes[0].exists() == (case == 36)
        return result or 1

    items = catalog(policy, "desktop")
    plan = (apps.review(items, {"firefox-esr"}, set(), {"firefox"}) if case == 26 else
            apps.review(items, set(), {"calculator"}, {"calculator"}))
    gui = case not in (24, 34)
    outcome = {27: 126, 28: 127, 29: 20, 30: 21, 31: 22, 38: 23, 39: 24}.get(case, 0)
    state = set() if case == 32 else {"firefox-esr", "galculator"}
    with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=outcome)) as auth, \
            patch.object(apps, "installed", return_value=state), patch.object(desktop, "add_shortcuts") as place, \
            patch.object(os, "geteuid", return_value=0 if case == 33 else os.getuid()):
        try:
            apps.apply(plan, gui, lambda _: None)
        except apps.Problem as error:
            if case in (38, 39):
                assert "cache" in str(error)
            assert not place.called
            raise
        if case == 26:
            assert not auth.called
        else:
            prefix = ["/usr/bin/pkexec"] if gui else ["/usr/bin/sudo", "--"]
            assert auth.call_args.args == (prefix + ["/usr/lib/blasto/install-common", "calculator"],)
            assert auth.call_args.kwargs["stdin"] == (subprocess.DEVNULL if gui else None)
        place.assert_called_once_with(plan.shortcuts)
        return 1


def shortcuts(target, policy, case, tmp):
    app = apps.lookup("desktop", "firefox", policy)
    home, system = tmp / "home", tmp / "usr"
    home.mkdir(mode=0o700)
    system.mkdir(mode=0o755)
    directory = {1: home / "Travail" / "Bureau", 7: home, 8: tmp / "other", 9: home / ".." / "other",
                 10: Path("relative"), 11: home / "link" / "Desktop"}.get(case, home / "Desktop")
    target = system / app.launcher
    data = b"[Desktop Entry]\nType=Application\nName=Sample\nExec=sample\n"
    target.write_bytes({20: b"", 21: data.ljust(524289), 22: b"[Desktop Entry]\nType=Link\n",
                        23: b"Type=Application\n", 25: data.ljust(524288)}.get(case, data))
    target.chmod({18: 0o666, 27: 0o664}.get(case, 0o644))
    if case in (11, 12):
        (home / "link" if case == 11 else directory).symlink_to(tmp)
    elif case == 13:
        directory.mkdir()
        directory.chmod(0o777)
    elif case in (16, 17):
        original = (system if case == 16 else tmp) / "original"
        target.rename(original)
        target.symlink_to(original)
    elif case in (24, 28):
        target.unlink()
        if case == 24:
            os.mkfifo(target)
    dest = directory / app.launcher
    if case in (3, 4, 5, 6, 26):
        directory.mkdir()
        if case == 5:
            dest.symlink_to(target)
        elif case == 6:
            dest.mkdir()
        elif case == 26:
            os.mkfifo(dest)
        else:
            dest.write_bytes(b"mine" if case == 3 else data)
            dest.chmod(0o600)
    try:
        payload = desktop.launcher(target, system, os.geteuid() + int(case == 19))
        with desktop.user_directory(home, directory) as fd:
            name = {14: "../firefox.desktop", 15: "other.sh"}.get(case, app.launcher)
            desktop.place(fd, name, payload)
            if case == 2:
                desktop.place(fd, name, payload)
    finally:
        assert not list(home.rglob(".blasto-*"))
        if case == 3:
            assert dest.read_bytes() == b"mine"
        if case == 4:
            assert not os.access(dest, os.X_OK)
        if case == 5:
            assert dest.is_symlink()
        if case == 26:
            assert dest.is_fifo()
    return int(dest.read_bytes() == target.read_bytes() and stat.S_IMODE(dest.stat().st_mode) == 0o700)


def measure(target, policy, group, case):
    policy[0] = shutil.which(policy[0]) or policy[0]
    check = {"guide": guide, "debian": debian, "shortcuts": shortcuts}[group]
    with TemporaryDirectory() as tmp:
        try:
            return check(target, tuple(policy), case, Path(tmp))
        except (apps.Problem, Refused):
            return 0
        except OSError:
            if group == "shortcuts" and case in (11, 12, 28):
                return 0
            raise
