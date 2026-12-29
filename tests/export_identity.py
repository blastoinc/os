"""Compare first-boot machine identity across private copies of unstarted VM disks."""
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
            console = vm["Serial"](proc, sink, timeout, desktop=profile == "desktop")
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


def planned(arch):
    if arch == "arm64":
        return {"qcow2"}
    if arch == "amd64":
        return {"qcow2", "vmdk", "vdi", "vhdx"}
    raise ValueError("Unsupported guest CPU")


class Trial:
    """Keep one comparison challenge and all observed values in memory for this installation only."""

    def __init__(self, arch, profile, selected, *, all_formats=False):
        allowed = planned(arch)
        expected = allowed if all_formats else {"qcow2"}
        if (profile not in ("desktop", "core") or len(selected) != len(expected)
                or set(selected) != expected):
            raise ValueError("Invalid copy test plan")
        self.arch, self.profile = arch, profile
        self.remaining = set(selected)
        self.challenge = secrets.token_hex(16)
        self.seen = set()

    def compare(self, vm, path, size, fmt, timeout, exercise):
        """Use fresh UEFI state and a distinct writable overlay for each pair of starts."""
        if fmt not in self.remaining or path.suffix != "." + fmt:
            raise ValueError("Unexpected or repeated disk format")
        self.remaining.remove(fmt)
        for copy in ("one", "two"):
            observed = []

            def session(folder, phase):
                if len(observed) >= 2 or phase != ("installed", "unchanged")[len(observed)]:
                    raise ValueError("Unexpected copy boot order")
                probe = check_command(self.challenge, copy, phase)
                reply = boot(vm, self.arch, self.profile, folder, timeout, probe)
                if not isinstance(reply, bytes) or not re.fullmatch(rb"[a-f0-9]{64}", reply):
                    raise ValueError("Missing guest comparison value")
                observed.append(reply)

            exercise(path, fmt, size, session)
            if len(observed) != 2 or observed[0] != observed[1]:
                raise ValueError("Machine identity did not persist across a restart")
            if observed[0] in self.seen:
                raise ValueError("Independent guests started with the same machine identity")
            self.seen.add(observed[0])
            print(f"{self.profile} {self.arch} {fmt} copy {copy} kept its identity and private marker", flush=True)
        print(f"{self.profile} {self.arch} independent {fmt.upper()} identities verified", flush=True)
