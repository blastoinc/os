"""Drive the real installed app picker on a fresh, explicitly connected owner VM."""
import re

KEY = rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(profile, network, recover, other_upgrade):
    require(profile in ("desktop", "core") and network == "internet" and recover and not other_upgrade,
            "Use --network-test internet --recover on a new VM without another package test")


def number(menu, label):
    # Match one whole entry of the live prompt. A changed or ambiguous label
    # must stop the test before we accept any package operation.
    found = re.findall(rb"^  ([1-9][0-9]?)\. " + re.escape(label) + rb"(?: \xc2\xb7 [^\r\n]+)?\r?$", menu, re.M)
    require(len(found) == 1, "Expected a single app or activity in the current menu")
    return found[0]


def checkpoint(output, initial):
    found = re.findall(rb"^Blasto checkpoint (" + KEY + rb") verified \(estimate [0-9]+ MiB\)\r?$", output, re.M)
    require(len(found) == 1 and found[0] != initial, "Expected one new pre-install checkpoint")
    return found[0]


def menu(console, prompt, label):
    response = console.wait(rb"(?s)\A(.*?)" + re.escape(prompt)).group(1)
    console.send(number(response, label) if label else b"")


def choose(console, activity=None, app=None, pin=None, *, confirm=False):
    console.send(b"blasto-apps --cli || printf 'BLASTO_%s_FAILED\\n' TEST")
    console.wait(rb"What would you like to do first\?")
    menu(console, b"Choose one number, or press Enter to skip > ", activity)
    log = b""
    if activity:
        menu(console, b"App numbers, separated by spaces, or Enter for none > ", app)
        if pin:
            menu(console, b"Shortcut numbers, or Enter for none > ", pin)
        console.wait(rb"Apply these choices\? \[y/N\] ")
        console.send(b"yes" if confirm else b"")
        if confirm:
            log = console.wait(rb"(?s)\A(.*?)Your apps are ready\.").group(1)
    console.wait(b"Run blasto-apps any time")
    return log


def verify(console, failure, tests):
    console.send(b" && ".join(tests + [b"printf 'BLASTO_%s_OK\\n' COMMON"]) + failure)
    console.wait(b"BLASTO_COMMON_OK")


def cache_checks(phase):
    # A restored snapshot can contain a stub for a nested Btrfs subvolume.
    # No files should remain below it. A successful live transaction leaves
    # neither the subvolume nor a stub.
    require(phase in ("installed", "restored"), "Unknown cache check")
    reject = b"" if phase == "installed" else rb" ! \( -type d -empty \)"
    return [b"cache=$(sudo -n find /var/cache/apt -maxdepth 1 -name 'blasto-common-*'" +
            reject + b" -print -quit)",
            b'test -z "$cache"']


def check(console, profile, phase, failure, folder):
    require(profile in ("desktop", "core") and phase in ("installed", "restored"), "Unexpected phase")
    desktop = profile == "desktop"
    package = b"galculator" if desktop else b"htop"
    program = b"/usr/bin/" + package
    tests = [b'test "$(systemd-detect-virt --vm)" = qemu',
             b'test "$(lsblk -dno SERIAL /dev/disk/by-id/virtio-BLASTO-TARGET)" = BLASTO-TARGET',
             b'test "$(id -un)" = blasto', b"test -x /usr/bin/blasto-apps",
             b"test ! -e " + program, b"blasto-apps --list | grep -Fq ' | " + package + b" | available'"]
    if desktop:
        tests += [b"test -u /usr/bin/pkexec", b"test -f /etc/xdg/autostart/blasto-welcome.desktop",
                  b"desktop-file-validate /usr/local/share/applications/blasto-apps.desktop",
                  b"blasto-apps --list | grep -Fq 'Firefox ESR | firefox-esr | installed'",
                  b'desk=$(xdg-user-dir DESKTOP)', b'test "$desk" = "$HOME/Desktop"']
    else:
        tests += [b'test -f "$HOME/.blasto-common-apps-seen"', b"test ! -e /usr/lib/blasto/common_gui.py"]
    verify(console, failure, tests)
    if phase == "restored":
        verify(console, failure, cache_checks(phase))
        if desktop:
            verify(console, failure, [b'test -x "$desk/firefox-esr.desktop"', b'test -x "$desk/galculator.desktop"',
                                      b'test ! -e /usr/share/applications/galculator.desktop'])
        print("Common Apps restored the initial package state and preserved home.", flush=True)
        return
    choose(console)
    if desktop:
        existing = (b"Browse the web", None, b"Firefox ESR")
        choose(console, *existing)
        verify(console, failure, [b'test ! -e "$desk/firefox-esr.desktop"'])
        choose(console, *existing, confirm=True)
        verify(console, failure, [b'cmp "$desk/firefox-esr.desktop" /usr/share/applications/firefox-esr.desktop',
                                  b'test "$(stat -c %a "$desk/firefox-esr.desktop")" = 700'])
        selected = (b"Work and study", b"Calculator (galculator)", b"Calculator")
    else:
        selected = (b"Code and use the terminal", b"htop (htop)", None)
    choose(console, *selected)
    verify(console, failure, [b"test ! -e " + program, b"sudo -n true"])
    log = choose(console, *selected, confirm=True)
    key = checkpoint(log, (folder / "checkpoint").read_bytes())
    (folder / "update-checkpoint").write_bytes(key)
    tests = [b"test -x " + program, b"blasto-apps --list | grep -Fq ' | " + package + b" | installed'",
             b'audit=$(dpkg --audit)', b'test -z "$audit"',
             b'verification=$(dpkg --verify ' + package + b')', b'test -z "$verification"'] + cache_checks(phase)
    if desktop:
        tests += [b'test -x "$desk/galculator.desktop"', b'test -O "$desk/galculator.desktop"',
                  b'cmp "$desk/galculator.desktop" /usr/share/applications/galculator.desktop']
    verify(console, failure, tests + [b"printf changed >/var/tmp/blasto-after-snapshot"])
    print("Common Apps verified cancellation, installed", package.decode(), "and checked the APT checkpoint.", flush=True)


def welcome(console, phase, failure):
    require(phase in ("installed", "unchanged", "restored"), "Unexpected graphical check")
    if phase in ("unchanged", "restored"):
        verify(console, failure, [b'xwininfo -root >/dev/null', b'test -f "$HOME/.blasto-common-apps-seen"',
                                  b"timeout 15 blasto-apps --first-login",
                                  b"! xwininfo -name 'Common Apps' 2>/dev/null"])
        if phase == "unchanged":
            print("Common Apps stayed closed on the second sign-in.", flush=True)
            return
        console.send(b"blasto-apps --gui >/dev/null 2>&1 &")
    console.send(b"for i in {1..100}; do xwininfo -name 'Common Apps' 2>/dev/null | grep -q IsViewable "
                 b"&& break; sleep 1; done")
    verify(console, failure, [b"xwininfo -name 'Common Apps' | grep -q IsViewable",
                              b'test -f "$HOME/.blasto-common-apps-seen"', b"blasto-apps --first-login",
                              b"""test "$(xwininfo -root -tree | grep -Fc '"Common Apps"')" = 1"""])
    print("Common Apps window appeared once after", phase, "login.", flush=True)
