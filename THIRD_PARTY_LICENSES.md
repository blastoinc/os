# Third-party software and licenses

Blasto OS is a derivative of Ubuntu 24.04 LTS (Noble). This repository does not
vendor Ubuntu images or packages. The build downloads them from Ubuntu and
checks them against the SHA-256 pins in [vm/sources.sha256](vm/sources.sha256).
The licenses below summarize the upstream components that end up in Blasto OS
images. They are a guide, not a replacement for the license files shipped by
each package. The authoritative terms for an installed package are in
`/usr/share/doc/<package>/copyright` on the image, and `scripts/manifest`
records the exact package versions installed.

## Base system

| Component | Where it comes from | License |
| --- | --- | --- |
| Ubuntu 24.04 LTS minimal cloud image (amd64 and arm64) | Ubuntu cloud images, release 20261211 | Aggregate of many packages, each under its own license |
| Linux kernel (`linux-image-virtual` and the kernel in the base image) | Ubuntu archive | GPL-2.0-only, with the Linux kernel syscall note |
| GRUB bootloader and Ubuntu signed UEFI boot files | Ubuntu archive, kept as provided by Ubuntu | GPL-3.0-or-later (the shim bootloader is BSD-2-Clause) |
| systemd, APT, dpkg, glibc and other base packages | Ubuntu archive | Various, including LGPL-2.1-or-later, GPL-2.0-or-later and GPL-3.0-or-later |
| cloud-init (used only during provisioning) | Ubuntu cloud image | GPL-3.0-only or Apache-2.0 |
| GNU hello (installed from a local mirror as a package test) | Ubuntu archive | GPL-3.0-or-later |
| linux-firmware and other firmware | Ubuntu archive | Mixed firmware licenses with their own redistribution terms |

## Experimental desktop profile

| Package | License summary from the Ubuntu copyright file |
| --- | --- |
| `lxqt-session` | LGPL-2.1-or-later and MIT |
| `openbox` | GPL-2.0-or-later, GPL-3.0-or-later and BSD-3-Clause |
| `pcmanfm-qt` | GPL-2.0-or-later |
| `qterminal` | GPL-2.0-or-later, BSD-3-Clause and CC-BY-4.0 |
| `adwaita-icon-theme` | CC-BY-SA-3.0, CC-BY-SA-4.0, LGPL-3.0, GPL and GFDL-1.2-or-later |
| X.Org server and utilities | MIT/X11 and other permissive licenses |

## Build tools

The Blasto compiler ([blastoinc/blasto](https://github.com/blastoinc/blasto), MIT
License) and the Rust toolchain are used to build the Blasto OS tools. They are
not installed on the images. The native tools link dynamically against the
system C library (glibc, LGPL-2.1-or-later).

## Obligations when distributing images

1. Keep all upstream copyright notices, license texts and attribution files.
2. Provide the complete corresponding source code for GPL and LGPL components,
   or a valid written offer for it, as those licenses require, including the
   scripts used to build and install the distributed image.
3. Follow the redistribution terms of any firmware included on the image.
4. Keep Creative Commons attribution for artwork and icons that require it.
5. Follow the Ubuntu trademark requirements described in [NOTICE](NOTICE).

## Original Blasto OS material

The original Blasto OS material in this repository is Copyright (c) 2026 Blasto
Inc. and is licensed under the MIT License in [LICENSE](LICENSE).
