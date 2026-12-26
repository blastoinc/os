"""Compare first-boot machine identity on two private copies of an unstarted VM."""
import os
import re
import secrets
import socket
import subprocess


def check_command(challenge, copy, phase):
    """Run in / in the test guest. Read relative paths so a fixture can use a temporary tree."""
    if (not re.fullmatch("[a-f0-9]{32}", challenge) or copy not in ("one", "two")
            or phase not in ("installed", "unchanged")):
        raise ValueError("Unexpected copy test input")
    marker = "home/blasto/.blasto-copy-test"
    if phase == "installed":
        persist = (f'[[ ! -e {marker} && ! -L {marker} ]] && '
                   f'(umask 077; set -C; printf "%s\\n" {copy} >{marker})')
    else:
        persist = f'[[ -f {marker} && ! -L {marker} && $(cat {marker}) == {copy} ]]'
    # Both copies use the same random challenge for this trial only. The
    # guest returns only a temporary comparison value.
    return (
        'set -o pipefail; export LC_ALL=C; '
        '[[ -f etc/machine-id && ! -L etc/machine-id && $(wc -c <etc/machine-id) == 33 ]] && '
        'IFS= read -r current <etc/machine-id && [[ $current =~ ^[0-9a-f]{32}$ && ! $current =~ ^0{32}$ ]] && '
        '[[ -L var/lib/dbus/machine-id && $(readlink var/lib/dbus/machine-id) == /etc/machine-id ]] && '
        + persist + ' && '
        + 'result=$(printf "%s %s\\n" ' + challenge + ' "$current" | sha256sum) && unset current && '
        + 'printf "\\nBLASTO_%s %s\\n" COPY_OK "${result%% *}"'
    ).encode("ascii")


def boot(vm, arch, profile, folder, timeout, probe):
    """Boot the existing offline test overlay without a live ISO or network."""
    parent, channel = socket.socketpair()
    # Never save console output, a screenshot or comparison data.
    with parent, channel, open(os.devnull, "wb") as sink:
        proc = vm["launch"](arch, profile, folder, False, channel, network=["-nic", "none"])
        channel.close()
        try:
            console = vm["Serial"](proc, sink, timeout)
            console.wait(b"BLASTO_CONSOLE_READY")
            fail = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            console.send(b"stty -echo && export TERM=dumb && printf 'BLASTO_%s_READY\\n' PRIVATE" + fail)
            console.wait(b"BLASTO_PRIVATE_READY")
            console.send(
                b'cd / && test "$(id -un)" = blasto && ! id -nG | grep -qw sudo && '
                b'! sudo -n true 2>/dev/null && test "$(systemd-detect-virt --vm)" = qemu && '
                b'test "$(dpkg --print-architecture)" = ' + arch.encode("ascii") + b' && '
                b'test "$(ls /sys/class/net)" = lo && test -d /sys/firmware/efi && '
                b'test "$(findmnt -nro FSTYPE,FSROOT -M /)" = "btrfs /@root" && '
                b'test "$(findmnt -nro FSROOT -M /home)" = /@home && test ! -e /usr/bin/blasto-install && '
                b"printf 'BLASTO_%s_READY\\n' DISK" + fail)
            console.wait(b"BLASTO_DISK_READY")
            if profile == "desktop":
                vm["desktop_ready"](console, fail)
            console.send(probe + fail)
            value = console.wait(rb"(?m)^BLASTO_COPY_OK ([0-9a-f]{64})\r?\n").group(1)
            vm["poweroff"](parent, None, proc.stdin if profile == "desktop" else None)
            console.wait()
            if proc.wait(timeout=30) != 0:
                raise RuntimeError("Copy did not shut down cleanly")
            return value
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def compare(vm, path, size, arch, profile, timeout, exercise):
    """Reuse the export test's verified read-only origin and per-copy UEFI state."""
    challenge = secrets.token_hex(16)
    previous = None
    for copy in ("one", "two"):
        observed = []

        def session(folder, phase):
            if len(observed) >= 2 or phase != ("installed", "unchanged")[len(observed)]:
                raise ValueError("Unexpected copy boot order")
            reply = boot(vm, arch, profile, folder, timeout, check_command(challenge, copy, phase))
            if not isinstance(reply, bytes) or not re.fullmatch(rb"[a-f0-9]{64}", reply):
                raise ValueError("Missing guest comparison value")
            observed.append(reply)

        exercise(path, "qcow2", size, session)
        if len(observed) != 2 or observed[0] != observed[1]:
            raise ValueError("Machine identity did not persist across a restart")
        if previous == observed[0]:
            raise ValueError("Independent guests started with the same machine identity")
        previous = observed[0]
        print(f"{profile} {arch} copy {copy} kept its identity and private marker", flush=True)
    print(f"{profile} {arch} independent QCOW2 identities verified", flush=True)
