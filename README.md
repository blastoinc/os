<picture>
  <source media="(prefers-color-scheme: dark)" srcset="branding/blasto-lockup-dark.svg">
  <img src="branding/blasto-lockup-light.svg" alt="Blasto" width="196">
</picture>

# Blasto OS

A lightweight desktop and command-line Linux distribution based on **Debian 13 (Trixie)**. Blasto OS targets 64-bit Intel, AMD and ARM systems, including virtual machines on Mac and Windows. New system tools are written in [Blasto](https://github.com/blastoinc/blasto).

**Coming soon (in development).** Track updates at [blasto.dev/os/](https://blasto.dev/os/). Core and LXQt Desktop boot from disk and from a read-only [live ISO](BUILD.md#live-iso) in QEMU on amd64 and arm64. See [tested configurations](RESULTS.md) and [local build instructions](BUILD.md). [Install from the terminal or desktop](INSTALL.md) on a blank virtual disk and restore the first Btrfs checkpoint from live media. Use disposable VMs for development. No release is qualified for a personal computer yet.

[Release progress](PLAN.md#work-remaining-for-the-first-release) · [Build](BUILD.md) · [Install](INSTALL.md) · [VM downloads](DOWNLOADS.md) · [Screenshots](docs/screenshots/README.md) · [Host a VM](VM-HOST.md) · [BlastoSpec](spec/README.md) · [Goals](GOALS.md) · [Full development and release plan](PLAN.md) · [Recovery](RECOVERY.md) · [Open questions](QUESTIONS.md) · [Licensing](LICENSING.md)

[![Blasto OS in an amd64 Debian QEMU guest](evidence/amd64/desktop.png)](RESULTS.md)

[View 500 distinct screenshots in one PDF](https://media.githubusercontent.com/media/blastoinc/os/main/docs/screenshots/Blasto-OS-Screenshots.pdf) (64.2 MiB) · [Browse on GitHub](docs/screenshots/README.md) · [Product setup](https://raw.githubusercontent.com/blastoinc/os/main/evidence/amd64/Blasto-OS-Product-Setup.zip) · [Windows setup](https://raw.githubusercontent.com/blastoinc/os/main/evidence/Blasto-OS-066-Windows-Screens.zip) · [Earlier screens](https://raw.githubusercontent.com/blastoinc/os/main/docs/screenshots/Blasto-OS-Screenshots.zip) (57.2 MiB)

**Try a private VM build.** On a [prepared Linux host](BUILD.md#host-prerequisites), run `scripts/build-iso arm64 desktop --preview-zip` for Apple silicon or `scripts/build-iso amd64 desktop --preview-zip` for Intel Macs and x86-64 Windows PCs. [Verify the ZIP and extract the ISO](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) before creating a disposable VM. Keep the [standard Desktop ISO](RESULTS.md#one-desktop-iso-for-setup-and-recovery) for offline checkpoint recovery. The [0.6.6-1 Core and Desktop trials](docs/PREVIEW-066.md#check-the-files) include ZIP and ISO checksums for each CPU. These images were built before the product page change. These previews are unsigned.

**First pass — [64 of 71 items closed](PLAN.md#work-remaining-for-the-first-release).** That includes 63 completed checks and the [ARM64 hosting decision](PLAN.md#first-pass-decision-on-arm64-kvm). Native ARM64 KVM acceleration remains unverified. [Three more ARM64 runners](RESULTS.md#arm64-device-checks-on-january-1) lacked `/dev/kvm`. The [installed checks](RESULTS.md#installed-product-checks-after-the-link-change) passed on both CPUs with test packages. Live product verification is still open.

Read [what remains before release](PLAN.md#work-remaining-for-the-first-release), [measured times and testing estimates](PLAN.md#time-and-budget) and the [evidence checklist](PLAN.md#progress). The full plan also covers the installer, optional services, release files and all 20 future AI features.

## Compatibility

| Host or hardware | Blasto OS guest or image | Required environment | Debian verification |
| --- | --- | --- | --- |
| Intel or AMD PC | amd64 | 64-bit UEFI | Pending |
| ARM64 computer | arm64 | UEFI, qualified per model | Pending |
| Apple silicon Mac | arm64 | Parallels Desktop and VMware Fusion | Pending |
| Intel Mac | amd64 | Compatible Parallels Desktop and VMware Fusion versions | Pending |
| Windows x86-64 PC | amd64 | VMware Workstation and Hyper-V Generation 2 | Pending |
| Linux build host | amd64 and arm64 | QEMU with OVMF and AAVMF | [Core and LXQt booted](RESULTS.md) |

Use the image matching the VM's CPU architecture. In the live session, run [`blasto-guest`](INSTALL.md#inspect-a-vm-before-setup) or open **Blasto VM Check** to inspect the guest hardware before setup. Mac and Windows are VM hosts. Windows on ARM, Raspberry Pi and direct installation on Apple silicon need separate evaluation. A boot in QEMU does not qualify a commercial hypervisor or a physical machine.

**Windows dual boot** has a [separate development installer](WINDOWS.md) for disposable VMs. The Windows wizard reserves free space. [Build a paired ZIP](WINDOWS.md#build-one-windows-kit) with `scripts/build-iso amd64 desktop --windows-kit` or substitute `arm64`. Dedicated media installs Blasto into the new partitions and adds a ten-second menu with Windows as the default. A real Windows boot remains unverified. Keep personal disks detached.

### Apps and commands

Debian uses APT, dpkg, systemd and the Linux kernel. Familiar commands such as `apt search`, `apt install` and `systemctl status` carry over. Choose packages built for Debian 13 and your CPU architecture. Avoid mixing Ubuntu repositories, PPAs or arbitrary Ubuntu .deb files into Debian. A compatible filename alone says little about library dependencies.

### Updates

Use Debian's signed Trixie repositories for the kernel, drivers and applications. The [update guide](UPDATES.md) explains how to check for upstream changes, review new build inputs and test upgrades on both architectures. The [code signing guide](docs/CODE_SIGNING.md) covers ISO, VM image and APT signatures, and Authenticode signing for `BlastoSetup.exe`. A public signed Blasto package channel is still pending.

## What we want to improve

| Common frustration | Design choice | How we will check it |
| --- | --- | --- |
| Background services consume memory on a small machine | Keep Core small. Add LXQt, a terminal, file manager, settings and Firefox ESR for Desktop. Make Docker and office tools optional. | Repeat the [QEMU comparison with Debian](RESULTS.md#installed-footprints-compared-with-debian) on physical machines. |
| An installer can leave a laptop without Wi-Fi | Show detected hardware before setup. [Look up a missing firmware file and verify an offline copy](docs/WIFI-FIRMWARE.md). Include redistributable firmware for qualified devices and explain gaps. | Install offline with a real adapter, reboot and reconnect. |
| An update can break the graphical login | Use Btrfs system snapshots and retain a known-good kernel. Keep user data separate. | Restore a bootable system and verify package state and user files after a failed update. |
| Graphical and terminal setup disagree | Give both interfaces the same Blasto checks, proposed disk layout, cancellation path and explicit confirmation. | Compare plans, test refusal on existing disks and reboot a clean VM. |

## What goes into each image

| Profile | Target contents | Idle RAM target | Installed disk target |
| --- | --- | ---: | ---: |
| Core | Console, wired networking, APT, diagnostics and recovery | ≤ 256 MiB | ≤ 3 GiB |
| Desktop | Core, LXQt, graphical setup and a closed browser | ≤ 768 MiB | ≤ 6 GiB |

The [installed comparison with Debian 13](RESULTS.md#installed-footprints-compared-with-debian) covers five cold boots per edition and CPU in QEMU. Both Desktop builds and ARM64 Core met both targets on every run. On x86-64, Core used a median of 262,152 KiB of RAM, 8 KiB over its target. The [memory experiment](RESULTS.md#memory-on-the-x86-64-console-edition) left the default unchanged.

Count installed firmware, application runtimes, boot files and recovery tools. Report snapshot growth, update headroom and compressed download size separately. Use the optional [developer VM](BUILD.md#docker-engine-guest) for Docker Engine, Compose and Buildx. Both CPU builds passed an [offline container test](RESULTS.md#developer-vm).

The [Btrfs checkpoint tests](RECOVERY.md) restore the system separately from home, logs and container data. Keep independent backups for a lost or damaged disk.

To run containers in the guest, [build with optional Docker Engine](CONTAINERS.md#choose-docker-in-setup). Select Docker, Compose and Buildx together during setup or skip them. Blasto apps remain separate.

Build the [CLI container](CONTAINERS.md) for amd64 or arm64 to try the native adviser with Docker. A local build can also export offline Docker archives and a combined OCI image.

## What we write in Blasto

The [source directory](src/) contains native tools for hardware advice, resource reporting, recovery checks and installation decisions shared by the CLI and GTK interfaces. Update decisions also belong in `.blasto` files. Compile them through Rust for each architecture. Linux, Debian drivers, GRUB, APT and LXQt remain upstream components.

### Local accounts

The [installer](INSTALL.md#local-sign-in) sets up a local administrator named `blasto`. You can sign in and use `sudo` without registering online. A disposable preview account offers automatic login without administrator rights. Standard installations are unencrypted. On [storage-enabled media](BUILD.md#build-with-encrypted-home), a local owner can [protect `/home` with LUKS2](INSTALL.md#optional-encrypted-home) using a separate passphrase. The system, logs, container data and EFI remain unencrypted.

### Choose everyday apps

At the local owner’s first Desktop sign-in, [Common Apps](INSTALL.md#choose-common-apps) asks what you want to do first. Pick browsers, office apps, media tools or developer tools and decide which apps get a desktop shortcut. Everything is optional. Reopen it from the menu or run `blasto-apps` on Desktop or Core. Disposable preview accounts skip this step. Browsing the catalog and adding shortcuts for installed apps work offline.

### Optional Blasto products

**The base OS works offline.** The standard Desktop build offers optional links to product pages. On a [build with verified downloads](APPS.md#choose-products-in-setup), pick apps individually. Every product requires Blasto Core. Setup downloads [Stack Installer](https://github.com/blastoinc/stack-installer) on demand. After sign-in, review and approve the full service stack separately. Only then can the selected clients install. Declining leaves the OS usable.

**Unsigned development packages** require [an explicit build option and a separate warning](APPS.md#unsigned-development-only). Use them only in a disposable VM. Previews and product links work without accepting them.

Every Blasto product is free. [Product and service qualification](PLAN.md#before-item-1--optional-product-setup) comes before AI item 1.

An [earlier x86-64 test](RESULTS.md#private-amd64-application-startup) installed Vibe, Bots, Command Center and Node from retired test media. It verified startup after recovery. Commercial releases still need verified downloads and service tests on both CPUs.

## Future ideas

All [20 AI features](PLAN.md#7-ordered-ai-checklist) are planned in order, starting after all non-AI work is complete. Every feature will use [Blasto Core](docs/ai/README.md#required-blasto-core-integration) (`blastoinc/core`). The [feature notes](docs/ai/README.md) describe each idea and its acceptance test. No AI service is required to use Blasto OS.

## Contributing and licensing

Every change requires a pull request, a [BlastoSpec check](spec/README.md), Codex review of the latest commit, resolution of findings and passing checks before merge. See the [repository rules](AGENTS.md).

See the [Blasto artwork notes](branding/README.md) for logo attribution and local build checks.

Original Blasto OS work is copyright 2026 Blasto Inc. and uses the [MIT License](LICENSE). Software and firmware included in a system image retain their [upstream terms](THIRD_PARTY_LICENSES.md). Review [NOTICE](NOTICE) and the [image distribution checklist](LICENSING.md).
