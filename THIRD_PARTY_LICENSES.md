# Upstream software and notices

Blasto OS is an independent Debian derivative. Original material is copyright 2026 Blasto Inc. and uses the [MIT License](LICENSE). See [NOTICE](NOTICE) for attribution. The Debian project and other upstream developers retain their own rights.

## Debian components

Use Debian 13 packages from the signed Trixie archives. Start with the [official generic cloud images](https://cloud.debian.org/images/cloud/trixie/). Treat each binary package, bundled library and firmware file as a separate entry in the release inventory. The following examples help locate the upstream terms.

| Component | Terms to review |
| --- | --- |
| Linux, modules and headers | GPL-2.0-only with the Linux syscall exception. Review per-file notices and any separately licensed firmware. |
| GRUB and UEFI files | Review GRUB's GPL-3.0-or-later terms and the separate notices of any signed shim, EFI binary or embedded module. |
| Debian base, glibc, APT, dpkg and systemd | Check each source package and linked library. Licenses include GPL and LGPL variants. |
| Installer, BusyBox, Btrfs tools and initramfs | Inventory even the files that exist only during early boot or live recovery. |
| LXQt, Openbox, PCManFM-Qt, QTerminal, Firefox ESR, fonts and icons | Check software licenses, attribution, artwork and branding separately for the included versions. |
| Docker Engine, Compose, Buildx, runtimes and test images | Track the exact packages and container contents for any included developer profile. |

Debian package copyright files normally live in `/usr/share/doc/<package>/copyright`. Keep their notices and associated license texts. For the [Debian distribution checklist](LICENSING.md), include boot files and other assets outside the installed package database. Preserve the source and notices needed to redistribute binaries built through Rust, including linked or embedded runtime code.

## Legacy Ubuntu prototype

The first preview used Ubuntu 24.04 LTS minimal images and Ubuntu packages. The [prototype inventory guide](https://github.com/blastoinc/os/blob/f1b2f37cd4ee2821d902eca42a24ce0eb798ba72/THIRD_PARTY_LICENSES.md) documents those components. Preserve the original notices and review [Canonical's intellectual property policy](https://ubuntu.com/legal/intellectual-property-policy) for any distribution of those artifacts. Keep their binaries and package sources separate from Debian builds.
