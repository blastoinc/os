"""Offline examples for the separate app disc and the installed app picker."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import hyperv_app_disc as media
import hyperv_apps as apps
from hyperv_console_fixture import Serial, TOKEN
import hyperv_install as setup
import hyperv_local_fixture as host
import hyperv_local_live as live
from hyperv_local_live_fixture import COUNT, ENV, NAME, checksum_of_original


def disc(n):
    if n == 2:
        media.entries("i386")
        return
    cpu = "arm64" if n in (1, 4) else "amd64"
    release, index, package = media.entries(cpu)
    assert release == "dists/trixie/InRelease"
    assert index == "dists/trixie/main/binary-" + cpu + "/Packages.xz"
    assert package == "pool/main/h/htop/htop_3.4.1-5_" + cpu + ".deb"
    if n in (3, 4):
        for path in (release, index, package):
            with patch.object(media.subprocess, "check_output", return_value=b"result") as get:
                assert media.download(path) == b"result"
            args = get.call_args.args[0]
            assert args[:2] == ["curl", "-q"] and args[-1] == "https://deb.debian.org/debian/" + path
            assert args[args.index("--proto") + 1] == args[args.index("--proto-redir") + 1] == "=https"
            assert args[args.index("--max-filesize") + 1] == str(media.PINS[path][0])
        return
    if n == 5:
        media.verify("dists/testing/InRelease", b"test")
        return
    files = {release: b"release", index: b"packages", package: b"package"}
    pins = {p: (len(v), sha256(v).hexdigest()) for p, v in files.items()}
    actual = files.copy()
    if 6 <= n <= 8:
        path = (release, index, package)[n - 6]
        actual[path] = b"!" + files[path][1:]
    if n == 9:
        actual[package] = files[package][:-1]
    if n == 10:
        actual[index] = files[index] + b"!"
    if n == 11:
        actual[index] = files[package]

    def record(args, stdout, **kwargs):
        assert args[:-1] == ["xorriso", "-as", "mkisofs", "-quiet", "-r", "-V", "BLASTOAPPS"]
        directory = Path(args[-1])
        alias = str(Path(index).parent / "by-hash/SHA256" / pins[index][1])
        mounted = {p.relative_to(directory).as_posix(): p.read_bytes()
                   for p in directory.rglob("*") if p.is_file()}
        assert mounted == {**files, alias: files[index]}
        assert (directory / index).samefile(directory / alias)
        stdout.truncate({16: 9 * 1024**2 - 1, 17: 21 * 1024**2 + 1, 18: 21 * 1024**2}.get(n, 9 * 1024**2))

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        output = folder / ("os.iso" if n == 12 else "apps.iso")
        if n == 14:
            output.write_bytes(b"old")
        if n == 15:
            output.symlink_to("other")
        with patch.object(media, "PINS", pins), patch.object(media.os, "geteuid", return_value=0 if n == 13 else 1000), \
                patch.object(media.subprocess, "run", record):
            try:
                size, digest = media.build(output, cpu, actual.__getitem__)
            except FileExistsError:
                assert n in (14, 15) and not (folder / "other").exists()
                assert output.is_symlink() if n == 15 else output.read_bytes() == b"old"
                raise ValueError("Refused to overwrite an output")
            except ValueError:
                if n < 16:
                    assert not list(folder.iterdir())
                raise
            assert size == output.stat().st_size and digest == sha256(output.read_bytes()).hexdigest()
            assert list(folder.iterdir()) == [output]


def image(scenario):
    try:
        disc(scenario)
    except ValueError:
        return 0
    return 1


PROMPT = b"\r\nblasto@blasto:~$ "
FIRST = b"20261225T103015Z-111111111111"
SECOND = b"20261225T111215Z-222222222222"
CHECKPOINT = b"Blasto checkpoint " + SECOND + b" verified (estimate 401 MiB)\r\n"


def check(tag):
    return b"\r\nHV_" + tag + b"_" + TOKEN + PROMPT


def menu(*, accepted):
    title = b"Code and use the terminal"
    number = b"12" if accepted else b"5"
    name = b"htop (htop)"
    package = b"4" if accepted else b"7"
    return (b"What would you like to do first?\r\n  1. Read\r\n  " + number + b". " + title
            + b"\r\nChoose one number, or press Enter to skip > \r\n  " + package + b". " + name +
            b"\r\nApp numbers, separated by spaces, or Enter for none > \r\n"
            b"Apply these choices? [y/N] " + (b"\r\n" + CHECKPOINT + b"Your apps are ready.\r\n" if accepted else b"")
            + b"Run blasto-apps any time to choose more apps." + PROMPT)


def interrupted_menu(accepted, where, interruption, sent):
    # Keep the rest of the transcript valid. A conflict must end the
    # transaction before the test answers another question.
    script = menu(accepted=accepted)
    assert script.count(where) == 1
    for width in (1, 4096):
        wire = Serial(0)
        wire.inbox = BytesIO(script.replace(where, interruption + b"\r\n" + where))
        wire.read = lambda size: wire.inbox.read(min(width, size))
        status = StringIO()
        session = setup.InstallConsole(setup.SerialPort(wire, "installed", status), TOKEN)
        session.apps = True
        with patch.object(setup.time, "sleep"):
            try:
                apps.choose(session, accepted)
            except ValueError as exc:
                assert str(exc) in ("Guest check failed.", "Unexpected app menu response.")
                assert wire.sent.count(b"\n") == sent
                if sent < 4:
                    assert b"\nyes\n" not in wire.sent
            else:
                raise AssertionError("Answered a damaged app menu")


def picker(n):
    if n in (30, 31):
        setup.trial(None, "install", b"hidden", None, desktop=n == 30, apps=True if n == 30 else 1)
        return
    changed = n in (1, 26, 28, 43)
    restored = n in (2, 27, 29, 44)
    phase = "unchanged" if changed else "restored" if restored else "installed"
    script = check(b"ORIGINAL")
    if changed:
        script += check(b"PRESENT")
    elif restored:
        script += check(b"RESTORED")
    else:
        script += (check(b"DISC") + check(b"SELECT") + check(b"ABSENT") + menu(accepted=False) +
                   check(b"CANCELLED") + menu(accepted=True) + check(b"PRESENT") + check(b"DETACH"))
    tags = [b"ORIGINAL", b"DISC", b"SELECT", b"ABSENT", b"CANCELLED", b"PRESENT", b"DETACH"]
    if 3 <= n <= 9:
        script = script.replace(check(tags[n - 3]), b"")
    if n == 10:
        phase = "install"
    if n == 11:
        script = script.replace(b"  5. Code", b"  5. Build")
    if n == 12:
        script = script.replace(b"  7. htop", b"  7. top")
    if n == 13:
        script = script.replace(b"  4. htop", b"  4. htop (htop)\r\n  2. htop")
    if n == 14:
        script = script.replace(b"  12. Code", b"  12. Code and use the terminal\r\n  7. Code")
    if n == 15:
        script = script.replace(b"Apply these choices? [y/N] ", b"Unknown.")
    if n == 16:
        script = script.replace(b"Your apps are ready.", b"Error")
    if n == 17:
        script = script.replace(CHECKPOINT, b"")
    if n == 18:
        script = script.replace(SECOND, FIRST)
    if n == 19:
        script = script.replace(CHECKPOINT, CHECKPOINT * 2)
    if n == 20:
        script = script.replace(CHECKPOINT, b"BLASTO_TEST_FAILED\r\n" + CHECKPOINT)
    if n == 21:
        script = script.replace(SECOND, b"other")
    if n == 22:
        script = script.replace(b"Run blasto-apps any time", b"Error")
    if n == 23:
        script = script.replace(check(b"CANCELLED"), b"HV_FAILURE\r\n" + check(b"CANCELLED"))
    if n == 24:
        script = script.replace(check(b"PRESENT"), check(b"DETACH"))
    if n == 26:
        script = script.replace(check(b"PRESENT"), check(b"RESTORED"))
    if n == 27:
        script = script.replace(check(b"RESTORED"), check(b"PRESENT"))
    if n == 28:
        script = script.replace(TOKEN, b"b" * 32)
    if n == 29:
        script = script.rstrip(b" ")
    if n in (32, 33, 34):
        endings = {32: b"\n", 33: b"\r\r\n", 34: b"\r\r\r\n"}
        script = script.replace(CHECKPOINT, CHECKPOINT[:-2] + endings[n])
    # Leave the valid reply in place behind each unexpected message. The
    # reader must fail at the first conflict without sending another command.
    stale = b"\r\nHV_CANCELLED_" + b"b" * 32 + b"\r\n"
    extra = {
        37: (b"CANCELLED", PROMPT),
        38: (b"CANCELLED", b"\r\n> "),
        39: (b"CANCELLED", stale),
        42: (b"PRESENT", check(b"DETACH")),
        43: (b"PRESENT", check(b"CANCELLED")),
        44: (b"RESTORED", b"\r\nHV_RESTORED_" + b"b" * 32 + b"\r\r\n"),
        46: (b"DISC", check(b"ORIGINAL")),
        47: (b"CANCELLED", b"\r\n\x1b[?2004hblasto@blasto:~$ "),
    }
    interruptions = {
        23: (True, b"Your apps are ready.", b"\r\nHV_FAILURE", 4),
        37: (False, b"What would", PROMPT, 1),
        38: (True, b"Choose one number", b"\r\n> ", 1),
        39: (False, b"App numbers", stale, 2),
        41: (True, b"Run blasto-apps", check(b"PRESENT"), 4),
        47: (True, b"Apply these choices?", extra[47][1], 3),
    }
    if n in interruptions:
        interrupted_menu(*interruptions[n])
    conflict = None
    if n in extra:
        label, message = extra[n]
        script = script.replace(check(label), message + check(label))
        conflict = label.decode() + "-reply-order"
    if n in (40, 45):
        label = b"CANCELLED" if n == 40 else b"ORIGINAL"
        duplicate = check(label)
        if n == 45:
            duplicate = duplicate.replace(PROMPT, b"\r" + PROMPT)
        script = script.replace(check(label), check(label).removesuffix(PROMPT) + duplicate)
        conflict = label.decode() + "-prompt-order"
    if n == 41:
        end = b"Run blasto-apps any time to choose more apps."
        script = script.replace(end, end + check(b"PRESENT"), 1)
        conflict = "apps-prompt-order"
    if n == 48:
        script = script.replace(b"\r\n", b"\n")
    wire = Serial(0)
    wire.inbox = BytesIO(script)
    if n in (35, 36):
        wire.read = lambda size: wire.inbox.read(1 if n == 35 else size)
    status = StringIO()
    session = setup.InstallConsole(setup.SerialPort(wire, phase, status), TOKEN)
    session.apps = True
    delays = []
    with patch.object(setup.time, "sleep", delays.append):
        try:
            key = apps.verify(session, phase, FIRST if n != 25 else b"bad")
        except ValueError:
            if conflict:
                hints = status.getvalue().encode()
                assert setup.failure_hint(hints) == "Last installation step " + phase + " " + conflict
                if n in (37, 38, 39, 40, 41, 47):
                    assert wire.sent.count(b"blasto-apps --cli") == 1 and b"\nyes\n" not in wire.sent
            raise
    assert delays == [0.010, 0.090] * len(wire.sent)
    events = status.getvalue().encode().splitlines()
    assert events and all(line in setup.SIGNALS for line in events)
    assert not any(TOKEN in line or b"htop" in line for line in events)
    assert key == (FIRST if changed or restored else SECOND)
    assert not session.buffer and not wire.inbox.read()
    if changed or restored:
        assert b"blasto-apps --cli" not in wire.sent and b"mount --bind" not in wire.sent
    else:
        actions = [b"ro,nodev,nosuid,noexec", b"signed-by=/usr/share/keyrings/debian-archive-keyring.pgp",
                   b"file:///run/blasto-disc trixie main", b"mount --bind",
                   b"\n5\n7\n\n", b"\n12\n4\nyes\n", b"dpkg --verify htop",
                   b"umount /usr/lib/blasto/common.list", b"umount /run/blasto-disc"]
        positions = [wire.sent.index(step) for step in actions]
        assert len(set(positions)) == len(actions) and positions == sorted(positions)
        assert wire.sent.count(b"blasto-apps --cli") == 2 and wire.sent.count(b"\nyes\n") == 1
        assert b"trusted=" not in wire.sent and b"unauthenticated" not in wire.sent


def measure(scenario):
    try:
        picker(scenario)
    except ValueError:
        return 0
    return 1


def handoff(n):
    env = dict(ENV, BLASTO_WINDOWS_CHECK="core-app")
    length = 9 << 20
    seal = sha256(bytes(length)).hexdigest()
    reply = f"{length} {seal}\n".encode("ascii")
    if n == 38:
        reply = reply + b"extra\n"
    if n == 39:
        reply = reply.upper()
    if n in (40, 41):
        reply = f"{length - 1 if n == 40 else (21 << 20) + 1} {seal}\n".encode("ascii")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        calls = []

        def copy(name, path):
            assert name == NAME and path.parent == folder
            calls.append(path.name)
            with path.open("xb") as stream:
                if path.name == "apps.iso":
                    stream.truncate(length)
                    if n == 42:
                        stream.write(b"x")
                else:
                    assert path.name == live.ISO
                    stream.seek(16 * 2048)
                    stream.write(b"\x01CD001\x01")
                    stream.seek(16 * 2048 + 40)
                    stream.write(b"BLASTO_LIVE_" + b"F0" * 10)
                    stream.truncate(COUNT)

        def produce(args, source, timeout):
            assert calls == [live.ISO] and timeout <= 600
            assert args[:6] == ["--distribution", NAME, "--user", "builder", "--exec", "/usr/bin/env"]
            assert args[6:] == ["-i", "HOME=/home/builder", "PATH=/usr/bin:/bin", "LC_ALL=C",
                                "/usr/bin/python3", "-IB", "-"]
            assert b"from hyperv_app_disc import build" in source
            assert b"build(Path('/home/builder/source/out/apps.iso'), 'amd64')" in source
            return reply

        def git(args, **kwargs):
            if args == ["git", "rev-parse", "HEAD"]:
                return env["GITHUB_SHA"] + "\n"
            assert args == ["git", "status", "--porcelain"]
            return b""

        def power(directory, trial):
            assert directory == folder and trial == "core-app" and calls == [live.ISO, "apps.iso"]
            calls.append("run")
            if n == 44:
                with boot.apps.open("r+b") as stream:
                    stream.write(b"a")

        boot = live.Boot(folder, live.selection(env))
        with patch.dict("os.environ", env, clear=True), patch.object(live, "power", power), \
                patch.object(live.host, "wsl", produce), patch.object(live, "copy", copy), \
                patch.object(live.host, "registered", return_value=[]), \
                patch.object(live.subprocess, "check_output", git), redirect_stdout(StringIO()):
            boot.save(NAME, COUNT, checksum_of_original(COUNT))
            if n == 43:
                with boot.apps.open("r+b") as stream:
                    stream.write(b"b")
            if n == 45:
                boot.apps.unlink()
            if n == 46:
                boot.note.write_bytes(b"{}")
            if n == 47:
                (folder / "user.iso").touch()
            boot.start()
        assert calls == [live.ISO, "apps.iso", "run"]


def replies(n):
    phases = [b"install", b"installed", b"unchanged", b"recover", b"restored"]
    rows = []
    for i in (1, 2):
        for phase in phases:
            if phase in (b"installed", b"unchanged", b"restored"):
                rows.append(b"Verified the installed app state.")
            rows.append(b"Verified Core " + phase + b" and guest shutdown in 18 ms.")
        rows.extend([b"Verified the disposable VHDX after recovery.", b"Removed the temporary Core VM.",
                     b"Verified the unchanged Core ISO.", b"Verified the unchanged Debian test DVD.",
                     f"Removed the temporary files for guest {i}.".encode()])
    if 49 <= n <= 61:
        rows.pop(n - 49)
    if n == 62:
        del rows[13:]
    if n == 63:
        rows.pop()
    if n == 64:
        rows[1], rows[2] = rows[2], rows[1]
    if n == 65:
        rows.append(rows[-1])
    if n == 66:
        rows[0] = rows[0].replace(b"Core", b"Desktop")
    if n == 67:
        rows[0] = rows[0].replace(b"18", b"0")
    if n == 68:
        rows.insert(1, b"Verified the installed Desktop session and retained Firefox shortcut.")
    if n == 69:
        rows.insert(2, rows[2])
    if n == 70:
        rows[13:] = rows[:13]
    with redirect_stdout(StringIO()) as output:
        live.replies([b"private payload", *rows], "core-install" if n == 71 else "core-app")
    assert output.getvalue().encode().splitlines() == rows


def trial(case):
    scenario = 32 + case
    try:
        if scenario == 32:
            host.workflow()
            assert live.selection(dict(ENV, BLASTO_WINDOWS_CHECK="core-app"))["trial"] == "core-app"
        elif scenario == 33:
            host.lifecycle(68)
        elif scenario == 34:
            live.selection(dict(ENV, BLASTO_WINDOWS_CHECK="core-app", BLASTO_TRIAL="core-live"))
        elif scenario == 35:
            live.selection(dict(ENV, BLASTO_WINDOWS_CHECK="desktop-app"))
        elif scenario == 36:
            live.disc("other", Path("apps.iso"))
        elif scenario < 48:
            handoff(scenario)
        else:
            replies(scenario)
    except ValueError:
        return 0
    return 1
