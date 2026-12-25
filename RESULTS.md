# Debian guest evidence

Tested on **December 25, 2026 UTC** on a Linux x86-64 build host using QEMU 10.0.13 software emulation. These are development tests. Each guest uses a private copy of an official Debian 13 generic image from [20261217-2695](https://cloud.debian.org/images/cloud/trixie/20261217-2695/). The [image pins](vm/images.sha512) and [signed repository metadata and package pins](vm/sources.sha256) identify the base. Optional profile packages also come from Debian's signed package indexes.

| Guest | amd64 | arm64 |
| --- | --- | --- |
| Machine and firmware | q35, OVMF | virt, AAVMF |
| Linux kernel | 6.12.122+deb13-amd64 | 6.12.122+deb13-arm64 |
| Core | 2 virtual CPUs, 1 GiB RAM | 2 virtual CPUs, 1 GiB RAM |
| Desktop and kernel tests | 2 virtual CPUs, 2 GiB RAM | 2 virtual CPUs, 2 GiB RAM |
| Core provisioning and offline reboot | Passed | Passed |
| Desktop session and local browser rendering | [Passed](evidence/amd64/desktop.png) | [Passed](evidence/arm64/desktop.png) |
| Previous kernel, one boot | 6.12.117+deb13-amd64 | 6.12.117+deb13-arm64 |
| Current kernel on the following boot | 6.12.122+deb13-amd64 | 6.12.122+deb13-arm64 |

## Core measurements

Each column summarizes **five** offline cold starts of one provisioned guest. Numbers are medians with the minimum and maximum in parentheses. Both guests stayed within the [Core design targets](GOALS.md). These values apply to Debian Core on an ext4 development disk. The installed Btrfs layout and snapshots need separate measurements.

| Metric | amd64 | arm64 |
| --- | ---: | ---: |
| Memory used after 120 seconds, MiB | 211.11 (209.71–224.74) | 159.58 (155.67–163.20) |
| Disk used, MiB | 798.29 (798.29–798.30) | 904.16 (904.15–904.16) |
| Swap used, MiB | 0 | 0 |
| Guest CPU busy, final 10 seconds | 1.10% (1.10–2.09%) | 0.99% (0.79–2.93%) |
| Emulator launch to checked session, seconds | 128.90 (97.82–139.89) | 143.22 (97.32–165.51) |
| Packages installed | [325](evidence/amd64/packages.tsv) | [324](evidence/arm64/packages.tsv) |
| Local evidence | [Samples](evidence/amd64/measurements.json) · [Checksums](evidence/amd64/SHA256SUMS) | [Samples](evidence/arm64/measurements.json) · [Checksums](evidence/arm64/SHA256SUMS) |

Memory is MemTotal minus MemAvailable. Disk usage includes root, boot and EFI. The checksums identify the local disks, setup media and exported inventories after the last boot. Only the package lists and measurement data are shared. A comparison with a stock Debian installation is pending.

## What the checks established

- Core acquired a DHCP lease and resolved the local gateway on QEMU's restricted network. APT verified Debian's signed release and package index before installing GNU hello and Btrfs tools. The local Blasto package ran as an unprivileged user. The system shut down, then booted from its own virtual disk with no setup media or network device.
- Both offline consoles passed the Debian release, architecture, package, no-SSH-server, Wi-Fi advisory, resource and existing-partition checks. The absence of a Wi-Fi interface tests the diagnostic message. Real radios and firmware need their own trials.
- In the desktop previews, LXQt started the panel and PCManFM-Qt under Openbox. The network service and PipeWire socket were active. Firefox ESR rendered a local HTML file to a nonempty PNG in headless mode. The linked images are QEMU framebuffer captures of the two sessions after the browser closed.
- The kernel drill uses GRUB to select Debian's older kernel for one boot. It checks the actual running version using `uname -r`. The Debian generic guest disk uses ext4. The Btrfs tools are present for installer work. Restoring system files, the package database and a kernel together requires the [Btrfs recovery test](RECOVERY.md).

Run the [guest test commands](BUILD.md#two-boots-from-disk) to reproduce this work. Serial logs and writable disks stay local because they contain per-VM information. Rebuild the inventory after any change to the disk.

## Limits

The host ran multiple emulators concurrently without hardware acceleration. Boot times here cannot predict performance on real computers. The tests leave internet connectivity, physical devices, accelerated graphics, audio playback, Secure Boot, Parallels, VMware, VirtualBox and Hyper-V unqualified. No public release or supported hardware claim follows from these results.
