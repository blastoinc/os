"""Reproduce noncommercial signed inputs. No network, accounts or product code."""
from pathlib import Path
import os
import shutil
import subprocess

from stack_fixture import FIXTURES, sample, stack

PUBLISHER = FIXTURES / "feed-publisher.asc"
CLIENTS = ("vibe", "bots", "pulse", "command-center", "node")


def installer(root, arch):
    source = root / "package"
    meta = source / "DEBIAN"
    meta.mkdir(parents=True)
    (meta / "control").write_text(f"""Package: stack-installer
Version: 1
Architecture: {arch}
Installed-Size: 2
Depends: libnotify4, libnss3
Maintainer: Fixture only <test@example.invalid>
Description: Blasto OS integration test. No real service installer.
""")
    cli = source / "usr/bin/blasto-stack"
    cli.parent.mkdir(parents=True)
    cli.write_text("""#!/bin/sh
set -eu
[ "$(id -u)" -ne 0 ] && [ "$#" = 1 ] || exit 2
result="$HOME/.blasto-test-result"
if [ "$1" = show ]; then
    [ ! -t 0 ] && [ ! -t 1 ] && [ ! -t 2 ] || exit 2
    echo BLASTO_FIXTURE_PRIVATE
    echo BLASTO_FIXTURE_DIAGNOSTIC >&2
    [ -d "$result" ] || exit 1
    exit 0
fi
[ "$1" = install ] || exit 2
echo BLASTO_TEST_STACK_PROMPT
read -r reply
if [ "$reply" = signup-only ]; then
    echo BLASTO_TEST_HANDOFF
    exit 0
fi
[ "$reply" = fixture-only ] || exit 1
mkdir "$result"
echo BLASTO_TEST_STACK_OK
""")
    for path in (source, *source.rglob("*")):
        path.chmod(0o755 if path.is_dir() or path == cli else 0o644)
        os.utime(path, (1756728000, 1756728000))
    file = root / f"stack-installer_{arch}.deb"
    subprocess.run(["dpkg-deb", "-Znone", "--root-owner-group", "--build", source, file],
                   env=dict(os.environ, SOURCE_DATE_EPOCH="1756728000"), check=True,
                   stdout=subprocess.DEVNULL)
    shutil.rmtree(source)
    return file


def unsigned(root, arch):
    root.mkdir()
    archives = [installer(root, arch), *(sample(root, arch, product) for product in CLIENTS)]
    return "".join(stack.checksum(file) + "  " + file.name + "\n" for file in archives)


def fixture(root, arch):
    unsigned(root, arch)
    shutil.copyfile(FIXTURES / ("feed-" + arch + ".asc"), root / "InRelease")
