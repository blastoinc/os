# Blasto OS development and release plan

**Build a small Debian desktop and console system for 64-bit Intel, AMD and ARM computers.** Someone should be able to download one file, try the system in an empty VM, install offline, choose apps and recover from a bad update. The same Linux workflows should work on every machine we qualify.

**Current stage — private development preview.** Core and Desktop boot, install and recover on both CPU families in QEMU. A graphical desktop is available to try today. Use disposable VMs only. Direct tests in Parallels, VMware and Hyper-V, physical hardware, real Windows dual boot and public release approval are still open.

[Next milestones](#work-remaining-for-the-first-release) · [Time and budget](#time-and-budget) · [Evidence checklist](#progress) · [Installation](#3-build-a-desktop-people-can-try-safely) · [Release files](#what-people-will-download) · [VM tests](#6-mac-and-windows-vm-release-gate) · [Products](#before-item-1--optional-product-setup) · [AI in order](#7-ordered-ai-checklist)

## What a good first release means

| Edition | What a person gets | Idle RAM target | Installed disk target |
| --- | --- | ---: | ---: |
| Core | Terminal, local account, wired networking, APT, hardware advice and recovery tools | 256 MiB or less | 3 GiB or less |
| Desktop | Core plus LXQt, a graphical installer, file manager, terminal, network controls, Firefox ESR and Common Apps | 768 MiB or less | 6 GiB or less |

**Core the OS edition** works offline. **Blasto Core the service** is required when someone installs any Blasto product and for each future AI feature. Nobody needs a Blasto account to install or use the base OS.

Keep the [Debian 13 Trixie](GOALS.md) kernel, drivers, security updates, package manager and desktop applications close to upstream. Use [Blasto branding](branding/README.md) on the desktop, in setup and in release materials. Keep optional software out of the base where possible. Protect files, preserve recovery and support hardware before optimizing size.

The preview addresses three common problems. A minimal default system avoids installing a large app suite that many people never use. A live hardware check helps identify missing devices before installation. System checkpoints provide a way back when an update leaves a computer unable to boot. Publish memory and storage figures separately. A smaller download alone cannot prove lower memory use.

## Work remaining for the first release

**64 of 71 non-AI items are closed for the first pass.** We completed 63 checks and accepted the current ARM64 VM hosting results for this milestone. **Seven items remain.** After [PR #290](https://github.com/blastoinc/os/pull/290) changed the product links, we repeated the [installed checks](RESULTS.md#installed-product-checks-after-the-link-change) on both CPUs. The [four 0.6.6-1 previews](docs/PREVIEW-066.md) built before the product page change booted, installed offline and recovered in QEMU.

### First-pass decision on ARM64 KVM

On December 28, 2026, the project owner accepted the existing ARM64 results for the first pass. **Native ARM64 KVM acceleration remains unverified.** Before the [KVM preflight](docs/PREVIEW-064.md#direct-arm64-checks), 23 programs ran directly on ARM64 and passed all 902 examples across 30 operations. The preflight failed because the runner lacked `/dev/kvm`, so it never started an accelerated guest. The acceptance applies only to the first-pass count.

**Current priority — finish the seven remaining non-AI items.** Continue through the [open checks](#open-checks) while native ARM64 KVM verification stays open. The [new measurements](docs/PREVIEW-064.md#installed-size-and-idle-memory) cover five cold starts for each edition on both CPUs. Use the [recorded settings](docs/PREVIEW-064.md#independent-copies-of-the-exported-disks) to plan the next trials on the target products. If a test needs a different machine, a publisher or an authorized account, record the missing evidence and continue with the next available check.

**Native ARM64 follow-up.** All 944 native program examples passed on the [retry](RESULTS.md#arm64-kvm-device-checks-on-december-28). Neither that runner nor the three additional ARM64 runners exposed `/dev/kvm`. On January 1, [1,172 native examples and two emulated live boots](RESULTS.md#arm64-device-checks-on-january-1) passed. Three additional ARM64 runners lacked the KVM device. An [emulated ARM64 host on x86-64](RESULTS.md#arm64-core-recovery-under-software-emulation) passed all seven inner KVM checks twice, including the Btrfs restore.

To verify native acceleration, [confirm the physical ARM64 CPU](VM-HOST.md#record-a-native-arm64-core-trial) and run [two live starts](VM-HOST.md#verify-a-native-kvm-boot) and [five Core installation and recovery stages](VM-HOST.md#install-and-recover-core-with-kvm) with KVM active throughout.

When testing resumes on Mac and Windows, start with Desktop in Parallels on a prepared Mac, then try Core in a fresh VM. Use arm64 on Apple silicon and amd64 on an Intel Mac. Record time and failures before repeating both runs.

### Open checks

| Work remaining | Evidence so far | What would close it |
| --- | --- | --- |
| Mac and Windows virtual machines | **0 of 24** required installations recorded on the [six host and VM combinations](docs/VM-TRIALS.md). The [Mac and Windows file checks](docs/PREVIEW-064.md#host-tests-with-small-sample-files) used small samples. All four 0.6.6-1 images passed the [offline QEMU trial](docs/PREVIEW-066.md#offline-installation-and-recovery). | Install both editions twice on each combination. Check cancellation, two sign-ins, devices, networking, an update, an app and rollback. Record the product and host versions. |
| Downloadable media | [Four ZIPs and four ISO checksums](docs/PREVIEW-066.md#check-the-files) verified. With 0.6.4-1, the [writable USB trials](BUILD.md#try-a-writable-usb-copy) and [eight additional starts with enrolled firmware](BUILD.md#enrolled-usb-results-on-the-private-previews) in QEMU left the test drives intact. | Check each intended controller. Boot physical removable media offline and repeat the download and clean import in a second VM. |
| Hardware and firmware | The [firmware checks](docs/WIFI-FIRMWARE.md) cover 19 Broadcom and Cypress pairs, nine board names with spaces and 39 aliases. The [0.6.6-1 previews](docs/PREVIEW-066.md#changes-since-064-1) include the checker. | On physical amd64 and ARM64 machines, identify adapters, load firmware, join a test network and reconnect. Complete the [device checks](#4-publish-evidence-for-each-machine) before claiming model support. |
| Installed resource use | [40 cold starts](RESULTS.md#installed-footprints-compared-with-debian) compared the two editions with Debian in QEMU. A [KVM trial](RESULTS.md#core-on-an-accelerated-x86-64-guest) met the x86-64 Core idle target with a change that slowed allocation. | Repeat on target hardware. Publish settings, omissions, medians, ranges, missed targets and the impact of proposed changes. |
| Windows dual boot | [Windows on both CPUs](docs/PREVIEW-064.md#windows-setup-checks-on-both-cpus) resized NTFS on a disposable virtual disk. [34 QEMU starts](release/INVENTORY.md#comparing-both-installer-types-on-064-1) used a stand-in for Windows. | In a backed-up disposable Windows VM, reserve space, boot both operating systems, interrupt setup and recover Windows independently. Test real PCs separately. Keep kits private. |
| Optional products | [Three signed amd64 Node releases](RESULTS.md#product-pages-and-signed-github-downloads) passed download and package checks. Five other public release lists were empty. | Verify publisher authorization and signed packages, then try Stack Installer and selected clients on both CPUs. Check failure, retry, refusal, outages and offline setup. |
| Public distribution | [Package and build checks for 0.6.6-1](docs/PREVIEW-066.md#packages-and-boot-files) and [earlier source review](docs/PREVIEW-064.md#distribution-review) recorded. Enrolled QEMU firmware refused all four original 0.6.4-1 DVDs. [Eight live starts with Debian EFI files](BUILD.md#secure-boot-results-on-temporary-copies) passed on temporary copies. A [temporary installation test](BUILD.md#results-on-disposable-nvme-disks) also passed 20 starts with enrolled QEMU firmware, including recovery. | Complete license, attribution, source, signing and Secure Boot review. Test each release format. Publish limitations, support dates and a security contact. Check clean downloads and recovery. |

Record the evidence for each [completed item](#progress). The ARM64 hosting item records the first-pass decision above. For other blocked trials, record the blocker and keep the box open.

The [ordered AI checklist](#7-ordered-ai-checklist) starts at **71 of 71**. First comes **Ask Blasto**, which explains a system message through [Blasto Core](https://github.com/blastoinc/core). The AI items have their own budget and stay outside this count.

## Time and budget

**The next decision needs a small trial.** Allow 1–2 hands-on hours for both editions on one prepared host. Measure that work before estimating fixes or committing to a release date.

### What we measured

The [first commit](https://github.com/blastoinc/os/commit/4d62c59a8113b895a07ca427dd9b575cfb1e8134) was at 22:58:57 UTC on December 24, 2026. The [Common Apps merge](https://github.com/blastoinc/os/pull/95) was at 21:03:32 UTC on December 25. That first QEMU-tested pass with Common Apps spanned **22 hours, 4 minutes and 35 seconds**. It includes unattended builds and tests. It cannot establish hours billed or time remaining.

The [automated Desktop trials](RESULTS.md#desktop-on-an-nvme-disk) each used two emulated CPUs, 4 GiB of RAM and an empty 24 GiB NVMe disk. Each phase includes the guest startup and shutdown. The totals include the final disk check and use unrounded times.

| QEMU guest | Graphical setup | First disk boot | Core recovery | Restored boot | Machine time |
| --- | ---: | ---: | ---: | ---: | ---: |
| x86-64 | 16m 55s | 2m 35s | 1m 47s | 2m 02s | **23m 20s** |
| ARM64 | 26m 02s | 3m 22s | 2m 30s | 3m 48s | **35m 45s** |

These runs used about 59 minutes of machine time combined. They exclude downloads and optional software. They do not predict the speed of a native hypervisor or the attention it will require.

The [Core console installation and recovery trial](RESULTS.md#installing-core-and-restoring-a-checkpoint-with-kvm) ran on a separate x86-64 Linux host with KVM. Setup, two disk starts, rollback and the restored start took **72.5 seconds** altogether. This excludes the build and live boots. The edition, storage, host and tests differ from the Desktop trials above.

The [graphical Desktop test](RESULTS.md#installing-desktop-and-restoring-a-checkpoint-with-kvm) on x86-64 Linux took **193.4 seconds** for five stages with active KVM. It included two disk starts before recovery and a graphical sign-in after rollback. This run used an 8 GiB VirtIO disk. The time excludes building and checking the ISO. Use the host trial below to estimate hands-on hours.

The [offline NVMe trials with VM Check](RESULTS.md#five-offline-starts-per-preview) used the same five stages for both editions and both CPU targets. These checks included cancellation and a second owner sign-in. The times are machine time under software emulation.

For 0.6.6-1, the [four builds and four NVMe trials](docs/PREVIEW-066.md#measured-machine-time) totaled **294.4 minutes of machine time**. This total excludes the separate driver, packaging, application and code reviews.

All [four 0.6.4-1 preview ZIPs](docs/PREVIEW-064.md#time-to-rebuild-and-test) were ready in 89 minutes. The full run through the last installation and restore took 105.1 minutes elapsed. Their eight jobs added up to 156.4 minutes on the test host. Keep this machine time separate from the hands-on VM estimate.

### What to budget for VM testing

Choose one row. Each larger scope includes the smaller ones. The assumption is 30–60 minutes of active work per clean installation with the hypervisor installed and media already downloaded.

| Scope | Clean installations | Estimated hands-on time |
| --- | ---: | ---: |
| Try Desktop once | 1 | 30–60 minutes |
| Try Desktop and Core once on one host | 2 | 1–2 hours |
| Repeat both editions on fresh VMs on that host | 4 | 2–4 hours |
| First pass on all six host and product combinations | 12 | 6–12 hours |
| Two passes on all six combinations | 24 | 12–24 hours |

### Where the 160-hour estimate came from

The original estimate combined 12 hours for installs with 52 hours for possible hypervisor issues, 48 for desktop and app work and 48 for reliability checks and fixes. The final 148 hours were a contingency allowance. No test established that those hours are necessary. Use measured work for the next estimate.

For each [trial record](docs/VM-TRIALS.md), separate active work from download and restart time. For two passes, double the sum of the first 12 hands-on times and divide the minutes by 60. Replace each estimate with actual time when the repeat finishes. Estimate each reproducible defect and its retest separately. Report any blocked combination alongside the estimate.

Budget physical devices, Windows dual boot, service tests, signing, publication and support separately. Multiply estimated labor hours by the applicable rate and add hardware, licenses and other one-time costs. Leave unknowns open until measured or quoted. A release date also depends on access to the required hosts and publisher approvals. Future AI work has its own budget.

## How changes reach main

1. Pick one behavior or documentation topic. Start from current `main`, open a focused branch and record any unresolved decisions in [QUESTIONS.md](QUESTIONS.md).
2. Follow [BlastoSpec](spec/README.md). List affected operations in every PR. For behavior changes, include the implementation, revision, ordinary examples, boundaries, failures and a trusted runner. Explain why existing examples still apply to documentation-only changes.
3. Run `scripts/check`. Test both native targets and distinguish emulation from physical hardware. Exercise boot, installation, recovery and distribution changes end to end on disposable systems. Keep machine identifiers, private logs, account details and installation kits out of Git.
4. Open a PR with evidence and remaining limits. Request Codex review on the exact commit. Resolve findings, rerun checks and obtain fresh review after changes.
5. Merge through the PR only when the reviewed commit is current, checks pass and blocking feedback is resolved. Verify the resulting commit on `main` and update the [recorded results](RESULTS.md). The [repository rules](AGENTS.md) also apply to this plan.

## Progress

[View the setup and recovery screenshots](docs/screenshots/README.md) or [open the complete PDF](https://media.githubusercontent.com/media/blastoinc/os/main/docs/screenshots/Blasto-OS-Screenshots.pdf). The captions identify the tested systems and the steps each image shows.

See [goals](GOALS.md) and [open questions](QUESTIONS.md). Check a milestone only after recording its evidence. Earlier Ubuntu guest results do not establish Debian compatibility.

- [x] Define architecture, budgets and release criteria.
- [x] Build and test the native Blasto adviser on amd64 and arm64 ([test instructions](BUILD.md), ARM64 via QEMU user mode).
- [x] Boot both Debian Core images through UEFI and run the adviser as an ordinary user ([Debian migration](BUILD.md#debian-guest-migration)).
- [x] Start both live editions twice on each of [four emulated CPU models](RESULTS.md#four-emulated-cpu-models). Keep real device testing separate.
- [x] Verify DHCP, local gateway lookup, package persistence and offline diagnostics after reboot in [both QEMU guests](RESULTS.md).
- [x] Verify [DHCP after installation and rollback](RESULTS.md#installed-guest-networking) with a different emulated Ethernet address on both CPUs.
- [x] Verify five [emulated Ethernet adapters](RESULTS.md#emulated-ethernet-adapters) with isolated DHCP on both Core ISOs.
- [x] Refresh three [signed Debian indexes](RESULTS.md#signed-debian-packages-on-an-isolated-network), simulate an upgrade, install a package over a restricted network and restore the original package state on each CPU.
- [x] Verify [public DNS, HTTPS, signed APT indexes and an upgrade simulation](RESULTS.md#public-debian-updates) before and after rollback on both CPUs.
- [x] Apply a [package upgrade from Debian](RESULTS.md#debian-package-upgrade-and-rollback) and restore the stable version on both CPUs.
- [x] Exercise [simulated Wi-Fi association, reconnection and cleanup](RESULTS.md#simulated-wi-fi-after-installation-and-recovery) on both Desktop CPUs before and after a Btrfs restore.
- [x] Verify [Debian firmware lookup and offline package checks](RESULTS.md#offline-wi-fi-firmware-check) for both CPU catalogs and both installed Core guests. Keep optional firmware separate from the OS.
- [ ] Verify wireless hardware and firmware on physical amd64 and ARM64 machines. The [kernel file inventory](RESULTS.md#kernel-driver-files) is available for selecting adapters to test.
- [x] Exercise LXQt and a local Firefox page on two disposable [Debian guests](RESULTS.md).
- [x] Check [Desktop input and sound](RESULTS.md#desktop-input-and-sound) through an emulated USB keyboard, tablet and HDA output on both QEMU architectures. Verify [guest resolution changes](RESULTS.md#changing-resolution-in-lxqt), keyboard input and pointer accuracy at 800 × 600 and after switching back.
- [x] Boot the [UEFI live ISO](RESULTS.md#live-iso) twice per architecture and profile without an attached hard disk or network.
- [x] Exercise the [CLI and graphical installer](INSTALL.md) and boot a new virtual disk in [QEMU](RESULTS.md#virtual-disk-installation).
- [x] Offer an [optional last step](INSTALL.md#choose-common-apps) for the owner. Ask about the first activity, let people select browsers and common apps individually, then request separate desktop shortcuts. Keep a standalone entry point on both editions. See the [QEMU installation and restore results](RESULTS.md#common-apps-after-installation).
- [x] Verify an [offline Chromium installation and shortcut launch](RESULTS.md#install-chromium-and-open-the-shortcut) on Desktop and [online htop installation and recovery](RESULTS.md#install-htop-from-debian-online) on Core for both CPUs in QEMU.
- [x] Measure five [offline Core boots](RESULTS.md#core-measurements) per architecture on QEMU.
- [x] Measure five [offline Desktop boots](RESULTS.md#desktop-measurements) per architecture on QEMU.
- [x] Compare [installed Core and Desktop with Debian 13](RESULTS.md#installed-footprints-compared-with-debian) on both CPU architectures in QEMU. Include all idle RAM misses.
- [ ] Repeat the installed system comparison on physical machines and publish the device results.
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

The adviser takes observations from a collector and returns advice. It performs no package operations and needs no root access. A device driver being loaded is weaker evidence than a successful functional test.

| Observation | Expected advice |
| --- | --- |
| Wi-Fi interface successfully scans in a controlled test | Report scan success. Leave internet connectivity unverified. |
| No interface, confirmed missing firmware and matching signed package available on the USB | Offer offline repair and show the package name. |
| Confirmed missing firmware with no matching offline package | Explain the missing file and alternate connection options. |
| Radio disabled by a hardware switch | Ask the user to enable the radio before attempting software changes. |
| Probe unavailable or observations conflict | Show unknown and preserve the reason. Never suggest guessing a driver. |

Treat these rows as target behavior. Cover each row with Blasto tests. Include a fixture where a driver binds but the device fails its functional test. Compare the result with real hardware before advertising detection support.

### Where the code lives

Write repeatable system decisions in [`.blasto` files](src/). Use the same policy from the terminal, graphical installer and tests. Keep operating system access, user prompts and package operations in small adapters. Compile through Rust for each CPU. The target computer does not need a compiler.

| Responsibility | Blasto programs | Integration |
| --- | --- | --- |
| Hardware and VM advice | `adviser`, `guest-check`, `virtualization` | Read device observations, explain missing evidence and leave hardware changes to the owner. |
| Planning and safe installation | `plan`, `install`, `install-action`, `storage-action`, `windows-action` | The shared backend checks the actual disk and drives the existing partition and filesystem tools. The Windows wizard prepares a separate reservation. |
| Accounts, data and rollback | `account-action`, `home-action`, `snapshot`, `transaction`, `kernel-action`, `efi-action`, `recovery` | Use Linux accounts, LUKS2 where selected, Btrfs, APT, initramfs and GRUB. |
| Software choices | `common-app`, `app-choice`, `stack-action`, `engine-choice`, `engine` | Keep Debian packages, on-demand Blasto clients, service consent and Docker permissions separate. |
| Measurements and distribution | `budget`, `download` | Read actual guest statistics and map supported CPU and edition pairs to release filenames. |

Keep Linux, firmware interfaces, core Debian services and LXQt under upstream maintenance. Track versions and pin build inputs so a tested image can be reproduced and compared with its successor.

## 2. Boot Core twice

Build separate UEFI disk images from one shared package list with architecture-specific boot packages. Use Debian's standard linux-image-amd64 and linux-image-arm64 kernel families with matching initramfs images. Use signed trixie, trixie-updates and trixie-security repositories. Review each non-free-firmware package before including it. Record package versions, source repositories and checksums for each artifact. Rebuild the test environment from Debian packages. Do not reuse previous Ubuntu VM disks or package caches.

- Boot QEMU q35 with OVMF on x86-64 and QEMU virt with AAVMF on ARM64. Exercise the bootloader from disk.
- Reach an unprivileged console, run the Blasto adviser, obtain a network lease, resolve a host and install a small package from a trusted repository.
- Reboot and confirm package persistence. Also boot without a network and confirm diagnostics remain available.
- Keep serial logs private. Publish sanitized results and the exact build inputs. Emulation proves the boot flow only.

## 3. Build a desktop people can try safely

Use the same UEFI live ISO approach for amd64 and arm64. The CLI is available in both editions. Desktop adds the GTK installer and LXQt. Start offline with a new virtual disk. Check keyboard-only setup, contrast, large text, small screens, display scaling, audio, video playback, suspend and a second display where available.

### From download to first sign-in

1. **Choose the edition and CPU.** Select Desktop for a graphical system or Core for the console. Check the download and extract the ISO if it came in a ZIP. Keep the [standard Desktop ISO](RESULTS.md#one-desktop-iso-for-setup-and-recovery) for offline checkpoint recovery. Core users should keep their Core ISO. For a [private VM trial](docs/VM-TRIALS.md), use UEFI, two virtual CPUs, 4 GiB of RAM and a blank 24 GiB virtual disk.
2. **Inspect before writing.** Boot the live system. Run `blasto-guest` and `blasto-install --preview`. Check the CPU, storage controller, model, capacity and proposed layout. Stop if the information is missing or different from the VM settings.
3. **Choose a local account.** Use a local administrator with a password for normal testing. A deliberately selected disposable preview account has no administrator rights. On storage-enabled builds, offer a [separate encrypted home](INSTALL.md#optional-encrypted-home) with its own passphrase. Plain installations are unencrypted.
4. **Review optional software.** Allow the owner to skip Docker and [all optional products](#before-item-1--optional-product-setup). An unavailable download must leave an offline base installation possible. Display the choices and the target disk before the final decision.
5. **Confirm the disk.** The [terminal and graphical installers](INSTALL.md#use-graphical-or-terminal-setup) use the same checks. An ordinary installation requires a recognized, blank virtual disk. Reject ambiguous, busy or unsuitable targets. Let the owner cancel before writing. Show [disk check progress](RESULTS.md#progress-before-the-first-disk-write) as each range is read. At 100% the check is finished and setup continues. Prepare EFI, the Btrfs system and the first verified checkpoint before installing the bootloader.
6. **Start from the installed disk.** Shut down, detach the ISO and boot the VM. Sign in, run `blasto-status`, check the filesystem and package state and reboot once more. Confirm that no setup media, internet connection or service account is required.
7. **Finish with Common Apps.** Ask the owner what they want to do first. Start with no optional selections. Show browsers, work and study, media, creative tools and development choices. Firefox ESR and a terminal come with Desktop. Offer Chromium and GNOME Web separately. Allow a shortcut decision per app, show the final list, use signed Debian packages and verify the result. Skipping leaves the guide available from the menu and through `blasto-apps`.

The [app catalog](INSTALL.md#choose-common-apps) covers 18 Desktop choices and six Core choices. Installed apps can receive shortcuts offline. A Btrfs restore can remove an installed app while preserving its shortcut in the owner's home directory. Check the target before reopening or reinstalling it.

### Installing beside Windows

Keep the [Windows wizard and its paired ISO](WINDOWS.md) private during development. The Windows wizard checks its matching ISO, UEFI, GPT and available unallocated space. If more space is needed, the owner uses Windows Disk Management in a backed-up test VM. The wizard does not automatically shrink the Windows volume.

Require explicit confirmation of the proposed reservation. Create only the new boot and system partitions. The matching installer must recheck the reservation, reject occupied space and preserve Windows data, EFI, Microsoft Reserved and recovery partitions. Keep Windows first in the boot menu. A simulated EFI program currently exercises the handoff. Actual Windows startup, repair, interrupted setup and both boot choices still need Windows testing.

### Developer tools

Offer [Docker Engine, Compose and Buildx](CONTAINERS.md) as optional packages. Do not add the local owner to the privileged Docker group by default. Check a local container without registry access, then confirm a later image and named volume survive rollback. A downloadable CLI container is a separate deliverable and uses its host's kernel.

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

### Updates and recovery

Use [Debian's signed repositories](UPDATES.md) for Trixie, point updates and security fixes. Review backports individually. Refresh pinned build inputs through a PR, rebuild both CPU targets and test a live install, an upgrade from an earlier build and rollback. Test a major Debian migration separately. Keep the [Blasto APT channel](release/README.md) separate until the publisher, certificate, endpoint and rotation procedure are approved.

**Use Btrfs system snapshots for the first release.** This keeps the standard Debian package workflow and avoids maintaining two complete A/B system images. The [checkpoint rules](RECOVERY.md#disk-layout) cover the active system, configuration, kernel, initramfs and package state together. Verify space and the checkpoint before a package transaction. Stop if either check fails.

Keep home, logs, Docker and containerd data on separate subvolumes. Account settings can roll back with the system. The EFI partition needs its own repair path. A checkpoint on the same disk cannot recover a lost disk. Maintain separate backups. On builds with encrypted home, test a wrong passphrase, cancellation and recovery while home remains locked.

Retain a working kernel. Try the previous kernel for one boot if the newest one fails. For system rollback, boot the matching recovery media, review the disk and checkpoint, restore and reboot. Confirm that newer home files still open and check persistent application data for compatibility. Repeat with a failed update, low space, a power cut and a missing EFI loader.

### What people will download

Start with a ZIP containing the matching installer ISO, instructions, checksums and inventory. On a Mac, extract the ISO, create a new Linux VM in Parallels or Fusion and attach the ISO. On Windows, create a new Linux VM in Workstation or a Generation 2 VM in Hyper-V. Test the installer route first. When a ready-made disk is offered, qualify its import separately.

| Target | Planned download and proof |
| --- | --- |
| Apple silicon Mac | arm64 Core and Desktop ISOs for Parallels Desktop and VMware Fusion. Verify UEFI installation and recovery in both products. |
| Intel Mac | amd64 ISOs for compatible versions of Parallels Desktop and Fusion. Test VMDK import for Fusion. |
| Intel or AMD Windows PC | amd64 ISO and VMDK for VMware Workstation. Test the ISO and VHDX in Hyper-V Generation 2. |
| Other VM hosts | Test amd64 VDI in VirtualBox and matching QCOW2 disks in QEMU/KVM and UTM. Validate a native Parallels export on a second Mac before offering a bundle. |
| Container users | Test both CPU-specific Docker archives, the combined OCI archive and offline imports. Confirm the publisher namespace, then publish a versioned multi-platform image to Docker Hub and verify its digest on each CPU. |
| Physical systems | Offer only tested CPU and model combinations with verified boot media, recovery instructions and a documented firmware policy. Keep board-specific ARM images separate. |

Availability depends on the [distribution checks](DOWNLOADS.md). The current previews remain unqualified. Test converted disks for the expected virtual size and sector contents. For QCOW2, [test two independent copies](RESULTS.md#two-independent-copies-of-each-qcow2-disk) before distribution. Each should get a different machine ID, retain it across restarts and keep its own home files. Require direct import and boot on the target product. Exclude personal accounts, test credentials, private service data and machine identifiers from distribution images.

Publish qualified builds through [GitHub Releases](https://github.com/blastoinc/os/releases) and the [project page](https://blasto.dev/os/). Sign the checksum manifest, document the verification key and provide package inventories, corresponding source, third-party notices, build instructions, support dates, known limitations and rollback instructions. The [MIT license](LICENSE) covers original project work. Review Debian packages, firmware, branding and other rights separately. Keep private development kits outside public downloads.

## 6. Mac and Windows VM release gate

The [host test sheet](docs/VM-TRIALS.md) has six rows. Test Parallels Desktop and VMware Fusion on Apple silicon and Intel Macs, then VMware Workstation and Hyper-V Generation 2 on x86-64 Windows. Each row has four cells, one fresh installation of each edition and one repeat of each. Use an independent empty VM for the repeat. Windows on ARM and running directly on Apple silicon hardware are separate targets.

For every cell, save the build revision, media digest, product version, CPU, firmware, controller, network, display, failure step and active minutes. Check live startup, cancellation, offline installation, first boot, reboot, keyboard, pointer, graphics, networking, updates, an app install, rollback and shutdown as applicable. Test optional guest tools separately. Keep host security settings intact. Stop if unsigned development media cannot boot under the required settings.

A Blasto guest inside a VM and [hosting a VM from Blasto](VM-HOST.md) need different tests. For hosting, verify the local user session, virtual disk, UEFI, console and shutdown. Record whether hardware acceleration actually ran. A device node, a converted disk or a working QEMU session alone cannot establish support for another hypervisor.

- [x] Check [live VM advice](RESULTS.md#live-vm-advice) with no disk, a new disk and a disk containing an installed system on each CPU.
- [x] Record [storage discovery](RESULTS.md#guest-storage-controllers) for five emulated controllers on each CPU. PVSCSI is unavailable on this ARM64 kernel.
- [x] Check [UEFI boot, installation and Btrfs recovery](RESULTS.md#starting-and-recovering-from-a-virtual-disk) on QEMU NVMe and VirtIO SCSI on both CPUs and AHCI on amd64. Repeat with [Desktop and a 24 GiB NVMe disk](RESULTS.md#desktop-on-an-nvme-disk) and with [a fixed firmware display](RESULTS.md#desktop-on-a-firmware-display) on each CPU.
- [x] Boot Core twice from [read-only emulated USB storage](RESULTS.md#emulated-usb-boot) on each QEMU architecture. Repeat with [Core and Desktop extracted from all four preview ZIPs](RESULTS.md#booting-the-extracted-isos) and [two more emulated USB controllers](RESULTS.md#two-more-usb-controllers). Trace the live drive to each of [three USB controller models](RESULTS.md#three-usb-controller-models) on both CPUs and editions.
- [x] Verify [offline setup and Btrfs recovery from emulated USB](RESULTS.md#installation-from-emulated-usb) on amd64 and arm64 with the Core CLI and Desktop GUI.
- [ ] Make separate ARM64 and amd64 UEFI media available. Confirm storage controller support on each target hypervisor and verify offline startup on physical removable media.
- [x] Provide [CLI and GUI setup](INSTALL.md) with the same native policy, whole-disk checks and cancellation on blank QEMU disks. Direct checks on Mac and Windows remain below.
- [x] Check [virtual sizes and sector contents](DOWNLOADS.md#build-and-check-local-disk-formats), then [start each planned disk format twice](RESULTS.md#booting-exported-disks) under QEMU. Verify that files in home and on the system disk survive a restart. Test each vendor’s import process separately.
- [ ] Boot and install on the [required Mac and Windows products](GOALS.md#required-hardware-and-vm-hosts). Test the desktop and recovery there, including on a clean second VM. Use the [host test sheet](docs/VM-TRIALS.md) to track repeat runs and hands-on time.
- [x] Test [Docker Engine, Compose and Buildx](RESULTS.md#developer-vm) in the optional developer VM with a local image. Exercise missing service and permission reports.
- [x] Select [optional Docker packages](RESULTS.md#docker-selected-during-setup) in the Core terminal installer and check the restricted daemon, Compose and Buildx before and after rollback on both CPUs.
- [x] Check [Docker and signed test packages together](RESULTS.md#docker-and-optional-products-together) in graphical setup and after Btrfs recovery on both CPUs.
- [x] Retest Docker with [on-demand Blasto product downloads](RESULTS.md#on-demand-setup-and-separate-consent) and required Blasto Core. Keep the base OS installable offline.
- [x] Document [optional VM hosting and hardware acceleration](VM-HOST.md) separately from running Blasto OS as a guest.
- [x] Verify two [accelerated amd64 Core boots](RESULTS.md#native-hosts-and-acceleration) with KVM active in QEMU on Linux.
- [x] Verify installation and rollback on an amd64 Linux host with active KVM for [Core](RESULTS.md#installing-core-and-restoring-a-checkpoint-with-kvm) and [Desktop](RESULTS.md#installing-desktop-and-restoring-a-checkpoint-with-kvm). Confirm that a home file survives each restore.
- [x] Build Blasto natively on an [ARM64 Linux host](RESULTS.md#all-23-blasto-programs-on-arm64). Match the x86-64 compiler output and execute all 23 Blasto programs directly across 616 selected examples.
- [x] Verify [two offline ARM64 live boots](RESULTS.md#native-hosts-and-acceleration) using QEMU TCG on an ARM64 Linux host. Check the guest ISO before and after both boots.
- [x] Open a [per-user libvirt session in Virtual Machine Manager](RESULTS.md#virtual-machine-manager-inside-desktop) on both installed Desktop guests. Start an isolated UEFI program in a nested software-emulated VM.
- [x] Create a [complete Core guest in Virtual Machine Manager](RESULTS.md#running-core-inside-desktop) on both Desktop architectures by importing an installed disk. Check the graphical console, keyboard, storage and two offline boots under software emulation.
- [x] **ARM64 VM hosting accepted for the first pass.** [Two nested Core starts passed with an emulated outer CPU](RESULTS.md#core-inside-an-emulated-arm64-machine). [Hardware acceleration passed on x86-64 Linux](RESULTS.md#two-accelerated-desktop-boots-inside-desktop). [Native ARM64 KVM remains unverified](#first-pass-decision-on-arm64-kvm).

## 7. Ordered AI checklist

**All 20 features are planned. Implementation is on hold until the non-AI work is complete.** Finish sections 1–6 and record evidence for the [OS goals](GOALS.md), including installation, Btrfs recovery, upstream updates, optional app setup, hardware and VM qualification, and distribution. Any open non-AI checklist item keeps this phase on hold. The [ARM64 hosting decision](#first-pass-decision-on-arm64-kvm) applies only to the first pass.

Every feature in items 1–20 must use [Blasto Core](docs/ai/README.md#required-blasto-core-integration) (`blastoinc/core`) for AI requests. Verify each integration against Core before marking its item complete. Boot, setup, updates and recovery must continue to work without the Core service.

Work in numerical order from 1 to 20. Each entry has a matching scenario and acceptance test in the [AI feature notes](docs/ai/README.md). Complete the BlastoSpec, implementation, tests, Codex review and merge for one feature before starting the next. Mark it complete only after verifying the merge on `main`. Using these features must remain optional for the person running Blasto OS.

For every feature, show the proposed data and destination before sending anything. Allow editing and cancellation. Respect Core permissions and spending limits. Keep ordinary controls available if Core denies the request or goes offline. Never call a model provider directly. Use the normal confirmation path for changes. Verify success, cancellation, denial and service failure on both CPU families. The acceptance checks below add one concrete test per feature.

### Before item 1 — optional product setup

**The base OS must succeed with Skip selected.** Link-only choices work without deploying services. On a build with an approved feed, let people choose Vibe, Bots, Pulse, Command Center, Node or Blasto Core individually. Make the Core dependency visible. Download [Stack Installer](https://github.com/blastoinc/stack-installer) and selected products on demand. Keep the clients, installer, AI components and models off OS media.

Check the publisher, CPU and integrity before use. In an explicitly enabled unsigned development build, require independently reviewed checksums over HTTPS, a prominent warning in both installers and a distinct approval before downloading. Show the warning again during service setup and retries. Never switch to unsigned mode on a signature failure.

After sign-in, show the [full service list](APPS.md#confirm-services-separately) even for a single desktop app. The current stack includes Core, Bots, Pulse, Vibe and Command Center. Ask separately before starting Stack Installer. Explain local or cloud destinations and any charges from the user's own provider. Wait for success before installing the selected clients. If deployment stops partway, inspect service state before retrying. Declining must leave the OS usable.

Every Blasto product is free, with no license key, trial, invitation or billing step. Visiting a page and installing software are separate decisions.

- [x] **Keep installation media free of Blasto products.** Retire private bundles. Support a local offline base and optional menu links.
- [x] **Offer [on-demand Blasto products during CLI and graphical setup](APPS.md).** Start on Skip. Every product requires Blasto Core. Let people choose desktop apps individually. Show the full stack and get separate consent before [Stack Installer](https://github.com/blastoinc/stack-installer) sets up Core and AI service components. Check [cancellation, retry and recovery](RESULTS.md#on-demand-setup-and-separate-consent) using isolated HTTPS fixtures on both CPUs. Keep an offline fallback when a download fails.
- [x] **Check [unsigned development downloads](APPS.md#unsigned-development-only).** Require explicit approval, keep separate service consent and test the CLI and GUI in isolated VMs. Keep this path out of standard builds.
- [x] **Verify [offline fallback](RESULTS.md#missing-or-changed-installer-downloads).** Reject unavailable or changed Stack Installer downloads before writing. Check both interfaces with signed and unsigned test packages.
- [x] **Remove trials and signup.** Every product is free. A link opens the product page and nothing else.
- [x] **Check private amd64 startup.** In [graphical setup with a local owner](RESULTS.md#private-amd64-application-startup), install Vibe, Bots, Command Center and Node together. Check the chosen links on both boots and launch each product after rollback.
- [x] **Check installer choices.** Exercise skip, single and multiple selection, unavailable packages, cancellation and offline use. [Verify package and link choices](RESULTS.md#installing-an-app-with-a-trial-link) after reboot and rollback on amd64 and arm64 with signed test packages.
- [x] **Check compact setup.** Verify [keyboard navigation and large text](RESULTS.md#setup-on-small-displays) with all six products on small virtual displays.
- [x] **Check the browser.** Open the selected shortcut and [verify the active Firefox address](RESULTS.md#installed-trial-shortcuts) on each CPU before and after recovery.
- [x] **Repeat the browser and selection checks.** [Six fresh Desktop installs](RESULTS.md#installed-product-checks-after-the-link-change) covered Firefox, selected clients and an unavailable installer before and after Btrfs recovery on both CPUs. The tests used an offline browser and a private test service.
- [ ] **Verify the products.** Verify the authorized signature and live [GitHub Releases](APPS.md#verify-a-published-debian-package) download of each supported build and Stack Installer on both CPUs. Test refusal and service outages. Confirm a failed setup leaves the OS usable before starting item 1.

### [Everyday help](docs/ai/README.md#everyday-help)

- [ ] 1. **Ask Blasto** explains a system message from the terminal or System Report.
  - **Check** — Explain a failed service using the supplied evidence and identify missing facts.
- [ ] 2. **Find my settings** opens the right desktop panel for a requested change.
  - **Check** — Open display settings for “make text larger” and leave the scale unchanged.
- [ ] 3. **Explain this command** points out side effects and required privileges before execution.
  - **Check** — Identify a file overwrite without executing the command.
- [ ] 4. **Find my file** searches by description within folders the user chooses.
  - **Check** — Find an allowed document and exclude results reached through links outside the selected folders.
- [ ] 5. **Accessibility setup** previews changes to text, contrast, keyboard and pointer settings.
  - **Check** — Preview a change and restore the original settings on cancellation.

### [Hardware and performance](docs/ai/README.md#hardware-and-performance)

- [ ] 6. **Wi-Fi doctor** distinguishes radio, firmware and connection problems.
  - **Check** — Show a hardware switch first when the radio is blocked. Keep internet access unverified until tested.
- [ ] 7. **VM setup coach** helps choose CPU, firmware and storage settings for Mac and Windows hosts.
  - **Check** — Recommend arm64 for an Apple silicon guest and flag untested hypervisor versions.
- [ ] 8. **Battery coach** relates power use to measured background activity.
  - **Check** — Compare two measurements and withhold battery advice on a VM without battery data.
- [ ] 9. **Slow boot report** identifies what delayed startup.
  - **Check** — Distinguish a dependency on the critical path from a long task running in parallel.
- [ ] 10. **Disk space guide** explains usage by files, caches, containers and shared Btrfs data.
  - **Check** — Account for shared Btrfs extents and avoid promising space that deleting a snapshot would not free.

### [Updates and recovery](docs/ai/README.md#updates-and-recovery)

- [ ] 11. **Update preview** summarizes package changes, free space and checkpoint readiness.
  - **Check** — Report an insufficient metadata reserve before an upgrade and leave APT untouched.
- [ ] 12. **Snapshot explorer** compares two system checkpoints.
  - **Check** — Identify a kernel or package change and explain why newer home files are outside the comparison.
- [ ] 13. **Rescue assistant** explains failed boots and verified recovery choices from live media.
  - **Check** — Exclude a damaged checkpoint and require the normal restore confirmation.
- [ ] 14. **Backup check** identifies what a system snapshot leaves unprotected.
  - **Check** — Identify home, logs, container data, the EFI partition and loss of the entire disk as separate risks.
- [ ] 15. **Support report** prepares a redacted summary for the user to review before sharing.
  - **Check** — Strip identifiers and private values from test logs and send nothing on cancellation.

### [Development and collaboration](docs/ai/README.md#development-and-collaboration)

- [ ] 16. **Vibe setup** suggests optional Blasto apps for a project.
  - **Check** — Explain dependencies and leave selection and installation to the user.
- [ ] 17. **Project setup** identifies Debian dependencies in an approved project folder.
  - **Check** — Suggest packages from a manifest without running project scripts.
- [ ] 18. **Docker doctor** explains a container failure using selected logs.
  - **Check** — Diagnose a port conflict without requesting privileged daemon access.
- [ ] 19. **Build comparison** compares x86-64 and ARM64 build reports.
  - **Check** — Identify an architecture mismatch from two build reports and cite the relevant lines.
- [ ] 20. **Core job routing** compares eligible workers by privacy, cost and availability.
  - **Check** — Respect project access and paid fallback settings. Leave a job unsubmitted when no route qualifies.
