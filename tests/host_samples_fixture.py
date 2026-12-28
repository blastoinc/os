"""Run the sampling script on synthetic mounts, labels and counters. Exercise the real budget reader."""
from pathlib import Path
import subprocess
import tempfile

import host_samples

SAMPLER = Path(__file__).with_name("installed-sample")
STUBS = r"""
id() { echo "$UID_FIXTURE"; }
systemd-detect-virt() {
    if [[ $1 == --container ]]; then echo "$CONTAINER"; return "$CONTAINER_RESULT"; fi
    [[ $1 == --vm ]] || return 2
    echo "$VM"
    return "$RESULT"
}
dpkg() { echo "$ARCH"; }
findmnt() {
    case "$*" in
        '-nro FSTYPE -M /boot/efi') echo "$EFI" ;;
        '-nro FSTYPE,FSROOT -M /') echo "$LAYOUT" ;;
        '-nro SOURCE --nofsroot -T /home')
            echo "$HOME_DEVICE" > "$BASE/observed-home"
            echo "$HOME_DEVICE" ;;
        '-nro SOURCE --nofsroot -T /'|'-nro SOURCE --nofsroot -T /usr'|\
        '-nro SOURCE --nofsroot -T /var'|'-nro SOURCE --nofsroot -T /var/log') echo /dev/test ;;
        *) return 1 ;;
    esac
}
sleep() {
    echo "$1" >> "$BASE/delays"
    if [[ $CHANGED == yes ]]; then echo up > "$BASE/net/private-adapter/operstate"; fi
}
pgrep() { [[ $PANEL == yes ]]; }
xprop() { echo 'window id # 0x123'; }
df() { echo '/ 1234'; }
uname() { if [[ $1 == -m ]]; then echo "$CPU"; else echo 6.12; fi; }
blasto-status() {
    echo "Blasto OS | $PROFILE | $CPU | Linux 6.12"
    echo "Memory 1234 KiB | Disk 4567 KiB"
    echo "Current sample | within target"
}
"""


