"""Check an offline installation and checkpoint restore using one Desktop ISO."""
import install_usb


def validate(args, *, efi=False, kernel=False):
    if (args.profile != "desktop" or args.boot_only or args.network_test != "offline"
            or args.efi_repair != efi or args.encrypt_home or args.install_docker or args.apt_recover
            or args.kernel_recover != kernel or args.docker_recover or args.fixture_apps or args.fixture_outage
            or args.test_common_apps or args.test_debian_upgrade or args.test_product or args.test_product_link):
        raise ValueError("Use Desktop recovery with a fresh offline Desktop guest and no extra devices or apps")
    if kernel and (efi or args.desktop_recovery or args.storage or args.gui or args.usb_media):
        raise ValueError("Use a new offline VirtIO disk and terminal setup for the Desktop kernel drill")
    if efi and (args.desktop_recovery or args.recover or args.storage or args.usb_media):
        raise ValueError("Test Desktop EFI repair separately on a new VirtIO disk")


def require_same(root, arch, before):
    if before != install_usb.media(root, arch, "desktop", desktop_only=True):
        raise ValueError("The Desktop ISO changed between setup and recovery")


def report(console, arch, failure, *, kvm=False, usb=False):
    if arch not in ("amd64", "arm64"):
        raise ValueError("Unknown Desktop CPU")
    if usb and kvm:
        raise ValueError("Exercise KVM and the virtual USB disk separately")
    # install_usb.report also checks removable status, device flags and the separate VirtIO target.
    medium, device = (b"usb", b"/dev/sda") if usb else (b"optical", b"/dev/sr0")
    # Firmware can identify QEMU even with KVM active. The monitor must independently confirm KVM.
    match = f'grep -Fxq -e "Blasto OS | desktop | {arch} | VM qemu"'
    if kvm:
        match += f' -e "Blasto OS | desktop | {arch} | VM kvm"'
    console.send(
        b'report=$(blasto-guest) && ' + match.encode("ascii") + b' <<<"$report" && '
        b'grep -Fxq "Boot | uefi | ' + medium + b'" <<<"$report" && grep -Fq "[occupied]" <<<"$report" && '
        b'test "$(findmnt -nro FSTYPE -M /)" = overlay && '
        b'test "$(findmnt -nro FSTYPE -M /run/live/media)" = iso9660 && '
        b'test "$(findmnt -nro SOURCE -M /run/live/media)" = ' + device + b' && '
        b'findmnt -nro OPTIONS -M /run/live/media | grep -Eq "(^|,)ro(,|$)" && '
        b'test "$(cat /sys/block/loop1/ro)" = 1 && test "$(ls /sys/class/net)" = lo && '
        b"printf 'BLASTO_%s_OK\\n' DESKTOP_RECOVERY" + failure)
    console.wait(b"BLASTO_DESKTOP_RECOVERY_OK")
    print(arch, "verified offline Desktop recovery media and occupied target", flush=True)
