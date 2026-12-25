# Build and validation plan

## Progress

See [goals](GOALS.md) and [open questions](QUESTIONS.md). Check a milestone only after recording its evidence. Earlier Ubuntu guest results do not establish Debian compatibility.

- [x] Define architecture, budgets and release criteria.
- [x] Build and test the native Blasto adviser on amd64 and arm64 ([test instructions](BUILD.md), ARM64 via QEMU user mode).
- [x] Boot both Debian Core images through UEFI and run the adviser as an ordinary user ([Debian migration](BUILD.md#debian-guest-migration)).
- [x] Verify DHCP, local gateway lookup, package persistence and offline diagnostics after reboot in [both QEMU guests](RESULTS.md).
- [ ] Verify external DNS and internet access, wireless hardware and update recovery.
- [x] Exercise LXQt and a local Firefox page on two disposable [Debian guests](RESULTS.md).
- [ ] Exercise the common CLI and graphical installer and boot the installed disk.
- [x] Measure five [offline Core boots](RESULTS.md#core-measurements) per architecture on QEMU.
- [x] Measure five [offline Desktop boots](RESULTS.md#desktop-measurements) per architecture on QEMU.
- [ ] Compare both profiles with stock Debian and publish physical device results.
- [x] Verify [Btrfs checkpoint and restore operations](RECOVERY.md#reproduce-the-isolated-tests) inside both QEMU guests.
- [ ] Verify the full APT and offline rollback workflow, including a reboot, on both installed architectures.
- [ ] Validate redistribution terms and release signing.

## 1. Prove the Blasto toolchain on Linux

Pin a Blasto revision, Rust toolchain and Debian 13 (Trixie) image revision. Build the same proposed tool, `blasto-hw`, on amd64 and arm64. Run its native binaries on clean target systems without the compiler. Record their dependencies and compare outputs for identical fixtures. If only one architecture works, resolve the toolchain gap before building a desktop around it.

The first version takes observations from a collector and returns advice. It performs no package operations and needs no root access. A device driver being loaded is weaker evidence than a successful functional test.

| Observation | Expected advice |
| --- | --- |
| Wi-Fi interface successfully scans in a controlled test | Report scan success. Leave internet connectivity unverified. |
| No interface, confirmed missing firmware and matching signed package available on the USB | Offer offline repair and show the package name. |
| Confirmed missing firmware with no matching offline package | Explain the missing file and alternate connection options. |
| Radio disabled by a hardware switch | Ask the user to enable the radio before attempting software changes. |
| Probe unavailable or observations conflict | Show unknown and preserve the reason. Never suggest guessing a driver. |

Cover each row with Blasto tests. Include a fixture where a driver binds but the device fails its functional test. Compare the result with real hardware before advertising detection support.

## 2. Boot Core twice

Build separate UEFI disk images from one shared package list with architecture-specific boot packages. Use Debian's standard linux-image-amd64 and linux-image-arm64 kernel families with matching initramfs images. Use signed trixie, trixie-updates and trixie-security repositories. Review each non-free-firmware package before including it. Record package versions, source repositories and checksums for each artifact. Rebuild the test environment from Debian packages. Do not reuse previous Ubuntu VM disks or package caches.

- Boot QEMU q35 with OVMF on x86-64 and QEMU virt with AAVMF on ARM64. Exercise the bootloader from disk.
- Reach an unprivileged console, run the Blasto adviser, obtain a network lease, resolve a host and install a small package from a trusted repository.
- Reboot and confirm package persistence. Also boot without a network and confirm diagnostics remain available.
- Archive serial logs and results. Emulation proves the boot flow only.

## 3. Build a desktop people can try safely

Start with an amd64 live USB and an ARM64 UEFI disk image. Add LXQt, graphics acceleration with a software fallback, audio, power management, network controls, accessibility tools and an updated browser. Test keyboard-only setup, scaling, video playback and a second display.

Integrate an established installer. Display the target drive, proposed partition changes and data loss warning before writing. Test on disposable virtual disks first. Cover cancellation, insufficient space, encrypted installation, interrupted installation and a first boot without internet. Avoid automatic repartitioning of existing systems.

## 4. Publish evidence for each machine

| Proposed target | What to verify beyond basic boot |
| --- | --- |
| Intel laptop | Integrated graphics, Wi-Fi, audio, touchpad, battery and suspend/resume |
| AMD desktop | Radeon graphics, NVMe, USB hotplug, Ethernet and multiple displays |
| ARM64 UEFI computer | Firmware handoff, storage, network and graphics |
| Raspberry Pi 5, separate board image | Board firmware, device tree, SD or NVMe boot, HDMI, Wi-Fi and USB |

Record exact model, firmware, kernel, image digest, test date and pass/fail/untested per feature. Do not infer support for other ARM boards, phones or Apple Silicon from an ARM64 VM.

Measure on matching machines with the same RAM, storage, resolution and network conditions. For five cold boots, record power-on to usable console or desktop, then wait 120 seconds with no apps open. Report median and range for boot time and RAM used (MemTotal minus MemAvailable from /proc/meminfo). Record swap, disk usage across installed filesystems excluding swap, and background CPU. Compare Desktop with the stock Debian 13 LXQt and Core with a minimal Debian 13 install. List omissions alongside savings.

## 5. Release and recovery checks

Keep signed package verification, security updates and AppArmor enabled. Validate Secure Boot on each advertised configuration. Test low disk space before updates and recovery after an interrupted package transaction. Verify the previous kernel remains bootable. Require a [Btrfs system rollback](RECOVERY.md) that restores the kernel, initramfs, system files and package state together. Test it separately from kernel fallback. Verify the EFI recovery path and preservation of user files and container data.

Before distribution, complete the [license, attribution and source review](LICENSING.md). Publish signed image checksums, package manifests, build instructions, known issues, a support window and a security contact. Release only images with documented test results.

## 6. Mac and Windows VM release gate

- [ ] Make separate ARM64 and amd64 UEFI media available. Include storage controller modules for the target hypervisors and test offline startup from removable media.
- [ ] Provide CLI and GUI setup. Verify they use the same installation policy, never replace an existing disk silently and can cancel without modifying the target.
- [x] Validate local disk conversions independently of the hypervisor. [VM disk checks](DOWNLOADS.md#build-and-check-local-disk-formats) compare virtual sizes and logical contents.
- [ ] Boot and install on the [required Mac and Windows products](GOALS.md#required-hardware-and-vm-hosts). Test the desktop and recovery there, including on a clean second VM.
- [ ] Test Docker Engine, Compose and Buildx separately from the base system with a local test image. Check failure messages where a daemon or permission is unavailable.
- [ ] Document optional VM hosting and hardware acceleration separately from running Blasto OS as a guest.
