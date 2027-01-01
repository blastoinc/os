"""Installation and recovery from a read-only removable ISO in an offline QEMU VM."""
import hashlib


def validate(args):
    if (args.boot_only or args.storage or args.network_test != "offline" or args.efi_repair or
            args.fixture_apps or args.test_product_link or args.install_docker or args.apt_recover or
            args.kernel_recover or args.docker_recover):
        raise ValueError("Use USB with a fresh offline VM and no additional test devices")


def media(root, arch, profile, *, desktop_only=False):
    if desktop_only and profile != "desktop":
        raise ValueError("Use the Desktop ISO for a Desktop recovery trial")
    editions = ("desktop",) if desktop_only else dict.fromkeys((profile, "core"))
    result = {}
    for edition in editions:
        folder = arch if edition == "core" else f"{edition}-{arch}"
        image = root / "out" / folder / f"blasto-{edition}-{arch}.iso"
        if not image.is_file() or image.resolve() != image or not image.stat().st_size:
            raise ValueError(f"Build a regular local {edition} ISO first")
        with image.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        sidecar = image.with_suffix(".iso.sha256")
        if (not sidecar.is_file() or sidecar.resolve() != sidecar or
                sidecar.read_text() != f"{digest}  {image.name}\n"):
            raise ValueError("Unexpected installation media checksum")
        result[edition] = digest
    return result


def devices(image):
    return ["-device", "qemu-xhci,id=installbus",
            "-drive", f"if=none,id=stick,format=raw,readonly=on,file={image}",
            "-device", "usb-storage,drive=stick,bus=installbus.0,removable=on,bootindex=1"]


def report(console, phase, failure):
    expected = {"install": b"[preview]", "recover": b"[occupied]"}[phase]
    console.send(b'report=$(blasto-guest) && '
                 b'grep -Fxq "Boot | uefi | usb" <<<"$report" && '
                 b'grep -Fq "' + expected + b'" <<<"$report" && '
                 b'test "$(findmnt -nro SOURCE -M /run/live/media)" = /dev/sda && '
                 b'test "$(cat /sys/block/sda/ro)" = 1 && test "$(cat /sys/block/sda/removable)" = 1 && '
                 b'test "$(lsblk -dno SERIAL /dev/vda)" = BLASTO-TARGET && '
                 b'test "$(ls /sys/class/net)" = lo && test ! -e /dev/sr0 && '
                 b"printf 'BLASTO_%s_OK\\n' USB_SOURCE" + failure)
    console.wait(b"BLASTO_USB_SOURCE_OK")
    print(phase, "verified read-only USB source and separate VirtIO disk", flush=True)
