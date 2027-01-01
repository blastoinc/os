"""Run the comparison on two complete, synthetic sets of boot records."""
from pathlib import Path
import subprocess
import tempfile

import compare_starts

LABELS = {2: "none", 3: "parallels", 4: "vmware", 5: "microsoft", 6: "kvm"}


def inputs(root, arch, case, profile, host):
    machine, other = ("x86_64", "aarch64") if arch == "amd64" else ("aarch64", "x86_64")
    mem, disk = (786432, 6291456) if profile == "desktop" else (262144, 3145728)
    clocks = [["24", "25", "23", "21", "22"], ["27", "29", "26", "28", "30"]]
    direction = 0 if case == 8 else -1 if case == 12 else 1
    clocks[1] = [str(int(t) + direction * 5) for t in clocks[0]]
    if case == 47:
        clocks[0][2], clocks[1][2] = "23.07", "28.13"
    for reference, system in enumerate(("blasto", "debian")):
        title = "Debian 13" if reference else "Blasto OS"
        kernel = "6.12-ref" if reference and case == 13 else "6.12"
        total = 2097152
        for n in range(1, 6):
            path = root / f"{system}-{n}.txt"
            busy = 3 + 2 * reference * direction
            memory = mem + reference * direction * 2048
            used = disk + reference * direction * 1024
            swap = 3072 + reference * direction * 1024
            status = "within target"
            if not reference:
                if case == 9 and n == 5:
                    memory += 1
                    status = "memory above target"
                elif case in (10, 11):
                    used += 1
                    memory += int(case == 11)
                    status = "disk above target" if case == 10 else "memory and disk above target"
            lines = [f"BLASTO_SAMPLE_HOST {host} {n} {total + n * (case == 14)}", "BLASTO_SAMPLE_READY",
                     f"CPU_START {n} 0 0 70 0 0 0 0", f"CPU_END {n + busy} 0 0 {80 - busy} 0 0 0 0",
                     f"SWAP_KIB {swap}", f"{title} | {profile} | {machine} | Linux {kernel}",
                     f"Memory {memory} KiB | Disk {used} KiB"]
            if not reference or (case == 25 and n == 5):
                lines.append(f"Current sample | {status}")
            lines.append("BLASTO_SAMPLE_DONE")
            if n == 5:
                if (not reference and case == 16) or (reference and case == 17):
                    continue
                if reference and case == 18:
                    path.mkdir()
                    continue
                if reference and case == 19:
                    path.symlink_to(root / "debian-4.txt")
                    continue
                if (not reference and case == 22) or (reference and case == 23):
                    lines = (root / f"{system}-4.txt").read_text().replace("qemu 4 ", "qemu 5 ").splitlines()
                if not reference and case == 24:
                    lines[7] = "Current sample | disk above target"
                if reference:
                    change = {21: (0, "qemu 5 ", "qemu 1 "), 26: (0, "qemu", "none"),
                              27: (5, "core", "desktop"), 28: (5, machine, other),
                              29: (5, "6.12", "6.13"), 33: (3, "CPU_END 10 ", "CPU_END 4 "),
                              34: (6, str(memory), "2097153"), 35: (5, title, "Debian 14"),
                              43: (5, kernel, kernel + "\rhidden")}
                    if case in change:
                        i, old, new = change[case]
                        assert old in lines[i]
                        lines[i] = lines[i].replace(old, new)
                    if case in (30, 32):
                        del lines[-1 if case == 30 else 3]
                    if case in (20, 42):
                        lines.append("x" * 4096 if case == 20 else "private prompt")
            data = "\n".join(lines) + ("" if case == 15 else "\n")
            if case == 7:
                data = data.replace("\n", "\r\n")
            path.write_bytes(data.encode("ascii") + (b"\xff" if reference and case == 44 else b""))
    if case == 31:
        a, b = root / "blasto-1.txt", root / "debian-1.txt"
        x, y = a.read_bytes(), b.read_bytes()
        a.write_bytes(y)
        b.write_bytes(x)
    if case == 37:
        clocks[0].pop()
    if case == 38:
        clocks[1].append("20")
    clocks[1][1] = {39: "0", 40: "1.001", 41: "1s", 45: "inf"}.get(case, clocks[1][1])
    return clocks, mem, disk, direction


def measure(arch, run, case):
    profile = "desktop" if case == 1 else "core"
    host = LABELS.get(case, "qemu")
    calls = []

    def checked(tool, *args):
        calls.append(tool)
        if case == 46:
            raise subprocess.CalledProcessError(1, tool)
        return run(tool, *args)

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        times, mem, disk, d = inputs(root, arch, case, profile, host)
        try:
            rows = compare_starts.compare(root, arch, profile, "unknown" if case == 36 else host, *times, checked)
        except (ValueError, FileNotFoundError):
            return 0
        except subprocess.CalledProcessError:
            if case == 46 and calls == ["budget"]:
                return 0
            raise

    table = list(compare_starts.table(rows))
    assert calls == ["budget"] * 5
    assert table[0] == f"## {profile.capitalize()} on {arch}"
    assert host in table[2] and "physical" not in table[2] and "acceleration" not in table[2]
    good = 4 if case == 9 else 0 if case in (10, 11) else 5
    assert f"on {good} of 5 starts" in table[3]
    delta = "-5.06" if case == 47 else str(-5.0 * d if d else 0.0)
    assert table[9].endswith(f" | {delta} | seconds |")
    assert table[10] == f"| Memory (KiB) | {mem + (case == 11)} | {mem + d*2048} | {(case == 11) - d*2048} | KiB |"
    assert table[11].endswith(f" | {int(case in (10, 11)) - d*1024} | KiB |")
    assert table[12].endswith(f" | {-d*1024} | KiB |")
    assert table[13].endswith(f" | {-20.0*d if d else 0.0} | percentage points |")
    for pos, title in enumerate(("Blasto OS", "Debian 13")):
        for n in range(1, 6):
            row = table[-11 + 5 * pos + n]
            assert row.startswith(f"| {title} | {n} | {2097152 + n * (case == 14)} |")
            assert row.endswith(" | — |") == bool(pos)
    assert sum("above target" in line for line in table) == 5 - good
    assert folder not in "\n".join(table) and "6.12" not in "\n".join(table)
    return 1
