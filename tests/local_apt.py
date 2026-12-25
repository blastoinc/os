"""Run APT and dpkg against an unprivileged database with only data packages."""
from dataclasses import replace
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from setup_fixture import package, ROOT


def exercise(arch, multiple):
    if os.geteuid() == 0:
        raise ValueError("Use an unprivileged account to test APT.")
    with TemporaryDirectory() as work, patch.object(sys, "path", sys.path.copy()):
        tmp = Path(work)
        root, staging = tmp / "system", tmp / "staging"
        db = root / "var/lib/dpkg"
        db.mkdir(parents=True)
        status = db / "status"
        status.touch()
        (root / "var/lib/apt").mkdir()
        (root / "var/log/apt").mkdir(parents=True)
        (root / "var/cache/apt/archives/partial").mkdir(parents=True)
        staging.mkdir()
        if arch != subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip():
            subprocess.run(["dpkg", "--force-not-root", f"--root={root}", "--add-architecture", arch],
                           check=True, capture_output=True)
        files = {}
        for name in (("vibe-desktop", "pulse-desktop") if multiple else ("vibe-desktop",)):
            item = package(tmp, staging, name, arch)
            files[name] = replace(item, file=item.file.rename(staging / (item.digest + ".deb")))
        config = tmp / "apt.conf"
        config.write_text(f'''Dir::Etc::main "/dev/null";
Dir::Etc::parts "{tmp}/empty";
Dir::State "{root}/var/lib/apt";
Dir::State::status "{status}";
Dir::Log "{root}/var/log/apt";
Dir::Cache "{root}/var/cache/apt";
APT::Architecture "{arch}";
DPkg::Options:: "--force-not-root";
DPkg::Options:: "--root={root}";
DPkg::Options:: "--log={tmp}/dpkg.log";
DPkg::Use-Pty "false";
''')
        (tmp / "empty").mkdir()
        program = runpy.run_path(str(ROOT / "installer/blasto-products"))
        apt = program["apt"]
        real = subprocess.run

        def invoke(command, **kwargs):
            # Only replace the privileged namespace entry. Both APT phases
            # operate on disposable state with no sources or host hooks.
            if "--simulate" not in command:
                assert command[:3] == ["unshare", "--net", "--"]
                command = command[3:]
            assert command[0] == "apt-get" and all(str(path.file) in map(str, command) for path in files.values())
            kwargs.update(env=dict(kwargs["env"], APT_CONFIG=str(config)), cwd=tmp,
                          capture_output=True, text=True)
            return real(command, **kwargs)

        with patch.object(subprocess, "run", invoke):
            apt(files, staging, arch)
        assert (root / "usr/share/blasto-test").is_dir()
        for name in files:
            assert (root / "usr/share/blasto-test" / name).read_text() == name
        return len(files)
