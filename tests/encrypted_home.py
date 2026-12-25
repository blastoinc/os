"""End-to-end checks for a new test VM's optional encrypted home partition."""
import time

PROMPT = rb"(?i)enter (?:the )?(?:passphrase|password) [^\r\n]{0,160}blasto-home[^\r\n]{0,60}: "


def validate(fresh, transaction, storage, efi, link, network):
    if not fresh or transaction or storage or efi or link or network != "offline":
        raise ValueError("Use a fresh offline VM with standard storage and a separate recovery exercise")


def unlock(console, secret, keyboard=None):
    limit = console.deadline
    console.deadline = min(limit, time.monotonic() + 600)
    try:
        console.wait(PROMPT)
        print("Encrypted home prompt detected", flush=True)
        if keyboard:
            keyboard(secret)
        else:
            console.send(secret)
    finally:
        console.deadline = limit


def wait_display(console):
    for event in (b"QEMU Virtio Keyboard", b"virtio_gpudrmfb frame buffer device"):
        if event not in console.log.getvalue():
            console.wait(event)


def wait_login(console):
    """Never send an owner name to a second passphrase prompt or the rescue shell."""
    limit = console.deadline
    console.deadline = min(limit, time.monotonic() + 360)
    try:
        match = console.wait(PROMPT + rb"|blasto login: |Timed out waiting for device|emergency mode")
        if match.group() != b"blasto login: ":
            raise RuntimeError("Encrypted home did not reach the owner login")
    finally:
        console.deadline = limit


def locked(console, failure):
    console.send(b"test ! -e /dev/mapper/blasto-home && test -d /sys/block/vda/vda3/holders && "
                 b"test -z \"$(ls -A /sys/block/vda/vda3/holders)\" && "
                 b"printf 'BLASTO_%s_LOCKED\\n' HOME" + failure)
    console.wait(b"BLASTO_HOME_LOCKED")


def verify(console, phase, failure):
    command = (
        b'test "$(systemd-detect-virt --vm)" = qemu && '
        b'test "$(lsblk -ndo SERIAL /dev/vda)" = BLASTO-TARGET && '
        b'test "$(findmnt -nro SOURCE -M /)" = "/dev/vda2[/@root]" && '
        b'test "$(findmnt -nro FSROOT,FSTYPE -M /home)" = "/@home btrfs" && '
        b'test "$(findmnt -nro UUID -M /home)" != "$(findmnt -nro UUID -M /)" && '
        b'test "$(lsblk -ndo TYPE /dev/mapper/blasto-home)" = crypt && '
        b'mapping=$(readlink -f /dev/mapper/blasto-home) && '
        b'test "$(ls -A /sys/class/block/${mapping##*/}/slaves)" = vda3 && '
        b'sudo -n cryptsetup isLuks --type luks2 /dev/vda3 && '
        b'test "$(sudo -n blkid -p -s UUID -o value /dev/vda3) $(findmnt -nro UUID -M /home)" '
        b'= "$(sudo -n cat /etc/blasto-home)" && '
        b"systemctl is-active --quiet 'systemd-cryptsetup@blasto\\x2dhome.service' && "
        b'test "$(stat -c %U "$HOME")" = blasto && '
    )
    if phase == "installed":
        command += b'sudo -n sha256sum /etc/{crypttab,fstab,blasto-home} >"$HOME/verified.home" && '
    else:
        command += b'sudo -n sha256sum --check --strict "$HOME/verified.home" && '
    console.send(command + b"sudo -n blasto-checkpoint --estimate-mib 1 && "
                 b"printf 'BLASTO_%s_VERIFIED\\n' HOME" + failure)
    console.wait(rb"Blasto checkpoint [0-9]{8}T[0-9]{6}Z-[a-f0-9]{12} verified")
    console.wait(b"BLASTO_HOME_VERIFIED")
    print(phase, "verified LUKS2, /home mapping, package state and a new checkpoint", flush=True)
