"""Add launchers as the signed-in user, only after explicit per-app consent."""
from contextlib import contextmanager
import os
from pathlib import Path
import pwd
import re
import secrets
import stat
import subprocess

from common_apps import Problem, require

FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def user_directory(home, directory):
    require(directory.is_absolute() and directory != home and directory.is_relative_to(home)
            and ".." not in directory.parts, "Choose a desktop folder inside your home directory.")
    fd = os.open(home, FLAGS)
    try:
        for part in directory.relative_to(home).parts:
            require(os.fstat(fd).st_uid == os.geteuid(), "The folder belongs to someone else.")
            try:
                os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            new = os.open(part, FLAGS, dir_fd=fd)
            os.close(fd)
            fd = new
        info = os.fstat(fd)
        require(info.st_uid == os.geteuid() and not info.st_mode & stat.S_IWOTH,
                "The desktop folder is shared or belongs to someone else.")
        yield fd
    finally:
        os.close(fd)


def launcher(path, system=Path("/usr"), owner=0):
    # Some trusted Debian launchers are symlinks into /usr/lib/libreoffice.
    target = path.resolve(strict=True)
    require(target.is_relative_to(system), "Unexpected location for the app launcher.")
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == owner and not info.st_mode & 0o022
                and 0 < info.st_size <= 512 * 1024, "Check the system app launcher.")
        data = stream.read(512 * 1024 + 1)
    require(len(data) == info.st_size and b"[Desktop Entry]" in data.splitlines()
            and b"Type=Application" in data.splitlines(), "Invalid app launcher.")
    return data


def place(fd, name, data):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+\.desktop", name), "Invalid desktop filename.")
    temp = ".blasto-" + secrets.token_hex(12)
    out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    try:
        with os.fdopen(out, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o700)
        try:
            os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        except FileExistsError:
            # A retry may encounter our own unchanged shortcut. Keep every
            # existing file, even when it has been edited or is a symlink.
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            valid = (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and
                     info.st_mode & stat.S_IXUSR and info.st_size == len(data))
            if valid:
                src = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(src, "rb") as stream:
                    valid = os.path.samestat(info, os.fstat(src)) and stream.read(len(data) + 1) == data
            require(valid, "A different file already uses that name.")
    finally:
        os.unlink(temp, dir_fd=fd)


def add_shortcuts(apps):
    require(os.getuid() == os.geteuid() != 0, "Use your own account for desktop shortcuts.")
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    result = subprocess.check_output(["/usr/bin/xdg-user-dir", "DESKTOP"], text=True,
                                     stdin=subprocess.DEVNULL, timeout=10).removesuffix("\n")
    failed = []
    with user_directory(home, Path(result)) as fd:
        for app in apps:
            try:
                data = launcher(Path("/usr/share/applications") / app.launcher)
                place(fd, app.launcher, data)
            except (OSError, Problem, RuntimeError):
                failed.append(app.title)
    require(not failed, "Could not add these shortcuts. Check your desktop folder for existing files. "
            + ", ".join(failed))
