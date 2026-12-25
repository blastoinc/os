"""Exercise installer decisions and helper boundaries. Never format or open a disk."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import secrets
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from setup_fixture import ROOT, Refused
import home_bundle_fixture
import home_choice
import home_setup
import install
import owner

MIB = 1048576


def policy(case):
    secret = secrets.token_hex(72)
    login = secrets.token_hex(16)
    size = {1: 12287, 3: 131072, 4: 131073, 17: 12290}.get(case, 12288)
    count = {15: 2, 16: 4}.get(case, 3)
    mode = "review" if case in (0, 1, 14) else "preview" if case == 8 else "owner"
    value = {0: "", 1: "", 2: secret[:15], 3: secret[:128], 5: secret[:14],
             6: secret[:129], 7: login, 9: " " + secret[:32], 10: secret[:32] + "é",
             11: secret[:24] + "\n", 12: False, 13: ""}.get(case, secret[:32])
    real = subprocess.check_output

    def call(argv, **kwargs):
        assert len(argv) == len(home_choice.POLICY) + 5 and argv[-5] == mode
        assert argv[-1] in {"absent", "invalid", "reused", "separate"}
        assert all(str(v).isdigit() for v in argv[-4:-1])
        assert kwargs["stdin"] == subprocess.DEVNULL
        return real(argv, **kwargs)

    with patch.object(subprocess, "check_output", side_effect=call):
        try:
            result = home_choice.select(size * MIB, count, mode, value, login)
        except ValueError as exc:
            assert login not in str(exc) and secret[:12] not in str(exc)
            return 0
    assert result.system_mib == size * 2 // 3
    assert secret[:12] not in repr(result) and login not in repr(result)
    plan = install.partition_table(result)
    assert f"size={result.system_mib * 2048}, type=L, name=BLASTO-SYSTEM" in plan
    assert plan.count("name=BLASTO-HOME") == 1
    assert "BLASTO-HOME" not in install.partition_table(None)
    return 1 if mode == "review" else 2


def packages(arch, case, work):
    media = work / "media"
    media.mkdir()
    service = work / "service"
    service.mkdir()
    helper = service / "cryptsetup"
    helper.write_text("fixture")
    (service / "libcryptsetup.so.12").write_text("fixture")
    rows, versions = home_bundle_fixture.example(work, media, arch,
                                                 {28: 12, 29: 13, 30: 14, 31: 15}.get(case, 0))
    index = service / "home.SHA256SUMS"
    content = "".join(f"{digest}  {filename}\n" for digest, filename, _ in rows)
    archive = media / rows[0][1]
    if case == 20:
        content = content.replace(arch, "i386")
    if case == 21:
        content += content
    if case == 22:
        content = content.splitlines()[0]
    if case == 23:
        archive.write_bytes(b"changed")
    if case == 24:
        archive.symlink_to(archive.rename(work / "data"))
    if case == 25:
        helper.symlink_to(helper.rename(work / "original"))
    if case == 26:
        content += "x" * 4097
    if case != 27:
        index.write_text(content)
    with patch.object(home_setup, "MEDIA", media), patch.object(home_setup, "SERVICE", service):
        if case in (18, 27):
            return {None: 0, 8192: 1}[home_setup.offer(arch, 12288 * MIB)]
        try:
            found = home_setup.packages(arch)
        except (OSError, ValueError, Refused):
            return 0
        assert {name: item.version for name, item in found.items()} == versions
        assert all(item.arch == arch for item in found.values())
        return 3


def dispatch(case):
    service = runpy.run_path(str(ROOT / "installer/action"))["dispatch"]
    login, unlock = secrets.token_hex(16), secrets.token_hex(20)
    disk = SimpleNamespace(confirmation="INSTALL vda 12345678", name="vda", size=12288 * MIB)
    request = {"action": "install", "confirmation": disk.confirmation + " HOME",
               "apps": {}, "trial": False, "encrypted": True, "unlock": unlock,
               "account": {"mode": "owner", "password": login}}
    if case == 33:
        request["confirmation"] = disk.confirmation
    if case == 34:
        request["account"] = {"mode": "preview", "password": ""}
    if case == 35:
        del request["unlock"]
    if case == 36:
        request["encrypted"] = False
    if case == 37:
        request["unlock"] = login
    if case == 38:
        request["path"] = "/unexpected"
    if case == 39:
        request["encrypted"] = 1
    if case in (40, 41):
        request["action"] = "preview" if case == 40 else "restore"
        del request["account"]
        if case == 41:
            del request["unlock"]
    if case == 44:
        request["action"] = "preview"
        request["confirmation"] = ""
        del request["account"], request["unlock"]
    calls = []

    def accepted(confirmation, progress, apps, trial, account, engine, *, secure, development):
        assert not development
        assert confirmation == disk.confirmation and not apps and not trial and not engine
        assert secure.password == unlock and account.password == login
        calls.append(secure.system_mib)
        return "fixture"

    stream = StringIO()
    with patch.dict(service.__globals__, {"install": accepted}), redirect_stdout(stream):
        try:
            service(request, disk, windows=case in (44, 45))
        except (Refused, ValueError) as exc:
            assert not calls and unlock not in str(exc) and login not in str(exc)
            if case in (44, 45):
                assert "blank virtual disk" in str(exc)
            return 0
    assert json.loads(stream.getvalue()) == {"installed": "vda", "checkpoint": "fixture", "windows": False}
    assert calls == [8192]
    return 4


def exercise(arch, case):
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    with patch.object(home_choice, "POLICY", (*prefix, ROOT / f"out/home-action-{arch}")), \
            patch.object(owner, "POLICY", (*prefix, ROOT / f"out/account-action-{arch}")):
        if case < 18:
            return policy(case)
        if case < 32:
            with TemporaryDirectory() as folder:
                return packages(arch, case, Path(folder))
        if case < 42 or case in (44, 45):
            return dispatch(case)
        if case == 46:
            try:
                install.populate(*([None] * 8), secure=object(), windows=object())
            except Refused as exc:
                assert "blank virtual disk" in str(exc)
                return 0
            raise AssertionError("Conflicting target modes accepted")
        if case in (47, 48):
            script, option = ("build-iso", "--windows-kit") if case == 47 else ("iso", "--windows")
            result = subprocess.run([ROOT / "scripts" / script, arch, "desktop", option],
                                    env={**os.environ, "BLASTO_INCLUDE_ENCRYPTION": "1"},
                                    capture_output=True, text=True, timeout=10)
            message = "Use standard media" if case == 47 else "blank virtual disk"
            assert result.returncode == 2 and message in result.stderr
            return 0
        secret = secrets.token_hex(20)

        def simulate(argv, **kwargs):
            assert secret not in repr(argv) and secret not in repr(kwargs["env"])
            assert kwargs["input"] == secret.encode("ascii")
            assert kwargs["stderr"] == kwargs["stdout"] == subprocess.DEVNULL
            return SimpleNamespace(returncode=1 if case == 43 else 0)

        with patch.object(subprocess, "run", side_effect=simulate):
            try:
                home_setup.crypt("open", password=secret)
            except Refused as exc:
                assert secret not in str(exc)
                return 0
        return 4
