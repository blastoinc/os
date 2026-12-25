"""Test the native account rules and offline setup on temporary files only."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import owner


def exercise(arch, scenario):
    command = [str(ROOT / "out" / f"account-action-{arch}")]
    if arch == "arm64":
        command = ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu"), *command]
    sample = secrets.token_urlsafe(120)
    mode = "preview" if scenario in (1, 2) else "owner"
    values = {
        1: "", 3: "", 4: sample[:14], 5: sample[:15], 6: sample[:128],
        7: sample[:129], 8: "é" * 127 + "X", 9: "é" * 128, 10: " " * 15,
        11: sample[:16] + "\n", 12: sample[:16] + "\x00", 13: sample[:18] + "\r",
        14: 1701, 15: sample[:12] + " α β ",
    }
    value = {"mode": mode, "password": values.get(scenario, sample[:25])}
    if scenario == 16:
        value["mode"] = "root"
    if scenario == 17:
        value["id"] = 0
    if scenario == 18:
        del value["mode"]

    def native(args, **kwargs):
        assert args[:len(command)] == command
        assert args[len(command)] in ("owner", "preview")
        assert all(field.isdigit() for field in args[-3:-1]) and args[-1] in ("empty", "text", "invalid")
        return subprocess.check_output(args, **kwargs)

    with patch.object(owner, "POLICY", command), patch.object(
            owner, "subprocess", SimpleNamespace(check_output=native, DEVNULL=subprocess.DEVNULL)):
        try:
            account = owner.check(value)
        except ValueError:
            return 0
    assert not account.password or account.password not in repr(account)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        etc = root / "etc"
        etc.mkdir()
        (etc / "passwd").write_text("blasto:x:1000:1000::/home/blasto:/bin/bash\n")
        (etc / "group").write_text("sudo:x:27:" + ("blasto" if scenario == 20 else "") + "\n")
        (etc / "shadow").write_text("root:*:::::::\nblasto:!:::::::\n")
        service = "serial-getty@" + {"amd64": "ttyS0", "arm64": "ttyAMA0"}[arch]
        entries = [etc / "systemd/system" / (name + ".service.d/preview.conf")
                   for name in (service, "getty@tty1")]
        for entry in entries:
            entry.parent.mkdir(parents=True)
            entry.write_text("ExecStart=-/sbin/agetty --autologin blasto --noclear %I linux\n")
        if scenario == 19:
            entries[1].write_text("unexpected")
        called = []

        def offline(args, **kwargs):
            # Never invoke a host account tool.
            called.append(args[0])
            assert account.password and all(account.password not in str(arg) for arg in args)
            assert all(not entry.exists() for entry in entries)
            if args[0] == "chpasswd":
                assert args == ["chpasswd", "--root", root]
                assert kwargs["input"] == ("blasto:" + account.password + "\n").encode()
                if scenario != 21:
                    (etc / "shadow").write_text("root:*:::::::\nblasto:fixture:::::::\n")
                return SimpleNamespace(returncode=int(scenario == 21))
            assert args == ["usermod", "--root", root, "-aG", "sudo", "blasto"]
            assert not owner.locked(root, "blasto")
            if scenario != 22:
                (etc / "group").write_text("sudo:x:27:blasto\n")

        with patch.object(owner, "subprocess", SimpleNamespace(run=offline, DEVNULL=subprocess.DEVNULL)):
            try:
                owner.configure(root, account, arch)
            except ValueError:
                if scenario in (19, 20):
                    assert not called
                if scenario == 21:
                    assert called == ["chpasswd"]
                return 0
        if account.mode == "preview":
            assert not called and not owner.admin(root) and owner.locked(root, "blasto")
            assert all(entry.is_file() for entry in entries)
            return 1
        assert called == ["chpasswd", "usermod"] and owner.admin(root) and owner.locked(root, "root")
        return 2
