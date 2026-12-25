"""Create the fixed local login on an installed system. Passwords stay off argv."""
from dataclasses import dataclass, field
import subprocess

POLICY = ("/usr/lib/blasto/account-action",)
PROMPT = "Use 15 to 128 printable characters, up to 255 UTF-8 bytes."


@dataclass(frozen=True)
class Account:
    mode: str
    password: str = field(repr=False)


def check(value):
    if (type(value) is not dict or set(value) != {"mode", "password"}
            or type(value["password"]) is not str or value["mode"] not in ("owner", "preview")):
        raise ValueError("Choose a local account.")
    password = value["password"]
    kind = ("empty" if not password else "text" if password.isprintable()
            and password.strip() else "invalid")
    encoded = len(password.encode("utf-8", errors="replace"))
    decision = subprocess.check_output(
        [*POLICY, value["mode"], str(len(password)), str(encoded), kind],
        text=True, timeout=10, stdin=subprocess.DEVNULL).strip()
    if decision != {"owner": "password-admin", "preview": "locked-preview"}[value["mode"]]:
        raise ValueError(PROMPT if value["mode"] == "owner" else "Preview accounts cannot have a password.")
    return Account(value["mode"], password)


def record(root, table, name):
    with (root / "etc" / table).open() as entries:
        rows = [line.rstrip("\n").split(":") for line in entries if line.startswith(name + ":")]
    if len(rows) != 1:
        raise ValueError("Unexpected system account database.")
    return rows[0]


def locked(root, user):
    return record(root, "shadow", user)[1].startswith(("!", "*"))


def admin(root):
    return "blasto" in record(root, "group", "sudo")[3].split(",")


def configure(root, account, arch):
    """Operate only on the newly populated offline system before its first snapshot."""
    entry = record(root, "passwd", "blasto")
    if (len(entry) != 7 or int(entry[2]) < 1000 or entry[5] != "/home/blasto"
            or not locked(root, "root") or not locked(root, "blasto") or admin(root)):
        raise ValueError("Unexpected initial account state.")
    if account.mode == "preview" and not account.password:
        return
    if account.mode != "owner" or not account.password:
        raise ValueError("No local administrator selected.")
    port = {"amd64": "ttyS0", "arm64": "ttyAMA0"}[arch]
    for service in ("getty@tty1", "serial-getty@" + port):
        file = root / "etc/systemd/system" / (service + ".service.d") / "preview.conf"
        if file.is_symlink() or "--autologin blasto " not in file.read_text():
            raise ValueError("Unexpected preview console settings.")
        file.unlink()
    # Debian PAM chooses the password storage format. No password, hash or
    # captured command output is included in errors or the progress stream.
    result = subprocess.run(["chpasswd", "--root", root],
                            input=("blasto:" + account.password + "\n").encode(),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if result.returncode or locked(root, "blasto") or not record(root, "shadow", "blasto")[1]:
        raise ValueError("Debian could not set the local password.")
    subprocess.run(["usermod", "--root", root, "-aG", "sudo", "blasto"],
                   check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=60)
    if not admin(root) or not locked(root, "root"):
        raise ValueError("Local administrator setup did not complete.")
