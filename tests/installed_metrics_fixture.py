"""Pass the native budget tool and measured CPU deltas through the report parser."""
import installed_metrics as measured


def exercise(arch, run, case):
    profile = "desktop" if case in (1, 27) else "core"
    machine = "x86_64" if arch == "amd64" else "aarch64"
    total = 2097152
    used = 786432 if profile == "desktop" else 262144
    disk = 6291456 if profile == "desktop" else 3145728
    used += int(case in (2, 4))
    disk += int(case in (3, 4))
    report = run("budget", profile, str(total), str(total - used), str(disk))
    title = f"Blasto OS | {profile} | {machine} | Linux 6.12.100+deb13-{arch}"
    first = "CPU_START 1 1 1 30 5 0 0 0"
    last = "CPU_END 5 1 2 42 8 0 0 0"
    swap = "SWAP_KIB 1024"
    if case == 5:
        report = run("budget", "live", str(total), str(total - used), str(disk))
    if case == 6:
        title = title.replace(machine, "other")
    if case == 7:
        title = title.replace("core", "desktop")
    if case == 8:
        swap = ""
    if case == 9:
        last = ""
    if case == 10:
        last = last.replace("42", "29")
    if case == 11:
        last = first.replace("START", "END")
    if case == 12:
        report += "\n" + report.splitlines()[0]
    if case == 13:
        report = report.splitlines()[0]
    if case == 14:
        report = report.splitlines()[0] + "\nCurrent sample | invalid sample"
    if case == 17:
        report = report.replace(f"Disk {disk} KiB", "Disk 0 KiB")
    if case == 21:
        swap += "b"
    if case == 22:
        title = "Memory 1 KiB | Disk 1 KiB (old)\n" + title
    if case == 23:
        profile = "other"
    if case == 24:
        arch = "other"
    if case == 25:
        title += "\n" + title
    source = "blasto"
    if case >= 26:
        if case != 31:
            title = title.replace("Blasto OS", "Debian 13")
        if case != 32:
            report = report.splitlines()[0]
        if case == 28:
            title = title.replace(machine, "other")
        if case == 29:
            title = title.replace("13 |", "12 |")
        if case == 33:
            title += "\n" + title.replace("Debian 13", "Blasto OS")
        if case != 30:
            source = "other" if case == 36 else "debian"
    data = "\r\n".join((first, last, swap, title, report))
    elapsed = {15: 0, 16: float("nan")}.get(case, 65.558)
    try:
        sample = measured.read(profile, arch, data, elapsed, source=source)
        assert sample["memory_KiB"] == used and sample["disk_KiB"] == disk
        assert sample["swap_KiB"] == 1024 and sample["busy_percent"] == 25.0
        assert sample["ready_seconds"] == 65.56
        if case in (18, 19, 20, 34, 35):
            count = {19: 4, 20: 6}.get(case, 5)
            samples = [sample | {"ready_seconds": t} for t in (30, 12, 100, 70, 25, 4)[:count]]
            if case == 34:
                samples[1]["budget"] = "within target"
            result = measured.summarize(samples)
            assert [result[k]["ready_seconds"] for k in ("min", "median", "max")] == [12, 30, 100]
            return 5
        if "budget" not in sample:
            return 6
        return measured.OUTCOMES.index(sample["budget"]) + 1
    except ValueError:
        return 0
