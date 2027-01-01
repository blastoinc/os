# Licensing and image distribution

See [NOTICE](NOTICE) and [upstream terms](THIRD_PARTY_LICENSES.md). The [MIT License](LICENSE) covers original Blasto OS source, build scripts, tests, documentation and artwork in this repository unless a file states otherwise. Preserve the copyright and permission notice when redistributing substantial portions. The Blasto compiler is a separate project with its [own license](https://github.com/blastoinc/blasto/blob/main/LICENSE).

The [official Blasto marks](branding/README.md) have separate provenance. Check permission to distribute the supplied logo artwork with each image and preserve the Blasto Inc. attribution. The MIT license on the OS source does not authorize use of a trademark.

An OS image contains many works. Each retains its own terms. For example, the Linux kernel is licensed under GPL-2.0-only with the Linux syscall exception. GRUB, BusyBox, desktop packages, libraries, fonts and firmware have their own notices and distribution conditions. Debian's archive components describe package selection. They do not replace a license review.

## Inventory the build

Generate the [per-image inventory](release/INVENTORY.md) before reviewing a Core or Desktop release. The report matches installed binary versions to exact Debian source versions and captures additional build dependencies and package notices. It includes the pinned BusyBox and GRUB packages used for live boot. The review also needs evidence for components added outside dpkg. For the CLI archives, review the [container inventories](release/INVENTORY.md#cli-containers) and all copied files, including the [Rust standard library notices](THIRD_PARTY_LICENSES.md#rust-standard-library-notices).

Cross-check exact binary versions, package architectures, live boot pins and linked sources with the [signed binary indexes](release/INVENTORY.md#check-binary-versions-against-the-same-signed-release). Resolve every missing or conflicting record. [Compare each saved copyright notice](release/INVENTORY.md#compare-package-notices-with-debian-archives) with the corresponding Debian package and check the installed files separately.

For a [review by notice and source](release/INVENTORY.md#group-notices-for-a-human-review), group identical notice text across editions and use the separate source table to find components referenced only through build fields. Check every package that shares a notice before distributing it.

Compare the [live kernel, BusyBox and early drivers](release/INVENTORY.md#check-the-live-kernel-and-early-drivers) with the original Debian packages for each installer ISO. [Rebuild the standard live UEFI application](release/INVENTORY.md#rebuild-the-uefi-boot-program) with the indexed GRUB inputs. [Compare the staged installer](release/INVENTORY.md#compare-the-staged-installer) with the matching build tree. Review installed boot programs and local modifications separately.

Check the [common license files](release/INVENTORY.md#check-common-license-files) on standard installer media and in CLI inventories against the corresponding Debian `base-files` package. Use the [notice reference table](release/INVENTORY.md#check-references-in-package-notices) to find missing names and unusual paths. Preserve the original texts and confirm that every reference in a notice resolves to the applicable terms.

Use the [Debian source review](release/INVENTORY.md#match-debian-sources) to check exact source versions and obtain signed index references for the files to preserve. Use the [source archive check](release/INVENTORY.md#preserve-debian-source-files) to collect and verify Debian files against those indexes. A current mirror may retire a package. Keep a verified copy of all required source, including local code, instead of relying on future mirror availability.

[Rebuild the local guest packages](release/INVENTORY.md#reproduce-the-blasto-guest-tools) from committed sources and retain the verified input archive with the inventory. Record the Git revision, compiler versions, build host and package hashes.

Use the [SPDX package report](release/INVENTORY.md#export-an-spdx-package-report) to share exact source versions and notice references for review. Keep the original notices, source archives and separate checks for files outside the package database.

## Before distributing an image

1. Inventory every binary and source package with its version, architecture and origin. Include static tools, bootloader modules, the initramfs, firmware, installer assets and support files outside the installed package database.
2. Preserve copyright and license notices, including Debian's `/usr/share/doc/<package>/copyright` files. Check the specific firmware redistribution terms even for packages in `non-free-firmware`.
3. Satisfy the applicable source requirements for each distributed binary. Keep corresponding source, modifications, build scripts and other required materials for the exact versions. Do not assume a pointer to a changing mirror suffices.
4. Review [Debian trademark guidance](https://www.debian.org/trademark) and third-party marks. Identify Blasto OS as an independent derivative.
5. Remove machine-specific state and credentials, publish signed digests, identify a security contact and document the support window. Withhold any artifact whose obligations or provenance remain unresolved.

Keep local test disks private. A package inventory is one input to this review. It cannot certify an image for distribution.
