# Build and validation plan

## Progress

See [goals](GOALS.md) and [open questions](QUESTIONS.md). Check a milestone only after recording its evidence. Earlier Ubuntu guest results do not establish Debian compatibility.

- [x] Define architecture, budgets and release criteria.
- [x] Build and test the native Blasto adviser on amd64 and arm64 ([test instructions](BUILD.md), ARM64 via QEMU user mode).
- [x] Boot both Debian Core images through UEFI and run the adviser as an ordinary user ([Debian migration](BUILD.md#debian-guest-migration)).
- [x] Verify DHCP, local gateway lookup, package persistence and offline diagnostics after reboot in [both QEMU guests](RESULTS.md).
- [x] Verify [DHCP after installation and rollback](RESULTS.md#installed-guest-networking) with a different emulated Ethernet address on both CPUs.
- [x] Verify five [emulated Ethernet adapters](RESULTS.md#emulated-ethernet-adapters) with isolated DHCP on both Core ISOs.
- [x] Refresh three [signed Debian indexes](RESULTS.md#signed-debian-packages-on-an-isolated-network), simulate an upgrade, install a package over a restricted network and restore the original package state on each CPU.
- [x] Verify [public DNS, HTTPS, signed APT indexes and an upgrade simulation](RESULTS.md#public-debian-updates) before and after rollback on both CPUs.
- [x] Apply a [package upgrade from Debian](RESULTS.md#debian-package-upgrade-and-rollback) and restore the stable version on both CPUs.
- [x] Exercise [simulated Wi-Fi association, reconnection and cleanup](RESULTS.md#simulated-wi-fi-after-installation-and-recovery) on both Desktop CPUs before and after a Btrfs restore.
- [ ] Verify wireless hardware and firmware on physical amd64 and ARM64 machines. The [kernel file inventory](RESULTS.md#kernel-driver-files) is available for selecting adapters to test.
- [x] Exercise LXQt and a local Firefox page on two disposable [Debian guests](RESULTS.md).
- [x] Check [Desktop input and sound](RESULTS.md#desktop-input-and-sound) through an emulated USB keyboard, tablet and HDA output on both QEMU architectures.
- [x] Boot the [UEFI live ISO](RESULTS.md#live-iso) twice per architecture and profile without an attached hard disk or network.
- [x] Exercise the [CLI and graphical installer](INSTALL.md) and boot a new virtual disk in [QEMU](RESULTS.md#virtual-disk-installation).
- [x] Offer an [optional last step](INSTALL.md#choose-common-apps) for the owner. Ask about the first activity, let people select browsers and common apps individually, then request separate desktop shortcuts. Keep a standalone entry point on both editions. See the [QEMU installation and restore results](RESULTS.md#common-apps-after-installation).
- [x] Verify an [offline Chromium installation and shortcut launch](RESULTS.md#install-chromium-and-open-the-shortcut) on Desktop and [online htop installation and recovery](RESULTS.md#install-htop-from-debian-online) on Core for both CPUs in QEMU.
- [x] Measure five [offline Core boots](RESULTS.md#core-measurements) per architecture on QEMU.
- [x] Measure five [offline Desktop boots](RESULTS.md#desktop-measurements) per architecture on QEMU.
- [ ] Compare both profiles with stock Debian and publish physical device results.
- [x] Install Core and Desktop with [encrypted home](RESULTS.md#encrypted-home-installation) on both CPUs. Verify sign-in and user files after restoring the system with home locked.
- [x] Verify [Btrfs checkpoint and restore operations](RECOVERY.md#reproduce-the-isolated-tests) inside both QEMU guests.
- [x] Verify the [APT hook and a failed upgrade](RECOVERY.md#apt-transaction-checkpoints) inside a Btrfs test filesystem on both CPUs.
- [x] Verify a [failed APT upgrade, offline rollback and reboot](RESULTS.md#installed-upgrade-recovery) on installed amd64 and arm64 Core VMs.
- [x] Preserve a later Docker image and named volume through a [system rollback](RESULTS.md#docker-data-after-an-installed-rollback) and verify both with Compose on amd64 and arm64.
- [x] [Refuse an upgrade at low disk space and recover from power loss during APT](RESULTS.md#power-loss-during-apt) on both Core VMs. Check the restored and displaced package versions.
- [x] Boot an older installed kernel once, return to the default and [restore both kernels](RESULTS.md#installed-kernel-recovery) on both Core VMs.
- [x] Rebuild [all four live roots](RESULTS.md#rebuilt-live-filesystems) on fresh filesystems and check the final ISOs for the original machine ID and package changes.
- [x] [Cut power during Btrfs restore](RESULTS.md#power-loss-during-restore) before and after the root exchange and after sync. Verify the active root, independent home data, sign-in and recovery retry on each CPU.
- [x] [Interrupt the first checkpoint](RESULTS.md#power-loss-during-setup) on amd64 and arm64. Leave EFI empty and refuse to overwrite the interrupted system on retry.
- [x] Rebuild a [missing EFI fallback file](RESULTS.md#missing-efi-boot-file) from the live ISO and boot the recovered Core disk on both CPUs.
- [x] Reserve two partitions in a [Windows VHDX test](WINDOWS.md#developer-checks). Check the Windows planner against Linux and [exercise both boot choices and rollback in Core and Desktop](RESULTS.md#windows-dual-boot-fixture) using a test EFI program on amd64 and arm64.
- [x] Cut power during a Core installation on each CPU. Verify the original firmware choice, refuse a partial installation on retry and audit the write map. See the [fixture results](RESULTS.md#windows-dual-boot-fixture).
- [x] Build and recheck [paired Windows kits](RESULTS.md#paired-windows-kits) for both profiles on both CPUs. Reject a changed ISO.
- [ ] Verify [Windows dual boot](WINDOWS.md) in a disposable Windows VM. Reserve free space, install only in the new partitions, start each OS, interrupt setup and confirm Windows can still start. Qualify physical PCs separately.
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

- [x] Check [live VM advice](RESULTS.md#live-vm-advice) with no disk, a new disk and a disk containing an installed system on each CPU.
- [x] Record [storage discovery](RESULTS.md#guest-storage-controllers) for five emulated controllers on each CPU. PVSCSI is unavailable on this ARM64 kernel.
- [x] Check [UEFI boot, installation and Btrfs recovery](RESULTS.md#starting-and-recovering-from-a-virtual-disk) on QEMU NVMe and VirtIO SCSI on both CPUs and AHCI on amd64. Repeat with [Desktop and a 24 GiB NVMe disk](RESULTS.md#desktop-on-an-nvme-disk) on each CPU.
- [x] Boot Core twice from [read-only emulated USB storage](RESULTS.md#emulated-usb-boot) on each QEMU architecture. Repeat with [Core and Desktop extracted from all four preview ZIPs](RESULTS.md#booting-the-extracted-isos).
- [x] Verify [offline setup and Btrfs recovery from emulated USB](RESULTS.md#installation-from-emulated-usb) on amd64 and arm64 with the Core CLI and Desktop GUI.
- [ ] Make separate ARM64 and amd64 UEFI media available. Confirm storage controller support on each target hypervisor and verify offline startup on physical removable media.
- [x] Provide [CLI and GUI setup](INSTALL.md) with the same native policy, whole-disk checks and cancellation on blank QEMU disks. Direct checks on Mac and Windows remain below.
- [x] Validate local disk conversions independently of the hypervisor. [VM disk checks](DOWNLOADS.md#build-and-check-local-disk-formats) compare virtual sizes and logical contents.
- [ ] Boot and install on the [required Mac and Windows products](GOALS.md#required-hardware-and-vm-hosts). Test the desktop and recovery there, including on a clean second VM. Use the [host test sheet](docs/VM-TRIALS.md) to track repeat runs and hands-on time.
- [x] Test [Docker Engine, Compose and Buildx](RESULTS.md#developer-vm) in the optional developer VM with a local image. Exercise missing service and permission reports.
- [x] Select [optional Docker packages](RESULTS.md#docker-selected-during-setup) in the Core terminal installer and check the restricted daemon, Compose and Buildx before and after rollback on both CPUs.
- [x] Check [Docker and signed test packages together](RESULTS.md#docker-and-optional-products-together) in graphical setup and after Btrfs recovery on both CPUs.
- [x] Retest Docker with [on-demand Blasto product downloads](RESULTS.md#on-demand-setup-and-separate-consent) and required Blasto Core. Keep the base OS installable offline.
- [x] Document [optional VM hosting and hardware acceleration](VM-HOST.md) separately from running Blasto OS as a guest.
- [x] Verify two [accelerated amd64 Core boots](RESULTS.md#native-hosts-and-acceleration) with KVM active in QEMU on Linux.
- [x] Build Blasto natively on an [ARM64 Linux host](RESULTS.md#native-hosts-and-acceleration). Compare compiler output with x86-64 and execute selected ARM64 policies directly.
- [x] Verify [two offline ARM64 live boots](RESULTS.md#native-hosts-and-acceleration) using QEMU TCG on an ARM64 Linux host. Check the guest ISO before and after both boots.
- [x] Open a [per-user libvirt session in Virtual Machine Manager](RESULTS.md#virtual-machine-manager-inside-desktop) on both installed Desktop guests. Start an isolated UEFI program in a nested software-emulated VM.
- [ ] Confirm KVM boots on a Linux ARM64 host that exposes the device. Create a full guest in the graphical manager and test the console and nested acceleration where available.

## 7. Ordered AI checklist

**All 20 features are planned. Implementation is on hold until the non-AI work is complete.** Finish sections 1–6 and record evidence for the [OS goals](GOALS.md), including installation, Btrfs recovery, upstream updates, optional app setup, hardware and VM qualification, and distribution. A pending external test keeps this phase on hold.

Every feature in items 1–20 must use [Blasto Core](docs/ai/README.md#required-blasto-core-integration) (`blastoinc/core`) for AI requests. Verify each integration against Core before marking its item complete. Boot, setup, updates and recovery must continue to work without Core.

Work in numerical order from 1 to 20. Each entry has a matching scenario and acceptance test in the [AI feature notes](docs/ai/README.md). Complete the BlastoSpec, implementation, tests, Codex review and merge for one feature before starting the next. Mark it complete only after verifying the merge on `main`. Using these features must remain optional for the person running Blasto OS.

### Before item 1 — optional product setup

- [x] **Keep installation media free of Blasto products.** Retire private bundles. Support a local offline base and optional menu links.
- [x] **Offer [on-demand Blasto products during CLI and graphical setup](APPS.md).** Start on Skip. Every product requires Blasto Core. Let people choose desktop apps individually. Show the full stack and get separate consent before [Stack Installer](https://github.com/blastoinc/stack-installer) sets up Core and AI service components. Check [cancellation, retry and recovery](RESULTS.md#on-demand-setup-and-separate-consent) using isolated HTTPS fixtures on both CPUs. Keep an offline fallback when a download fails.
- [x] **Check [unsigned development downloads](APPS.md#unsigned-development-only).** Require explicit approval, keep separate service consent and test the CLI and GUI in isolated VMs. Keep this path out of standard builds.
- [x] **Verify [offline fallback](RESULTS.md#missing-or-changed-installer-downloads).** Reject unavailable or changed Stack Installer downloads before writing. Check both interfaces with signed and unsigned test packages.
- [x] **Offer a trial through the service.** Allow individual signup links for Vibe, Bots and Pulse. Let the user open signup separately. The service determines plans, eligibility, duration and expiry. The OS never starts a trial, creates an account or assumes a fixed number of days.
- [x] **Check private amd64 startup.** In [graphical setup with a local owner](RESULTS.md#private-amd64-application-startup), install Vibe, Bots, Command Center and Node together. Check the chosen signup links on both boots and launch each product after rollback.
- [x] **Check installer choices.** Exercise skip, single and multiple selection, unavailable packages, cancellation and offline use. [Verify package and link choices](RESULTS.md#installing-an-app-with-a-trial-link) after reboot and rollback on amd64 and arm64 with signed test packages.
- [x] **Check compact setup.** Verify [keyboard navigation and large text](RESULTS.md#setup-on-small-displays) with all six products on small virtual displays.
- [x] **Check the browser.** Open the selected trial shortcut and [verify the active Firefox address](RESULTS.md#installed-trial-shortcuts) on each CPU before and after recovery.
- [x] **Check the public pages.** Compare the installer links with the [public catalog and signup forms](RESULTS.md#public-signup-pages). Record whether the service is using fallback data.
- [ ] **Verify the products and trial service.** Verify the authorized signature and live download of each supported commercial build and Stack Installer on both CPUs. Test signup, refusal, service outages, eligibility and expiry with an approved service test account. Confirm a failed signup leaves the OS usable before starting item 1.

### [Everyday help](docs/ai/README.md#everyday-help)

- [ ] 1. **Ask Blasto** explains a system message from the terminal or System Report.
- [ ] 2. **Find my settings** opens the right desktop panel for a requested change.
- [ ] 3. **Explain this command** points out side effects and required privileges before execution.
- [ ] 4. **Find my file** searches by description within folders the user chooses.
- [ ] 5. **Accessibility setup** previews changes to text, contrast, keyboard and pointer settings.

### [Hardware and performance](docs/ai/README.md#hardware-and-performance)

- [ ] 6. **Wi-Fi doctor** distinguishes radio, firmware and connection problems.
- [ ] 7. **VM setup coach** helps choose CPU, firmware and storage settings for Mac and Windows hosts.
- [ ] 8. **Battery coach** relates power use to measured background activity.
- [ ] 9. **Slow boot report** identifies what delayed startup.
- [ ] 10. **Disk space guide** explains usage by files, caches, containers and shared Btrfs data.

### [Updates and recovery](docs/ai/README.md#updates-and-recovery)

- [ ] 11. **Update preview** summarizes package changes, free space and checkpoint readiness.
- [ ] 12. **Snapshot explorer** compares two system checkpoints.
- [ ] 13. **Rescue assistant** explains failed boots and verified recovery choices from live media.
- [ ] 14. **Backup check** identifies what a system snapshot leaves unprotected.
- [ ] 15. **Support report** prepares a redacted summary for the user to review before sharing.

### [Development and collaboration](docs/ai/README.md#development-and-collaboration)

- [ ] 16. **Vibe setup** suggests optional Blasto apps for a project.
- [ ] 17. **Project setup** identifies Debian dependencies in an approved project folder.
- [ ] 18. **Docker doctor** explains a container failure using selected logs.
- [ ] 19. **Build comparison** compares x86-64 and ARM64 build reports.
- [ ] 20. **Core job routing** compares eligible workers by privacy, cost and availability.
