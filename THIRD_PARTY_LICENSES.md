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

## Rust standard library notices

The native Blasto programs link the Rust standard library. With Rust 1.90.0, the [package build](scripts/build-tools) takes the upstream `COPYRIGHT-library.html` and all 12 files in `licenses/` from the compiler's documentation. The [notice checker](scripts/rust_notices.py) verifies each filename, byte count and SHA-256. It copies those 13 files unchanged to `/usr/share/doc/blasto-hw/rust/`. The [CLI build](scripts/container) copies that same set from the native package. The upstream library document identifies contributors and dependencies. The accompanying texts cover a range of licenses. Inclusion of a text alone does not tell you which terms apply to a particular executable.

On December 26, 2026 UTC, the same 458,581 bytes matched both official GNU/Linux compiler archives. We checked the complete archive digests against the [Rust 1.90.0 manifest](https://static.rust-lang.org/dist/2025-09-18/channel-rust-1.90.0.toml) before comparing the files. The compiler commit was [1159e78](https://github.com/rust-lang/rust/tree/1159e78c4747b02ef996e55082b704c09b970588).

| Host compiler | Archive SHA-256 |
| --- | --- |
| [x86-64](https://static.rust-lang.org/dist/2025-09-18/rustc-1.90.0-x86_64-unknown-linux-gnu.tar.xz) | `48c2a42de9e92fcae8c24568f5fe40d5734696a6f80e83cc6d46eef1a78f13c9` |
| [ARM64](https://static.rust-lang.org/dist/2025-09-18/rustc-1.90.0-aarch64-unknown-linux-gnu.tar.xz) | `4e1a9987a11d7d91f0d5afbf5333feb62f44172e4a31f33ce7246549003217f2` |

To review a new toolchain, use an independently authenticated compiler release, compare upstream notices on both CPUs and review any license changes before updating the pins and tests. Preserve the exact corresponding source and build inputs needed for the distributed binaries. These documents supplement the [release inventory](release/INVENTORY.md). The [guest source bundle](release/INVENTORY.md#reproduce-the-blasto-guest-tools) includes the checker and hashes. Keep the actual toolchain, runtime materials and dependency source separately.

## Legacy Ubuntu prototype

The first preview used Ubuntu 24.04 LTS minimal images and Ubuntu packages. The [prototype inventory guide](https://github.com/blastoinc/os/blob/f1b2f37cd4ee2821d902eca42a24ce0eb798ba72/THIRD_PARTY_LICENSES.md) documents those components. Preserve the original notices and review [Canonical's intellectual property policy](https://ubuntu.com/legal/intellectual-property-policy) for any distribution of those artifacts. Keep their binaries and package sources separate from Debian builds.