def collect(root, arch, case):
    hosts = ("parallels", "vmware", "microsoft", "none", "qemu", "kvm")
    host = {9: "none", 10: "none", 11: "other", 30: "private-input"}.get(case, hosts[case] if case < 6 else "vmware")
    profile = "desktop" if case in (1, 27, 31) else "core"
    source = "debian" if case in (6, 31) else "blasto"
    machine = "x86_64" if arch == "amd64" else "aarch64"
    vm = "qemu" if case in (8, 9) else host
    args = [arch, profile, source, "--host", host, {2: "5", 22: "0", 23: "6"}.get(case, "1")]
    if case == 29:
        args.pop()
    (root / "net/lo").mkdir(parents=True)
    if case in (7, 15, 16, 17, 18, 19):
        link = root / "net" / (".hidden" if case == 18 else "private-adapter")
        link.mkdir()
        if case != 17:
            (link / "operstate").write_text({15: "up", 16: "unknown", 18: "up"}.get(case, "down") + "\n")
    (root / "meminfo").write_text("MemTotal: 1048576 kB\nMemAvailable: 999999 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
    (root / "stat").write_text("cpu 1 2 3 4 5 6 7 8\n")
    (root / "os-release").write_text('ID=debian\nVERSION_ID="13"\n')
    if source == "blasto":
        (root / "checkpoint").touch(mode=0o700)
    if case == 28:
        (root / "installer").touch()
    layout = "btrfs /@root" if source == "blasto" else "ext4 /"
    env = dict(PATH="/usr/bin:/bin", BASE=str(root), VM=vm, CPU=machine, PROFILE=profile,
               ARCH="unknown" if case == 21 else arch, LAYOUT="overlay /" if case == 25 else layout,
               RESULT="2" if case == 12 else "1" if case == 3 else "0",
               CONTAINER="docker" if case == 13 else "none", CONTAINER_RESULT="0" if case in (13, 14) else "1",
               HOME_DEVICE="/dev/extra" if case == 24 else "/dev/test", EFI="ext4" if case == 26 else "vfat",
               UID_FIXTURE="0" if case == 20 else "1000", PANEL="no" if case == 27 else "yes",
               CHANGED="yes" if case == 19 else "no")
    body = SAMPLER.read_text()
    for old, new in [("/sys/class/net", "net"), ("/proc/meminfo", "meminfo"), ("/proc/stat", "stat"),
                     ("/etc/os-release", "os-release"), ("/usr/sbin/blasto-checkpoint", "checkpoint"),
                     ("/usr/bin/blasto-status", "status"), ("/usr/bin/blasto-install", "installer"),
                     ("/usr/bin/startlxqt", "session")]:
        body = body.replace(old, '"$BASE"/' + new)
    result = subprocess.run(["/bin/bash", "-s", "--", *args], input=STUBS + body, env=env,
                            text=True, capture_output=True, timeout=10)
    assert not any(v in result.stdout for v in ("private-", "/dev/", ".hidden"))
    if result.returncode:
        assert "BLASTO_SAMPLE_DONE" not in result.stdout
        if case == 19:
            assert "BLASTO_SAMPLE_READY" in result.stdout
        if case == 24:
            assert (root / "observed-home").read_text() == "/dev/extra\n"
            assert "BLASTO_SAMPLE_READY" not in result.stdout
        return 0
    assert (root / "observed-home").read_text() == "/dev/test\n"
    lines = result.stdout.splitlines()
    assert lines[:2] == [f"BLASTO_SAMPLE_HOST {host} {args[-1]} 1048576", "BLASTO_SAMPLE_READY"]
    assert lines[-1] == "BLASTO_SAMPLE_DONE" and machine in lines[5]
    assert (root / "delays").read_text().splitlines() == ["110", "10"]
    return 1


def reports(root, arch, case, run):
    host = "none" if case == 35 else "parallels"
    profile = "desktop" if case == 33 else "core"
    source = "debian" if case in (34, 57) else "blasto"
    title = "Debian 13" if source == "debian" else "Blasto OS"
    machine = "x86_64" if arch == "amd64" else "aarch64"
    baseline = 786432 if profile == "desktop" else 262144
    starts = []
    for number in range(1, 6):
        used = baseline + int(case == 33 and number == 5)
        status = "memory above target" if used > baseline else "within target"
        lines = [f"BLASTO_SAMPLE_HOST {host} {number} 2097152", "BLASTO_SAMPLE_READY",
                 f"CPU_START {number} 0 1 71 0 0 0 0", f"CPU_END {number+2} 0 1 79 0 0 0 0",
                 "SWAP_KIB 0", f"{title} | {profile} | {machine} | Linux 6.12",
                 f"Memory {used} KiB | Disk 34567 KiB"]
        if source == "blasto" or case == 57:
            lines.append(f"Current sample | {status}")
        lines.append("BLASTO_SAMPLE_DONE")
        report = "\n".join(lines) + "\n"
        elapsed = f"{20 + number}.25"
        if number == 2:
            if case == 40:
                report = starts[0][1].replace(f"HOST {host} 1", f"HOST {host} 2")
            elapsed = {47: "", 48: "0", 49: "NaN", 50: "7.777", 63: "$(false)"}.get(case, elapsed)
            edits = {
                38: (" 2 2097152", " 1 2097152"), 39: (host, "qemu"), 41: ("6.12", "6.13"),
                42: ("Blasto OS", "Debian 13"), 43: (machine, "another"),
                44: ("BLASTO_SAMPLE_DONE\n", ""), 45: ("2097152", "32"),
                46: ("within target", "memory above target"), 51: ("CPU_END 4", "CPU_START 4"),
                52: ("CPU_END 4", "CPU_END 1"), 53: ("SWAP_KIB", "irrelevant\nSWAP_KIB"),
                54: ("core", "desktop"), 55: ("Memory 262144", "Memory 0"),
                56: ("SWAP_KIB 0", "SWAP_KIB"), 58: ("262144", "262\r144"),
                59: ("Linux 6.12", "Linux " + 5000 * "a"),
            }
            if case in edits:
                old, new = edits[case]
                assert old in report
                report = report.replace(old, new)
        path = root / str(number)
        path.write_bytes((report.replace("\n", "\r\n") if case == 61 else report).encode("ascii"))
        if case == 60 and number == 2:
            path.symlink_to(path.rename(root / "other"))
        starts.append((elapsed, host_samples.capture(path)))
    if case == 36:
        starts.pop()
    if case == 37:
        starts.append(starts[0])
    result = host_samples.series(arch, profile, source, "unknown" if case == 62 else host, starts, run)
    assert result["detected_vm"] == host and len(result["samples"]) == 5
    assert result["median"]["busy_percent"] == 20.0 and result["median"]["memory_KiB"] == baseline
    assert [result[k]["ready_seconds"] for k in ("min", "median", "max")] == [21.25, 23.25, 25.25]
    assert result.get("within_target") == (None if source == "debian" else 4 if case == 33 else 5)
    return 2


def measure(arch, run, case):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        if case < 32:
            return collect(root, arch, case)
        try:
            return reports(root, arch, case, run)
        except ValueError:
            return 0
