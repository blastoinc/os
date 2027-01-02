# Build the Blasto OS tools

Use a Linux x86-64 host. Run the build as an ordinary user. Products go to `out/`. The reference host uses Debian 13 with gcc, gcc-aarch64-linux-gnu, libc6-dev-arm64-cross, binutils, dpkg-dev, Python 3, curl, xz-utils, zstd, qemu-user and qemu-utils. The BlastoSpec disk tests need qemu-img, qemu-io, mkfs.ext4 and debugfs. The transfer checks use GNU cpio to inspect the owner files before export. The [installed driver check](DOWNLOADS.md#check-the-drivers-copied-to-disk) uses Zstandard for the second part of Debian’s boot archive. Install cpio and e2fsprogs and put /usr/sbin on the build account’s PATH.

The [Windows setup](WINDOWS.md) planner tests also need `mono-mcs libmono-system-management4.0-cil libmono-system-windows-forms4.0-cil` on the build host. Guests need none of these packages. For an unsigned Windows wizard and matching ISO in one ZIP, [build a Windows kit](WINDOWS.md#build-one-windows-kit). The [dual-boot VM exercise](WINDOWS.md#reproduce-the-offline-vm-exercise) uses a separate ISO, GNU EFI test program, NTFS tools and disposable UEFI variables.

## Check the Windows build prerequisites

The manual [Windows build check](.github/workflows/hyperv-local.yml) job asks whether a clean Windows Server 2025 runner can run two of the Linux tools needed to build Blasto OS. In Actions, choose that workflow on `main`. Every choice uses one machine and uploads no files.

| Option | What runs |
| --- | --- |
| **probe** (default) | Check the tools without building an image. |
| **core** | Build the x86-64 Core ISO and start it twice in QEMU inside WSL. |
| **core-live** | Repeat **core** and [boot the same DVD on Hyper-V](docs/VM-TRIALS.md#boot-a-new-core-iso-on-its-windows-build-host). |
| **core-install** | [Install and recover Core on two new Hyper-V guests](docs/VM-TRIALS.md#install-and-recover-core-on-hyper-v). |
| **desktop-live** | Build and boot the Desktop ISO, then [check a diskless LXQt session](docs/VM-TRIALS.md#check-the-desktop-dvd-on-hyper-v). |
| **desktop-input** | Repeat **desktop-live** with the virtual mouse and keyboard. |
| **desktop-install** | [Test graphical installation and recovery on two new guests](docs/VM-TRIALS.md#test-the-graphical-installer-on-hyper-v). |
| **core-link** | [Check a private Ethernet link between two diskless Core guests](docs/VM-TRIALS.md#check-ethernet-between-two-private-hyper-v-guests). |
| **desktop-session** | [Sign in with the VM keyboard and verify Common Apps and Firefox before and after recovery](docs/VM-TRIALS.md#test-installed-desktop-sign-in-on-hyper-v). |
| **core-services** | [Install a new Core server offline and check DHCP, DNS and HTTPS on a diskless client](docs/VM-TRIALS.md#test-dhcp-dns-and-https-on-a-private-hyper-v-switch). |
| **core-reservation** | [Read both reserved partitions on copies of two disposable Windows VHDX files in offline Core](docs/VM-TRIALS.md#read-windows-reservations-in-installed-core). |
| **core-app** | [Install and roll back htop on two offline Core guests using a separate Debian test DVD](docs/VM-TRIALS.md#install-an-app-on-offline-hyper-v-core). |
| **core-import** | [Install once in WSL and start two independent copies of the exported Core VHDX twice on Hyper-V](docs/VM-TRIALS.md#import-a-fresh-core-vhdx-on-hyper-v). |

The [test](tests/hyperv_local.py) requires a fresh GitHub-hosted x86-64 account with WSL 2 enabled and no registered distributions. Use this job only on an ephemeral hosted runner. WSL can access the host's files.

1. Check the compressed size and SHA-256 of the [Debian 13.8 x86-64 layer](https://github.com/debuerreotype/docker-debian-artifacts/tree/487d9833dca11a746bb161bf9c7d7277a17c41b3/trixie/oci) and the size and SHA-256 of its unpacked tar archive. The OCI manifest and configuration supply the two digests.
2. Import into a fresh local directory. Confirm the name, location and WSL 2 registration before installing the test tools from Debian's signed repositories. Create an unprivileged account and start the checks in its Linux home directory. Check the exit status of an ARM64 test program. Start QEMU in software emulation with UEFI firmware, a blank 64 MiB file and no network device. Check its monitor over an inherited socket and ask it to exit. Run the PC check even when the ARM64 test fails. Both must pass. For failed probe commands, the job can report the step, status or error number and a short category. It omits raw terminal output.
3. For every option except **probe**, the [build test](tests/hyperv_local_builder.py) takes the source from the selected commit. Git excludes the gallery under `docs/screenshots/` and the two published screenshot ZIPs under `evidence/`. The builder checks paths and file modes, rejects any remaining ZIP and verifies the archive digest again inside WSL. For Desktop, WSL installs Inkscape with the build tools. The build user runs [the artwork script](scripts/brand-assets) in a temporary directory before fetching compilers. A failed command or missing PNG signature on any of the four images stops the trial. A non-root user installs the pinned Blasto and Rust toolchains, runs `scripts/build-iso amd64 core` or `scripts/build-iso amd64 desktop` and checks the result. Allow up to 325 minutes for a run that includes two fresh installations. A failed command may report a stage and a symptom based on known messages. These are hints only.
4. Check that the test removed its own WSL registration and directory. An unexpected distribution name or location stops the test.

The default builds no OS image. The **core** job must pass two live boots in QEMU, inspect the volume and installer, and report the ISO size and SHA-256 before discarding the image. These are software-emulated boots within WSL. Keep the [host tests](docs/VM-TRIALS.md) open until the actual images have been installed and recovered.

## Native tools

The [manual workflow tests](spec/arm-dispatch.blastospec) in `scripts/check` use PyYAML. Install `python3-yaml` and `openssl` (OpenSSL 3) on the build host. The [Hyper-V transfer checks](spec/build-hyperv-exchange.blastospec) exercise the local OpenSSL command with synthetic data and a temporary key. No network access or Windows host is required for these examples.

The offline signature tests in `scripts/check` require `sqv`, GnuPG and `debian-archive-keyring`. Linux GPG signing and Windows Authenticode signing are described in [code signing](docs/CODE_SIGNING.md).

Install [Rust](https://rustup.rs/) and [Blasto 0.8.0](https://github.com/blastoinc/blasto/releases/tag/v0.8.0). The Linux x64 release archive used here has SHA-256 `9d486d8cab8952cda69fd4617a9a60959adf794c836b388c3fc2ce67ff940a3a`. From the repository root run these commands.

```sh
rustup toolchain install 1.90.0 --profile minimal --target aarch64-unknown-linux-gnu
export RUSTUP_TOOLCHAIN=1.90.0
scripts/check
```

Use the official GNU/Linux Rust 1.90.0 distribution with its library documentation. Both guest packages include [the same verified notices](THIRD_PARTY_LICENSES.md#rust-standard-library-notices). A missing or changed notice stops packaging. Inspect the toolchain with `rustc --print sysroot` and reinstall the pinned toolchain if a file is missing.

The usual x86-64 run also checks that each selected operation launches the expected local programs directly. For a second check on an ARM64 Linux host, use the [native ARM64 workflow](VM-HOST.md#arm64-on-github). It compares the generated Rust with the x86-64 build and checks direct execution of all 23 programs, including the installation preview and recovery report. Before merging Blasto changes, select the review branch, **arm64** and **simulate** in that workflow. Check the native job for the current commit and repeat after any change.

Blasto emits Rust for both targets. The build uses rustc with explicit GNU linkers because the default linker on the build host targets x86-64. On a standard Debian install no sysroot override is needed. For an unpacked cross compiler set `ARM_SYSROOT` to its root and `QEMU_LD_PREFIX` to the target library prefix.

Run `BLASTO_ADVISER="$PWD/out/adviser-amd64" scripts/blasto-hw` to inspect local Wi-Fi interfaces without installing a package. The collector reads Linux RF-kill state from sysfs for each Wi-Fi interface. `[switch]` points to a physical switch or airplane mode key. `[disabled]` means software has turned Wi-Fi off. Check the Wi-Fi and airplane mode controls in network settings. If both blocks are present, check the physical switch first and run the command again. Missing or malformed flags cannot establish a block. This check never initiates a scan, guesses at missing firmware or changes the system.

With `blasto-hw` 0.6.7-1 or newer, the [offline checker](docs/WIFI-FIRMWARE.md#more-debian-firmware-links) can verify 142 more firmware links against signed Debian metadata. Firmware stays outside the base OS.

With `blasto-hw` 0.6.6-1 or newer, the [offline firmware checker](docs/WIFI-FIRMWARE.md#qualcomm-and-broadcom-firmware-aliases) recognizes another 35 Broadcom board links and four WCN6855 links. The package and exact request must match. The image still contains no vendor firmware from these packages.

With `blasto-hw` 0.6.5-1 or newer, `blasto-firmware` can check [nine Broadcom board names with spaces](docs/WIFI-FIRMWARE.md#broadcom-board-names-with-spaces). These names are checked against Debian's signed package data. The OS image does not include the optional firmware.

With `blasto-hw` 0.6.4-1 or newer, a laptop may also report a blocked WLAN switch when the interface is absent. The [collector](scripts/blasto-hw) checks `/sys/class/rfkill` only after it can read the network list and finds no Wi-Fi interface. It needs exactly one WLAN entry and no unrecognized switch types. A hardware block takes priority. A software block needs a clear hardware flag. Multiple WLAN entries or incomplete evidence leave the usual no-interface message. This test cannot establish that the machine has a working Wi-Fi adapter.

The binary takes four observations for **one** adapter or standalone switch in this order.

| Field | Valid inputs |
| --- | --- |
| Interface | present, absent, unknown, radio (one WLAN switch with no Wi-Fi interface) |
| Radio switch | open, blocked (hardware), unknown, disabled (software) |
| Scan | passed, failed, untested |
| Required firmware | unknown, missing, verified-usb |

Try the fixture `out/adviser-amd64 present open failed unknown`. The final field is a simulation input for now. Only use `verified-usb` when the required file is missing and a verified copy of the appropriate Debian firmware package contains it. The live collector always supplies `untested unknown` for the last two fields. The CLI never installs firmware.

## Resource report

The guest tool package includes a measured `Installed-Size` for the [APT checkpoint hook](RECOVERY.md#apt-transaction-checkpoints). The package tests unpack both builds and compare payload size with the declared KiB value.

Run `blasto-status` in the guest. The Blasto budget tool compares one sample against the [Core and Desktop targets](GOALS.md). It computes used memory from MemTotal minus MemAvailable and adds the used space on the root, boot and EFI mounts. It assumes the VM's standard partition layout. A browser session or early boot can affect the result. This command alone cannot establish a benchmark.

A live session labels overlay usage as temporary. It cannot establish installed disk usage. Failed or invalid storage readings return a nonzero status.

## Read-only disk preview

Use `blasto-plan core vda` or `blasto-plan desktop vda` in a guest. Supply a whole disk name without `/dev/`. The preview reads Linux sysfs and refuses unknown, busy, partitioned and read-only devices. It checks for at least 4 GiB for Core or 8 GiB for Desktop. A capacity result leaves contents and mounts unverified. The preview never opens a disk or grants permission to format it.

The [BlastoSpec runner](spec/README.md) uses a separate test program with synthetic observations. The Debian package ships only the read-only preview and system reports. Check the package with `dpkg-deb --contents out/blasto-hw-amd64.deb`.

## Debian guest migration

To propose a new base image or package set, follow the [upstream update guide](UPDATES.md#refreshing-build-inputs).

These builds use the [Debian 13 generic images from 20261217-2695](https://cloud.debian.org/images/cloud/trixie/20261217-2695/) for amd64 and arm64. Keep the original upstream images read-only. Move old prototype output directories aside before using this checkout. The standard Debian kernels have matching initramfs images. Installing Btrfs tools enables the next round of recovery tests. The generic images have an ext4 root at sector 262144. The [Btrfs layout](RECOVERY.md) is a separate installer requirement.

**Use disposable VMs only.** The console signs in a local preview user automatically. The password is locked. Do not expose the console, store sensitive files on these disks or copy initialized images to physical devices.

### Host prerequisites

Build the native tools first. Add the following Debian packages on the Linux x86-64 host.

- Core VMs use `qemu-system-x86 qemu-system-arm qemu-utils ovmf qemu-efi-aarch64 dosfstools mtools util-linux sqv debian-archive-keyring`.
- Optional profiles use `apt e2fsprogs`. Desktop also requires `inkscape`. Use `qemu-system-gui` for an interactive desktop on a graphical host.
- ISO builds use `grub-common xorriso squashfs-tools cpio gzip e2fsprogs seabios`.

Run all scripts as an ordinary user in a checkout without spaces in its path. The host scripts use software emulation and need no loop mounts or KVM device. Set `QEMU_SHARE` if firmware and QEMU data are outside `/usr/share`. Allow several GiB per architecture and additional space for optional profiles. On a busy host run each VM one at a time and use `--timeout 4800` for package-heavy builds.

### Two boots from disk

```sh
python3 tests/check-vm.py
scripts/fetch
python3 tests/boot.py amd64
python3 tests/boot.py arm64
```

1. The fetcher checks the pinned [image digests](vm/images.sha512), [APT metadata and test packages](vm/sources.sha256). It verifies Debian's signed InRelease with the build host's archive keyring. It also prepares the [reviewed sudo update](UPDATES.md#review-sudo-for-a-new-offline-image) in `out/cache/security/`. A Debian point release may change these files. Review and refresh the set together on a branch if the pins expire. Never skip verification.
2. QEMU boots a copy of the cloud image with read-only NoCloud media. The guest installs the Blasto package, uses Debian's own signed archive metadata to install Btrfs tools and GNU hello from the attached media, and checks DHCP and local gateway name resolution on a restricted virtual network. External DNS and internet access are outside this test.
3. During provisioning the guest reads only its own CPU's sudo package from the seed. It checks the digest, package, version and architecture, upgrades locally if needed and verifies the result. Look for `BLASTO_SUDO_OK` followed by the CPU and version in the provisioning log. An unexpected package state or downgrade stops setup.
4. Setup removes the SSH server, disables cloud-init for subsequent boots and powers down. The next boot uses the same disk and UEFI variables without a network interface or setup media. It verifies the architecture, Debian release, unprivileged login, package persistence, disk preflight and diagnostics. After the checks QEMU sends a power button event for console guests. Desktop tests request a clean shutdown through LXQt, which handles the power button itself.

Logs are under `out/<arch>/`. Use `--offline-only` to repeat the second boot. The launcher refuses to replace a VM disk or start two sessions in the same directory. Move the output directory aside once the guest is off to provision another VM.

Run `scripts/vm amd64 offline` for an interactive serial session. Try `blasto-hw`, `blasto-status`, `blasto-recovery`, `blasto-plan core vda` and [`blasto-vm-host`](VM-HOST.md). Ctrl+C interrupts the guest command. Press Ctrl+A then C to enter QEMU's monitor, type `system_powerdown`, press Enter, then wait for QEMU to exit. The `isolated` mode adds a restricted virtual NIC with no forwarded host ports.

### Optional profiles

Replace `amd64` with `arm64` for the other target. Each profile starts from its own fresh copy. The host reads the installed package list using debugfs and resolves extra dependencies with isolated APT state and signed Debian Trixie, updates and security repositories. Package versions can change. The host downloads packages without running their maintainer scripts. The guest checks the package drive against the seed's SHA-256 manifest before installing it offline. Keep the build cache private to the build user.

```sh
scripts/cache-profile amd64 desktop
python3 tests/boot.py amd64 --profile desktop --timeout 4800
```

The seed check stops before creating a VM disk if the cached profile lacks a requested package, has duplicates or contains another CPU's binaries. Rebuild the profile cache if prompted. The live builder also checks the installed GTK dependencies.

Desktop adds Xorg, LXQt, Openbox, PCManFM-Qt, QTerminal, Firefox ESR, NetworkManager and PipeWire. The graphical session starts on tty1. The smoke test checks the window manager, panel, file manager, desktop resolution and network service. It asks Firefox to render a local page offline and captures the guest screen as `out/desktop-amd64/offline.ppm`. Try `BLASTO_PROFILE=desktop scripts/vm amd64 offline` on a local Linux desktop. **Blasto System Report** is in the application menu.

```sh
scripts/cache-profile amd64 recovery
python3 tests/boot.py amd64 --profile recovery
```

The recovery drill installs an older Debian kernel alongside the current one on an isolated test disk. GRUB selects the older kernel just once. The next two boots check both running versions with `uname -r` and exercise the console. Use only in disposable offline guests because older kernels may lack security updates. `--offline-only` on a previously tested disk checks only the current kernel.

`blasto-recovery` reads kernel and initramfs filenames and available space. It warns under 512 MiB free on root or 128 MiB on boot. On a single filesystem the two readings refer to the same available storage. An alternate pair of files cannot establish bootability. Use the separate [Btrfs installation test](RECOVERY.md#installed-kernel-fallback) to exercise the installed GRUB menu, Debian hooks and a restore. A kernel switch leaves userspace and the package database unchanged.

### Encrypted storage packages

Run these commands in an unprivileged Linux build account after `scripts/fetch`. They prepare the three Debian packages needed to set up and unlock an encrypted home volume. This step leaves the ISO, host packages and disks unchanged.

```sh
scripts/home-packages amd64 --fetch
scripts/home-packages arm64 --fetch
(cd out/home-packages-amd64 && sha256sum --check --strict SHA256SUMS)
(cd out/home-packages-arm64 && sha256sum --check --strict SHA256SUMS)
```

Omit `--fetch` to use the existing cache offline. A standalone export requires a new `out/home-packages-CPU` directory. With `--cache-only`, the tool rechecks the cached inputs without writing an export. The tool rechecks the pinned, signed Trixie index, verifies copied bytes, reads the archives and compares Debian control fields. It preserves the epoch in the installed version even though Debian omits it from the filename. Use the matching [upstream refresh procedure](UPDATES.md) and check security updates before distributing any packages. The staged set alone cannot establish dependency compatibility, encryption or a successful unlock.

### Build with encrypted home

Use a clean build tree with the [live ISO prerequisites](#live-iso). The following commands build private test media with the offline storage option. Use `arm64` instead of `amd64` for ARM.

```sh
BLASTO_INCLUDE_ENCRYPTION=1 scripts/build-iso amd64 core
BLASTO_INCLUDE_ENCRYPTION=1 scripts/build-iso amd64 desktop
```

Each build revalidates the same signed Debian inputs. The builder unpacks the cryptsetup program and its library for the live session and copies the three verified packages to the read-only ISO. [Setup](INSTALL.md#optional-encrypted-home) verifies the inventory and solves dependencies offline before accepting a protected install. Users can still choose the ordinary layout. Leave the variable unset for standard builds. Keep storage test images separate from standard [preview folders](DOWNLOADS.md#make-a-private-vm-test-folder).

For a powered-off, provisioned guest with the other [ISO inputs](#live-iso) already prepared, run `scripts/home-packages amd64 --fetch --cache-only` and `BLASTO_INCLUDE_ENCRYPTION=1 scripts/iso amd64 core` in a directory without a prior ISO at that path. Use the matching Core media for offline recovery. See the [VM test procedure](RECOVERY.md#encrypted-home-and-rollback).

### Docker Engine guest

This optional developer VM uses Debian Docker Engine, the CLI, Compose, Buildx and Btrfs tools. It can be tested without a registry login. Use either `amd64` or `arm64` after the [host setup](#host-prerequisites).

```sh
scripts/check
scripts/fetch
scripts/cache-profile amd64 docker
python3 tests/boot.py amd64 --profile docker --timeout 4800
scripts/manifest amd64 docker
BLASTO_PROFILE=docker scripts/vm amd64 offline
```

Run `blasto-docker` in that VM. This read-only report inspects the local account, socket, systemd service and plugins. It does not start containers. Membership in the system Docker group or permission to write to its socket would give the account substantial control over the VM. The locked preview account intentionally has neither. The [setup test](vm/docker-test) runs as root during provisioning. It builds a disposable local image from scratch with Buildx using only the native adviser and runtime libraries, starts it through Compose with a read-only filesystem, no network and UID 65534, then removes it. Reboot checks run as the preview user.

To prepare the seven [offline engine packages](CONTAINERS.md#offline-docker-packages), use the same Docker profile cache and run `scripts/docker-packages amd64`. This rechecks the signed stable, update and security lists.

To run the *Blasto CLI as a container* on your own Docker host, use the [separate container instructions](CONTAINERS.md). A full VM uses its own Linux kernel. Neither test requires Docker Hub publication.

## Live ISO

All builds exclude Blasto products and Stack Installer. Remove the retired `BLASTO_APP_KEYRING` setting before building. The optional [product feed](APPS.md#prepare-a-download-feed) uses a separate host folder to check signatures and generate download metadata. Only the HTTPS location and verified package descriptions enter the live installer. A standard build omits that metadata. Leave `BLASTO_PRODUCT_URL`, `BLASTO_PRODUCT_TRUST`, `BLASTO_PRODUCT_DEV_PINS` and `BLASTO_PRODUCT_TEST_CA` unset for standard images.

**Unsigned development packages are for disposable test VMs only.** Use [separate development checksums](APPS.md#unsigned-development-only) for this explicit build mode. Both installers warn and require approval before the first transfer. Release signing policy stays in effect.

**One-command build.** Install the [host prerequisites](#host-prerequisites), Rust targets and Blasto compiler first. Start in a clean checkout. For an Apple silicon development VM use `scripts/build-iso arm64 desktop`. For an Intel Mac or Windows x86-64 PC use `scripts/build-iso amd64 desktop`. Substitute `core` for console media.

This command checks the native tools and specifications, verifies pinned Debian inputs, builds a new guest, boots it from disk, exports its package list, assembles the ISO and boots the ISO twice in QEMU. Keep the build directory private and allow at least 12 GiB of working space. An existing target directory stops the build. The [download guide](DOWNLOADS.md) covers planned VM support. Parallels, VMware and Windows hosts still need direct qualification.

To move a standard build to another computer, append `--preview-zip` to the build command. For an existing verified build, run `scripts/preview-kit arm64 desktop --zip` with its CPU and edition. Keep the powered-off build disk and inputs in place until the archive check finishes. Follow the [transfer instructions](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) to compare the ZIP and ISO digests. Omit `--zip` for a [private test folder](DOWNLOADS.md#make-a-private-vm-test-folder).

### How the live filesystem is built

Before provisioning Desktop, the seed builder checks that the profile cache includes the requested packages and GTK bindings for this CPU. If the cache predates the current package list, rebuild it with `scripts/cache-profile amd64 desktop` or the ARM64 equivalent.

The host uses the original partition briefly to obtain the kernel, module set and a baseline identity and package check. It then discards that partition copy. The [build guest](live/repack) boots the same kernel using a separate initramfs, with networking disabled. It reads the provisioned disk read-only and writes only to a fresh ext4 file. Its two virtual disks have distinct serials. The guest verifies their roles and the source offset before copying.

The build requires locked accounts and an empty sudo group. It creates a new home using the Debian skeleton and [Desktop defaults](desktop/defaults), resets the machine ID and network configuration, and excludes build logs, cloud-init state, prior home data, SSH host keys, random seeds, APT authentication files, cached downloads and container storage. The unused space on the old disk is never copied into the ISO. The builder checks filesystem consistency and [compares the dpkg database and scans for the old ID](live/audit.py) before compression.

Inspect signed build inputs, additional files, package scripts and the release inventory separately. The ID scan checks the literal machine ID bytes. It cannot certify that every identifier or credential is absent. The original build VM, seed and logs remain private. Direct VM exports still require separate preparation.

### Live serial login

The live system can use `ttyAMA0` (common on ARM64) and `ttyS0` (common on x86-64). Check the VM's serial port if you see kernel output and then a timeout for `dev-ttyS0.device` or `dev-ttyAMA0.device`. A working desktop alone cannot confirm a serial test. Require a fresh console prompt and repeat the complete check.

A busy VM can deliver a device event after systemd has stopped waiting for it. For each character device that the kernel reports as an active console, the live system writes a separate rule under `/run/udev/rules.d`. When the terminal becomes ready, udev asks systemd to start the serial login only if the getty generator requested that login for this boot. An error writing one rule leaves the other port available.

The rules leave other devices and the systemd timeout unchanged. They disappear on shutdown. The installer does not copy them to disk.

### Keep the live system on the selected image

Attach one Blasto image at a time. We reproduced a mix-up on the private 0.6.4-1 previews. When QEMU selected a Core USB copy with a Desktop DVD also present, the Core loader ran but Linux mounted Desktop from the optical drive. It happened on both CPUs. Eject old media before starting or recovering a VM.

New builds use an ISO volume ID derived from the checksums of the initial filesystem, compressed system and kernel. GRUB searches for that ID and passes it to [early Linux startup](live/init). Linux compares the 32-byte field in the primary ISO volume descriptor before selecting a mounted image. A missing or invalid ID stops startup. When several copies contain the same boot files the ID alone cannot distinguish them. It helps select a build and cannot verify the publisher. Keep checking the entire ISO against an independent digest.

To repeat the check on a test host, build Core and Desktop for one CPU. Use an empty, offline UEFI VM without a system disk. Attach one ISO as removable, read-only USB storage and the other as a read-only DVD. Pick the USB device in firmware. Confirm the edition printed by GRUB, the source shown by `findmnt -nro SOURCE -M /run/live/media`, and the edition from `blasto-guest`. Repeat with the DVD first. Keep these tests separate from physical media qualification.

### Rebuild the ISO from a local guest

Use a freshly provisioned, powered-off Core or Desktop VM. The [offline copy](live/clean.py) resets known build state. It cannot identify arbitrary files added by a user or a package. **Never use a personal disk. Keep generated images local.** Follow the [distribution checklist](LICENSING.md) before any release.

```sh
scripts/cache-boot
scripts/manifest amd64 core
scripts/iso amd64 core
python3 tests/boot.py amd64 --live
scripts/manifest amd64 desktop
scripts/iso amd64 desktop
python3 tests/boot.py amd64 --live --profile desktop
```

The output is `out/amd64/blasto-core-amd64.iso` or `out/desktop-amd64/blasto-desktop-amd64.iso`. Substitute `arm64` throughout for ARM. The test attaches only the ISO as removable optical media and boots twice. Both architectures use two virtual CPUs on one QEMU TCG thread to avoid stalls seen during concurrent software emulation. It checks the read-only root and writable overlay, writes a marker and confirms it disappears after restarting. A live boot uses 2 GiB RAM and unsigned UEFI media. The x86-64 live test schedules both vCPUs on one TCG thread after a repeated timer stall under host load. Legacy BIOS, Secure Boot and physical USB boot are unverified.

The builder checks the shutdown disk against its local manifest, the Blasto OS identity and the version of the locally built tool package. Rebuild the VM if it predates these inputs. Move old ISO files and checksums aside before a rebuild. It selects exactly one matching kernel from the verified inventory and extracts fresh copies of the pinned GRUB and BusyBox packages. The ext4 root offset must match the pinned Debian cloud layout. Keep room for a temporary sparse partition copy and the new filesystem. See the [installer and recovery guide](INSTALL.md) to test a blank virtual disk. A live boot never starts the installer automatically.

### Test an emulated CPU model

After building a standard Core ISO, choose a model for that architecture. These checks use a read-only optical drive with QEMU software emulation, two virtual processors, UEFI and 2 GiB RAM. They attach no network card or writable OS disk.

```sh
python3 tests/boot.py amd64 --live --cpu-model Nehalem-v1
python3 tests/boot.py amd64 --live --cpu-model EPYC-v1
python3 tests/boot.py arm64 --live --cpu-model cortex-a53
python3 tests/boot.py arm64 --live --cpu-model neoverse-n1
```

With a Desktop ISO, append `--profile desktop`. Each command starts the guest twice with fresh firmware variables. Both boots must pass the usual live checks. The [CPU check](tests/live_cpu.py) also compares both processors in `/proc/cpuinfo` with the requested vendor, family and model on x86-64 or implementer and part on ARM64. It omits serial numbers.

Look for two confirmation lines in the terminal. Logs have separate names such as `out/amd64/live-EPYC-v1.log` and `live-EPYC-v1-repeat.log`. Keep them private. Without `--cpu-model` the usual software-emulated boot keeps QEMU's `max` CPU. Use the [separate KVM procedure](VM-HOST.md#verify-a-native-kvm-boot) for native acceleration. After the two Core live boots, test [offline installation and recovery with KVM](VM-HOST.md#install-and-recover-core-with-kvm) on a fresh virtual disk. Emulated model names cannot establish physical device or hypervisor compatibility.

### Test Debian boot files with Secure Boot

The [live test](tests/secure_live.py) asks one question. Can the standard kernel, initramfs and live system start under QEMU's enrolled firmware when booted through Debian's signed shim and optical GRUB? **This is a temporary test with no installation disk.** It does not change the original ISO, sign the image or verify an installed system.

Use an unprivileged account on the Debian 13 build host with the original standard build outputs and at least 6 GiB of temporary space. Keep the matching Common Apps build. Install the [usual prerequisites](#live-iso), including both the executable and the enrolled variable template from OVMF or AAVMF. Leave all host firmware and key settings alone.

Download the [separate pinned packages](tests/secure-boot.sha256) from Debian once. For the two offline starts, supply the **original ISO** SHA-256 from the trusted build record in place of the example placeholder. For Desktop or ARM64 use the matching edition, CPU and hash.

```sh
scripts/cache-boot --secure-test
python3 tests/secure_live.py amd64 core ORIGINAL_ISO_SHA256
```

The [media check](tests/secure_media.py) validates the standard optical layout and installer. It makes a new virtual DVD with the same five GRUB commands, checks all three live files again and removes the temporary image after the test. Each start uses a fresh copy of the enrolled variables and an isolated guest without a network adapter. The [guest probe](tests/secure-check) checks the CPU, optical device, SecureBoot enabled, SetupMode off and kernel integrity lockdown. The ordinary live checks still have to pass.

Keep `live-secure.log` and `live-secure-repeat.log` in the build folder private. Move both logs and any matching Desktop `.ppm` captures aside before repeating the test. Record the firmware versions, printed digests and ISO hash with your results.

The chain covers specific EFI programs and the Debian kernel. The test generates the GRUB configuration from the checkout. Trust in the initramfs and live system depends on the original ISO hash. Public signing, installed startup, updates, recovery and physical firmware still require separate checks. Never use the temporary DVD for installation or distribution.

#### Try Secure Boot from writable USB storage

After [caching the Debian boot files](#test-debian-boot-files-with-secure-boot), run the USB test against the same standard ISO. Substitute the architecture, edition and original ISO digest. Allow another 4 GiB of temporary space.

```sh
python3 tests/secure_live.py arm64 desktop ORIGINAL_ISO_SHA256 --usb-copy
```

The firmware opens the EFI partition first. Debian’s signed optical GRUB looks for `/.disk/info` when it cannot find the GRUB directory on that partition. The test adds this marker on the temporary ISO filesystem, checks it in the finished image and copies the image onto a 4 GiB virtual stick. Each of two cold starts gets fresh enrolled firmware variables. The VM has no optical drive, second disk or network adapter. The test accepts no device name and never attaches a host USB drive.

The guest must report Secure Boot and kernel integrity lockdown. It mounts the live filesystem read-only even though the virtual stick is writable. VM Check reports `Boot | uefi | other` because the installer requires a read-only source. The test runs only the preview and requires it to refuse setup.

QEMU must report reads and zero write or discard attempts at the check before shutdown. After each shutdown the host verifies the entire virtual stick, including the zero padding, both ISO files and the original firmware. Keep the `live-secure-usb` and `live-secure-usb-repeat` logs and any screen captures private. Move them aside before another run.

This test leaves the original ISO unsigned. A pass applies only to the tested QEMU firmware and virtual controller. Test startup on each physical target separately.

#### Enrolled USB results on the private previews

The initial Core x86-64 test reached Debian GRUB but stopped before Linux. The loader could not find its GRUB directory on the EFI partition or a fallback marker on the ISO filesystem. We added `/.disk/info` on the temporary USB image and checked its contents after building the image. On the ARM64 Desktop test we still saw the initial lookup error for `/boot/` before GRUB found the marked filesystem and started Linux. The original downloads remain unsigned and unchanged.

For each [0.6.4-1 preview](docs/PREVIEW-064.md#check-the-files), we started a fresh 4 GiB virtual USB copy twice under enrolled QEMU firmware. The [USB test](https://github.com/blastoinc/os/blob/8a795dd74a5fa686481997893cc5cd6db50d317a/tests/secure_live.py) confirmed Secure Boot, integrity lockdown and offline startup on all eight starts. The installer refused the writable source, and VM Check opened on both Desktop guests.

| Guest | CPU | First start, s | Second start, s |
| --- | --- | ---: | ---: |
| Core | x86-64 | 103.5 | 98.3 |
| Core | ARM64 | 109.6 | 101.4 |
| Desktop | x86-64 | 163.6 | 178.2 |
| Desktop | ARM64 | 180.7 | 181.9 |

Times include emulated startup, guest checks and shutdown. Preparing the copies and rechecking their bytes on the host took additional time. QEMU reported zero write and discard attempts at the check before each shutdown. The full drive contents matched after each shutdown. Physical USB startup remains unverified.

#### Secure Boot results on temporary copies

On December 28, 2026, enrolled OVMF and AAVMF returned `Access Denied` on all four [original 0.6.4-1 DVDs](docs/PREVIEW-064.md#check-the-files). **The standard downloads remain unsigned.**

The [test revision](https://github.com/blastoinc/os/commit/e9732ed83b0766a1317df8d7583f10a8e1bce4f1) then ran two offline starts per image with Debian’s signed boot files on temporary DVDs. All eight reached the live session with `SecureBoot=1`, `SetupMode=0` and kernel integrity lockdown. Desktop opened VM Check each time. The original ISO hashes remained unchanged.

Seconds include startup, guest checks and shutdown under QEMU 10.0.13 software emulation. They exclude making the temporary disc.

| Guest | Start 1, s | Start 2, s |
| --- | ---: | ---: |
| Core x86-64 | 69.5 | 68.6 |
| Core ARM64 | 93.4 | 95.0 |
| Desktop x86-64 | 118.6 | 120.8 |
| Desktop ARM64 | 197.0 | 214.7 |

### Install and restore with enrolled firmware

The [installation trial](tests/secure_install.py) exercises a separate, temporary DVD and a blank NVMe disk. **Do not use this to install a permanent system.** Both test files, all firmware variable changes and the guest logs are discarded at the end of the trial. Nothing is uploaded.

Use the unprivileged Debian 13 account and enrolled QEMU firmware from the [live test](#test-debian-boot-files-with-secure-boot). Build a fresh standard ISO from the checkout under test. Keep the matching native programs in `out/`. Older preview ISOs and Windows kits have different installers and will be refused. Allow space in `out/` for the temporary media and a growing sparse disk with a virtual capacity of 4 GiB for Core or 24 GiB for Desktop. The test accepts no disk argument. Keep the host firmware settings unchanged.

```sh
scripts/cache-boot --secure-test
python3 tests/secure_install.py amd64 core ORIGINAL_ISO_SHA256
```

Supply the original SHA-256 from an independent build record. Use `arm64` for ARM64 or `desktop` for graphical setup. Record the firmware version, printed hashes, build commit and all five stage timings. A failure needs a clean repeat after investigation.

1. The host compares the installer in the original initramfs with a fresh stage of the same sources. It verifies Debian package hashes, extracts the signed optical and disk versions of GRUB separately and checks both disk programs against [pinned hashes](installer/debian_efi.py).
2. GRUB loads the original live files and [a separate archive](tests/secure_stage.py) containing just one directory and the two disk programs. The test boot option and directory must agree. The installer checks for a blank target, QEMU, no external network interface, enrolled Secure Boot and kernel integrity lockdown before partitioning. The usual controller checks still apply. There is no option for Windows setup or single-file EFI repair on this disc.
3. Cancel, verify the same preview without disk writes and install offline. The installer verifies the read-only Btrfs checkpoint before publishing the root configuration, disk GRUB and finally shim on the EFI partition.
4. Start twice from the disk alone, restore the checkpoint from the temporary DVD and start once more without the DVD. The [guest probe](tests/secure-disk-check) checks the actual boot state every time. On disk boots it verifies the EFI partition, both executable hashes and the configuration pointing at the active Btrfs system.
5. Require the final disk consistency check. Keep any diagnostic copies private.

This tests a specific Debian executable chain on emulated firmware. The ISO, GRUB configuration, initramfs and root filesystem still depend on trusted build records. A public release needs a verified distribution and update process, recovery tests and physical firmware coverage. The regular ISO builder includes neither the extra archive nor the test option.

#### Results on disposable NVMe disks

The test used the four [0.6.4-1 builds](docs/PREVIEW-064.md) as inputs for QEMU 10.0.13. On temporary copies we restaged `action`, `install.py` and `debian_efi.py` from `5ff402b3e3a1137e157e5bd606b702ed4eb2f9d4`. We compared every other live archive entry with its original and verified the unchanged kernel and root filesystem. We then built the temporary EFI test media described above. The downloadable preview files are unchanged.

All **20 starts** reported `SecureBoot=1`, `SetupMode=0` and integrity lockdown. Each installation passed the cancellation check before any disk writes. The first, second and final installed starts all ran without an optical drive. The following times are seconds per stage in software emulation. Installation includes cancellation, setup and shutdown. Host load varied across runs.

| Guest | Install | First disk start | Second disk start | Restore from DVD | Start restored disk |
| --- | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 320.1 | 105.8 | 98.6 | 122.6 | 87.1 |
| Core ARM64 | 555.7 | 131.3 | 143.7 | 191.9 | 148.5 |
| Desktop x86-64 | 1309.5 | 181.1 | 181.5 | 229.7 | 182.9 |
| Desktop ARM64 | 1581.7 | 204.2 | 182.9 | 216.5 | 176.7 |

The restored Desktop sessions checked that Common Apps stayed closed at sign-in, then opened it manually. Each action produced a separate confirmation.

We repeated the five stages on each ordinary test image without the enrolled firmware or the extra EFI files. A separate six-start run on each paired test image used an EFI stand-in for Windows and checked the partition boundaries. These 44 additional starts used `c4ef0ee68c045844b54f5b08d129aa24f028d29f`. The installer and the ordinary and paired test drivers are identical at the two tested commits. [Windows startup](WINDOWS.md), host firmware compatibility and the distribution review remain open.

### Try a writable USB copy

To test the live system on a drive that accepts writes, use these commands after building the standard ISO and checksum file. Use a non-root Linux build account. The test copies the image into a new 4 GiB sparse file and exposes only this file as USB storage. Reserve room for the copy under `out/`. It never accepts a host device or a path to a target disk.

```sh
python3 tests/usb_copy.py amd64
python3 tests/usb_copy.py arm64 --profile desktop
```

Choose either CPU and add `--profile desktop` for Desktop. Use a current image with the VM Check window on Desktop. The test starts twice with fresh UEFI variables and the same drive file. Linux must mount the ISO filesystem read-only while reporting a writable removable device. VM Check must advise using read-only media. The Desktop window must show **Check the VM settings** and match the terminal report. A normal `blasto-install --preview` must refuse this source before considering a target.

The test checks QEMU's USB read, write and discard counters before shutdown. It compares the full drive file, including space beyond the image, and rechecks the original ISO after each shutdown. An unchanged final digest alone cannot establish what happened between checks. Keep guest logs and Desktop screen captures private. These tests do not qualify a physical USB stick.

#### Try a downstream USB port

Attach the copy to port 2 on one emulated hub. The host controller is QEMU xHCI. Both connections use the same private 0.6.6-1 previews.

```sh
python3 tests/usb_copy.py amd64 --via-hub
python3 tests/usb_copy.py arm64 --profile desktop --via-hub
```

UEFI discovers the drive behind the hub. The guest resolves the live disk in sysfs and checks the controller, hub and mass storage drivers, port path and 12 Mb/s link. The direct connection remains the default and keeps its explicit boot order.

In short, independent firmware checks of the 0.6.6-1 Core images, UEFI reached Linux on seven of seven starts per CPU with automatic hub discovery. With an explicit boot index on the downstream drive it reached Linux once in two amd64 starts and neither time on arm64. A USB Attached SCSI adapter returned to the firmware shell without reading any image bytes on both architectures. These observations cover this QEMU and firmware combination only.

Each row below records two offline live tests of the [same image revision](https://github.com/blastoinc/os/commit/f510495159d5ea081313e930d03862b896469160). All eight starts refused installation from the writable copy. QEMU saw no write or discard attempts at the last sample. Both file digests matched after each shutdown. These times include guest checks and shutdown, and exclude creation and verification of the drive copy.

| Edition and CPU | First start (s) | Second start (s) |
| --- | ---: | ---: |
| Desktop amd64 | 294.7 | 262.3 |
| Desktop arm64 | 477.0 | 453.9 |
| Core amd64 | 141.2 | 157.2 |
| Core arm64 | 216.6 | 182.7 |

#### Results on the 0.6.4-1 previews

The [test revision](https://github.com/blastoinc/os/commit/c034e5b847759d17e538a428ad9cdc77877d401b) started each [standard ISO](docs/PREVIEW-064.md#check-the-files) twice with an emulated xHCI controller. On all eight starts the live system ran offline and the installer refused the writable source. QEMU reported reads and no write or discard operations at the last sample. After every shutdown both the 4 GiB drive and its source ISO still matched their original checksums.

Seconds include firmware, startup, guest checks and shutdown under software emulation. The times exclude copying and hashing.

| Guest | Start 1, s | Start 2, s |
| --- | ---: | ---: |
| Core x86-64 | 61.8 | 69.4 |
| Core ARM64 | 99.5 | 94.9 |
| Desktop x86-64 | 160.8 | 153.3 |
| Desktop ARM64 | 252.7 | 237.3 |

### Record an offline USB boot

Use an authorized test machine, an independently checked USB copy of a standard ISO and a reviewed copy of [usb_observation.py](tests/usb_observation.py). Have the script available offline. Keep firmware security settings intact. Leave networking off throughout startup. If firmware blocks the unsigned image, record a blocker. **Do not run an installer on a physical disk.**

From the regular live account, with no installer open, run `python3 -IBS usb_observation.py`. The script works in Core and Desktop. It reads three files from the mounted ISO, which can take a few minutes. It has no write, network or upload step and never opens a block device. If the live user cannot read the files, stop. The permissions recorded in an ISO can depend on the account used to build it.

A complete observation has ten fields separated by `|`.

| Fields | How to read them |
| --- | --- |
| USB, edition and CPU | Check the expected edition and architecture. |
| Virtualization | Keep `virtual` separate. `no-vm-detected` alone cannot establish that the machine is physical. |
| Device mode | The mounted ISO must be read-only even on a writable device. This check grants no permission to install. |
| Controller, storage driver, intermediate hubs and link speed | The speed in Mbit/s is the USB connection rate, independent of filesystem throughput. |
| Live volume ID | Compare with the label from the verified build. This is a shortened digest of the initrd, compressed root and kernel. Verify the full ISO checksum separately. |

The observer traces the root overlay to `/run/live/base`. It verifies that `loop1` uses the root image on `loop0` and that `loop0` uses `system.squashfs` on the observed USB drive. A second mount over the boot medium, even an identical release, stops the check. It reads the mount IDs, loop settings, removable device, kernel write and discard counters and network flags before and after hashing. These are two samples. They cannot prove that networking stayed off throughout startup or authenticate a release. Record the physical machine type, port, successful offline startup and shutdown separately. Repeat from power off and keep failed attempts. Exclude device numbers, serial numbers, addresses, account names and raw logs from shared reports.

#### USB observer rehearsal in QEMU

We checked the [private 0.6.6-1 builds](https://github.com/blastoinc/os/commit/f510495159d5ea081313e930d03862b896469160) with the regular live account. Each guest used a fresh 4 GiB writable copy on the emulated xHCI controller with networking disabled. Revision 2 verified the loop backing files and overlay on every boot. The observer classified all four starts as virtual, identified a direct usb-storage connection at 5,000 Mbit/s and matched all three live payloads to the expected volume ID. Use the labels below only for the corresponding build.

| Edition | CPU | Live volume ID | Whole test in seconds | USB bytes read |
| --- | --- | --- | ---: | ---: |
| Core | amd64 | `BLASTO_LIVE_44FAE99502D955083D7F` | 230.2 | 398,703,104 |
| Core | arm64 | `BLASTO_LIVE_64E040B5FCAD9D7840B2` | 315.8 | 442,939,904 |
| Desktop | amd64 | `BLASTO_LIVE_5E4CDB0ACE6C1249981B` | 367.4 | 804,084,224 |
| Desktop | arm64 | `BLASTO_LIVE_7279A27D47E33A79E606` | 506.5 | 834,931,200 |

Each observation ran before the ordinary guest checks. The installer declined the writable USB drive. QEMU reported no writes or discards before shutdown, and the entire padded drive matched its original checksum after shutdown. These boot tests leave physical startup and controller compatibility open.

### Boot the ISO from emulated USB storage

After building a Core ISO, use these additional checks to test the removable drive path on the Linux build host.

```sh
python3 tests/boot.py amd64 --live-usb
python3 tests/boot.py arm64 --live-usb
```

Each command runs two offline UEFI boots with a fresh firmware state. It attaches only the matching ISO as a read-only removable drive on an emulated xHCI controller. The guest requires the whole USB device as its ISO source, checks the read-only and removable flags and repeats the standard live session tests. Add `--profile desktop` for the corresponding Desktop image. The launcher passes no physical USB device or writable system disk to QEMU.

To test a specific emulated USB controller, add `--usb-controller` with one of the names below. For example, use `python3 tests/boot.py arm64 --profile desktop --live-usb --usb-controller usb-ehci`. Use the same command with `amd64` for x86-64. Leave out `--profile desktop` to try Core.

| Controller | PCI vendor and device | Linux driver | Expected USB link |
| --- | --- | --- | ---: |
| `usb-ehci` | `8086:24cd` | `ehci-pci` | 480 Mbit/s |
| `nec-usb-xhci` | `1033:0194` | `xhci_hcd` | 5,000 Mbit/s |
| `qemu-xhci` | `1b36:000d` | `xhci_hcd` | 5,000 Mbit/s |

Both starts must find the requested controller in the actual path to the live drive in sysfs. The [probe](tests/usb_path.py) checks its PCI class and identity, the host controller driver, the `usb-storage` interface and negotiated link speed. The speed describes the USB connection. It cannot predict file transfer time. Each selected controller gets two separate logs, for example `live-usb-ehci.log` and `live-usb-ehci-repeat.log`. Omitting the option keeps the existing xHCI launch and checks.

This tests a temporary session. Use the [USB installation and recovery exercise](INSTALL.md#test-installation-from-virtual-usb) to attach a separate virtual target disk. Earlier media with the optical-only check require a fresh build. Physical USB drives and firmware on real machines need separate testing.

#### Test a private ZIP after transfer

Verify the [ZIP from the builder](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) against its original SHA-256 before opening it. In a separate checkout of the same revision, put the verified local ZIP in `out/previews`. The commands below take only the ISO and its checksum from the archive, then use the test scripts from Git. Run them on Linux with the [host tools](#host-prerequisites) and `unzip`. Change `arch` to `amd64` for Intel or AMD and `profile` to `core` for the console edition.

```bash
set -euo pipefail
arch=arm64
profile=desktop
name=blasto-$profile-$arch
folder=$name-preview
zip=$PWD/out/previews/$folder.zip
testdir=$(mktemp -d)
git archive HEAD scripts tests vm | tar -xf - -C "$testdir"
dir=$testdir/out/$arch
if [[ $profile == desktop ]]; then
    dir=$testdir/out/desktop-$arch
fi
mkdir -p "$dir"
unzip -p "$zip" "$folder/$name.iso" > "$dir/$name.iso"
digest=$(unzip -p "$zip" "$folder/SHA256SUMS" | awk -v iso="$name.iso" '$2 == iso {print $1}')
[[ $digest =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$digest" "$name.iso" > "$dir/iso.sha256"
(cd "$dir" && sha256sum --check --strict iso.sha256)
(cd "$testdir" && python3 tests/boot.py "$arch" --profile "$profile" --live-usb --timeout 2700)
(cd "$dir" && sha256sum --check --strict iso.sha256)
printf 'Private test evidence in %s\n' "$dir"
```

Check `live-usb.log` and `live-usb-repeat.log` for `BLASTO_USB_READY`, `BLASTO_SESSION_READY` and `BLASTO_OFFLINE_OK`. Keep raw logs and captures private. See the [boot results](RESULTS.md#booting-the-extracted-isos).

### Exercise the VM Check window

Run `scripts/build-tools` on an amd64 host first. Use the GTK 3, Inkscape, Xvfb and Xauth packages from the [UI checks](.github/workflows/ci.yml). Use a separate display so **Copy report** never changes your desktop clipboard.

```sh
xvfb-run -a -s '-screen 0 800x568x24 -nolisten tcp' /usr/bin/python3 tests/guest-window-ui.py
BLASTO_UI_DARK=1 BLASTO_UI_LARGE_TEXT=1 xvfb-run -a -s '-screen 0 640x448x24 -nolisten tcp' \
  /usr/bin/python3 tests/guest-window-ui.py
```

This checks keyboard navigation, manual copy, errors, closing during refresh and the standard and Windows views with simulated devices. The separate [live guest check](tests/guest-check) opens the actual window on current Desktop images with no target disk and compares its report to `blasto-guest`. It does not use the clipboard. Core keeps the terminal command.

### Check Desktop shutdown

The [installation test](tests/install-vm.py) watches the Desktop serial console until QEMU exits. A guest can show a working panel and still report a graphics problem during power-off. If a Linux warning identifies the VirtIO GPU after systemd or the kernel announces power-off, the test stops. Record the guest kernel version, display adapter and phase. Recheck on a fresh disposable disk and compare a normal start with the [older kernel test](RECOVERY.md#try-an-older-kernel-on-desktop). Keep the console log private.

During a recovery test on x86-64, Debian 6.12.117 reached the panel and then reported a VirtIO GPU warning on two separate disks. The same test with 6.12.122 on the first disk shut down cleanly. Start with the current kernel. If you need to compare versions, record the display type for **each** boot. A successful shutdown with a different adapter leaves the original problem open.

Debian lists [an upstream change to VirtIO GPU shutdown](https://github.com/torvalds/linux/commit/183a08715af1491d381b4e22efd61578fbe05fa5) in 6.12.121. The 6.12.122 driver also skips the device reset at shutdown. We have not established that this change explains the difference between the two kernels.

The [observer](tests/desktop_poweroff.py) looks for specific messages. A quiet console, a different driver or a warning that uses different wording can escape this check. Verify the display and shutdown on the intended VM product separately.

### Test Desktop input and sound

Use the two locally built Desktop ISOs with QEMU's USB tablet, USB keyboard, Intel HDA output codec and WAV backend. Start these commands from the project root. Each boots a new live session with 2 GiB of memory, no installation disk and no network.

```sh
python3 tests/desktop-devices.py amd64
python3 tests/desktop-devices.py arm64
```

The [runner](tests/desktop-devices.py) checks the local ISO checksum before and after the run. It waits for LXQt and a [temporary GTK window](tests/desktop_devices_guest.py) before sending a pointer movement and a left click. The guest verifies a short test word one character at a time. It then selects a PipeWire ALSA output and plays two generated tones. QEMU sends this output only to a local WAV file. No host microphone or sound server is used.

Keep `out/desktop-ARCH/devices-*/` private. Each run uses a new directory with the guest console and the emulated playback. The [signal check](tests/desktop_devices.py) requires at least four 50 ms blocks at 440 Hz followed by four at 880 Hz, with both stereo channels matching each block. This tolerates scheduling pauses during software emulation. It does not measure dropout rate, latency, physical sound quality or microphone support.

#### Change the display while LXQt is running

Use the same live desktop media. Add `--resize` to check pointer and keyboard input during a resolution change. This test works on the guest's single virtual display and changes only the temporary session. Start in the default mode with 800 × 600 available.

```sh
python3 tests/desktop-devices.py amd64 --resize
python3 tests/desktop-devices.py arm64 --resize
```

The test clicks an input field, types a word and submits it in the initial mode, at 800 × 600 and after restoring the original resolution. Each time, the QEMU frame must be complete and nonblank and its size must match the GTK root window. A window or panel can appear on an unfinished background. The test samples both sides of the stock wallpaper and waits for at least eight distinct colors on each side. On return, at least 40 of 48 samples must match the original. It tries up to 16 captures a second apart. The guest checks the active X11 output after each change. If input fails at the smaller size, the guest attempts to restore the original mode before exiting. A failed assertion stops the test. A forced VM shutdown discards the session.

The same live ISO and HDA checks apply. The three screen captures stay next to the private log. A successful guest mode change leaves automatic resizing by the host window and vendor guest tools unverified.

#### Test the firmware display

When Linux exposes only the primary EFI VGA framebuffer, Desktop can use Debian’s `xserver-xorg-video-fbdev` driver. The [udev rule](desktop/71-blasto-display.rules) lets logind grant the active local user access to that display. It matches only `fb0` under `efi-framebuffer`. It does not grant video group membership or change the rules for DRM devices. Processes in that session can read and modify the screen. Use a dedicated VM for testing. An existing open device descriptor can outlive a session change.

Rebuild the Desktop cache, provision a fresh guest and rebuild the ISO after adding the driver. QEMU needs `ramfb` and firmware that initializes it. Run the following checks separately from `--resize`.

```sh
python3 tests/desktop-devices.py amd64 --ramfb
python3 tests/desktop-devices.py arm64 --ramfb
```

The test uses a fixed display with no VirtIO GPU. It requires a single EFI framebuffer, no DRM card, current seat permissions, a non-root user outside the video group and a running Xorg framebuffer session. It checks the graphics line in `blasto-guest`, the displayed wallpaper, USB click, typing and HDA playback at the firmware resolution. The default test still uses VirtIO graphics. A pass here does not verify vendor drivers, 3D acceleration, physical graphics or a particular commercial VM.

### Check offline video playback in Firefox

Install Debian’s `ffmpeg` on the **test host**. Use an ordinary Desktop ISO and the default VirtIO display. These tests attach no network interface or target disk.

```sh
python3 tests/desktop-devices.py amd64 --video
python3 tests/desktop-devices.py arm64 --video
```

After the USB input and sound checks, the [test](tests/desktop_video.py) sends a short, silent VP8 WebM to the live user. Firefox ESR opens it in a temporary profile. Three colored bands rotate every two seconds. The host samples the virtual monitor and requires two complete rotations. Look for `Firefox showed two full VP8 color cycles` and the final stereo check. The seven private `video-*.ppm` files in `out/desktop-ARCH/devices-*/` show the transitions.

The existing sound check uses two separate tones. This video test measures neither audio synchronization nor smoothness. It does not test other codecs, streaming, hardware decoding or playback in another VM product. Use `--basic`, `--resize` and `--ramfb` in separate runs.

## Evidence and measurements

Run `scripts/manifest amd64 core` after a clean shutdown to check the QCOW2 image, export the installed package inventory including held packages and packages selected for future removal, and record the disk, seed and inventory digests. The records are unsigned. Booting a writable VM changes its digest.

For Core, Desktop, Docker or recovery, use a standalone disk and its matching seed. The command locks the VM and reads the filesystem without mounting it. It rejects incomplete package transactions, a missing native Blasto package or a package built for the wrong CPU. Use a temporary filesystem with space for a sparse copy of the guest partition. For example, `TMPDIR=/path/to/scratch scripts/manifest arm64 desktop` keeps the large working files off the build volume. The private temporary directory is removed on exit.

The two published reports are `packages.tsv` and `SHA256SUMS`. The checksum list is replaced last. Check all three hashes against the disk, seed and package list before using them. If an export is interrupted, run it again on the shut-down disk before continuing.

For a five-boot sample, run `python3 tests/measure.py amd64` or add `--profile desktop`. The harness waits 120 seconds after a checked session with applications closed, then reports memory, disk, swap and guest CPU. CPU covers the final ten seconds and excludes idle and I/O wait. The raw logs and `measurements.json` stay beside the disk. A failed boot stops the series. Compare timings only on an otherwise idle host with identical settings. See [test results](RESULTS.md) for what passed.

### Measure an installed Btrfs guest

Use a standard [live ISO](#live-iso) in a private build tree. The [installed measurement tool](tests/measure-installed.py) creates a fresh offline QEMU guest and a temporary local owner. Allow space in `out/` for a 4 GiB Core or 8 GiB Desktop sparse disk. Keep earlier reports safe. The tool refuses to overwrite them.

```sh
python3 tests/measure-installed.py amd64 --profile core
python3 tests/measure-installed.py arm64 --profile desktop
```

Repeat for the other profile on each CPU. The test checks the ISO checksum, installs from the terminal, boots the system once to verify the account and initial installation, then measures five more cold starts of the same disk. It uses two virtual CPUs and 2,560 MiB RAM. The elapsed time starts at QEMU launch and includes firmware and a local console login. Desktop also requires a keyboard sign-in, the LXQt panel, Openbox, the file manager and an X11 window manager check. Software emulation and host load affect the times.

Each sample waits 120 seconds after the ready signal and measures CPU activity over the last ten seconds. Memory is MemTotal minus MemAvailable. `blasto-status` counts the shared Btrfs filesystem once plus EFI. The first checkpoint, user data and logs contribute to the used blocks. This differs from the uninstalled ext4 development disks. Above-target readings stay in the report.

After the final image check, look for `out/installed-PROFILE-ARCH.json`. The report contains only the input ISO hash, target, readings and summary. The runner discards the test machine at the end. A stopped or incomplete run leaves no final report. Keep any temporary material from a failed build private.

### Save five numbered QEMU records

For a repeatable comparison with [the host measurements](#measure-a-single-machine), build the native budget tool with `scripts/build-tools` on a supported Linux host and use the following option. Choose the same CPU and edition as your standard ISO.

```sh
python3 tests/measure-installed.py amd64 --profile core --record-samples
```

The guest checks for QEMU, offline interfaces and a standard installation. The runner numbers the five starts, checks each record with the [host reader](tests/host_samples.py) and repeats the budget calculation on the build host. It keeps readings above the targets. Missing, repeated or inconsistent readings stop the run. The reduced-memory workload is a separate test. For all three measurement modes, a [VirtIO GPU warning during Desktop shutdown](tests/desktop_poweroff.py) stops the run even if QEMU exits successfully. Repeat the full run on a fresh VM after investigating the warning.

The private report `out/recorded-core-amd64.json` includes the ISO digest, five readings, summaries, the count within both goals and five measurement records. Each string in `records` has nine lines. To repeat the summary, save each string as a separate text file and use the corresponding `samples` entry’s `ready_seconds` with `tests/host_samples.py` and `--host qemu`. Keep the files in order. The runner discards the rest of the console output and refuses to overwrite an earlier report. A QEMU reading cannot establish physical performance.

#### Try a smaller guest after installation

Use the same media, build host and free space as the [five-start comparison](#measure-an-installed-btrfs-guest). Select one command below. Replace `amd64` with `arm64` to use the other guest CPU.

```sh
python3 tests/measure-installed.py amd64 --profile core --reduced-memory
python3 tests/measure-installed.py amd64 --profile desktop --reduced-memory
```

Setup uses 2,560 MiB. Two offline starts then use 512 MiB for Core or 1 GiB for Desktop. Each runs the [workload](tests/installed-workload) after the ordinary idle check. The [reader](tests/reduced_memory.py) checks both observations and writes a separate report such as `out/workload-core-amd64.json`. Keep this file separate from the five-start comparison. See the [eight measured boots](RESULTS.md#a-short-workload-with-less-memory).

#### Measure Core recovery under memory load

Use a fresh, unmodified Core ISO from this tree. The [runner](tests/measure-core-pressure.py) needs QEMU, UEFI firmware, room for a temporary 4 GiB disk plus an overlay, and enough host RAM for a 2,560 MiB guest. Run one CPU at a time for timing comparisons.

```sh
python3 tests/measure-core-pressure.py amd64
python3 tests/measure-core-pressure.py arm64
```

This is a destructive **guest test** confined to new offline VM disks. It installs Core once and makes ten independent starts from that installation. Each pair compares the Debian default (`always`) with `transparent_hugepage=never` for one boot. The test edits the current GRUB entry over the QEMU console and checks the kernel arguments and active policy. It alternates the order after each pair and starts the two CPUs in opposite orders. Every trial gets a new disk overlay and a separate copy of the UEFI settings.

After the usual 120-second idle sample, the [guest](tests/core-pressure-guest) holds 1,792 MiB, writes a marker every 4 KiB, then compresses and reads back 32 MiB of repeated package metadata. While that memory remains allocated, [an intentional package setup failure](tests/installed-update) tests the pre-upgrade checkpoint. The guest checks every marker before releasing the buffer. The runner boots the same ISO, restores the checkpoint, then signs back in to check the package database, installed version, package audit and retained home file.

Only ten complete trials produce `out/core-workload-amd64.csv` or `out/core-workload-arm64.csv`. Keep previous results elsewhere before repeating. The report records the boot order, [native memory decision](src/budget.blasto), available memory, process huge pages, elapsed guest times and the starting memory pressure counters and their changes in microseconds. `miss` marks a memory budget miss. `recovery` records a successful restore and sign-in. Timing excludes recovery. Compare the readings only under similar test conditions. A lower idle reading alone cannot establish better application performance.

Linux reports each `/proc/pressure/memory` total in whole microseconds. Subtracting two readings can give a `full_us` change one microsecond larger than `some_us`. For example, if 1,100 and 900 nanoseconds rise to 1,300 and 1,100, the reported values move from (1, 0) to (1, 1). Keep both changes as observed. The [pressure check](tests/core_pressure.py) still requires nondecreasing counters, `full` at most `some` at both endpoints and `full_us` no greater than `some_us + 1`.

#### Compare anonymous page sizes

After a Core build, run `python3 -IS tests/measure-core-pressure.py amd64 --page-sizes` on a Linux host. Substitute `arm64` for ARM64. To require hardware acceleration on a matching CPU, add `--kvm`. Keep the other host workloads quiet. Run just one guest at a time. A new run needs a fresh output path.

This test starts a fresh installation once. It makes three independent overlays of that installation. Each gets one cold start under load, one offline Btrfs restore and one login to check recovery. The order on amd64 is Debian's default, mixed, then disabled. ARM64 reverses the order. The mixed boot adds `transparent_hugepage=never thp_anon=64K,512K:always` to GRUB for that boot only. It disables 2 MiB anonymous huge pages and enables the two smaller sizes. The disabled control uses only `transparent_hugepage=never`. No boot configuration file changes.

The [guest](tests/core-pressure-guest) checks the boot line, global switch and individual anonymous page settings. It reads `vm.min_free_kbytes` and the system-wide `anon_fault_alloc` counters for 64, 512 and 2,048 KiB pages. The CSV records how much each counter increased while the guest touched the 1,792 MiB buffer. Other guest processes can contribute to these counts. The process's `AnonHugePages` field alone cannot confirm the use of smaller sizes.

Only a complete run writes `out/core-page-sizes-amd64.csv` or `out/core-page-sizes-arm64.csv`. The accelerated files include `-kvm` before the CPU. Compare idle memory, allocation time and package recovery with the controls. Treat one run as a screening test and repeat it before drawing conclusions about application performance. Keep Debian's default on installed systems.

#### Repeat the Core workload with KVM

Use a Linux host with the [matching CPU and an accessible KVM device](VM-HOST.md#check-the-running-system). Build the same Core ISO as above. For an x86-64 host, run `python3 -IS tests/measure-core-pressure.py amd64 --kvm`. On ARM64 substitute `arm64`. The runner uses a fixed offline configuration. It stops if acceleration is missing, the guest has a network adapter or a sample cannot be restored.

The monitor must confirm active KVM in 31 separate QEMU processes. These cover one installation, ten measurements, ten restores and ten logins after recovery. The [guest checks](tests/installed-update) allow only the package failure and verification steps on the 4 GiB pressure disk. This run keeps its own file, such as `out/core-workload-kvm-amd64.csv`. Record the host, CPU and run date alongside it. Keep software emulation, KVM and physical machine results separate.

For an optional hosted run, choose **Actions → Test Blasto OS → Run workflow**, select `main`, select the guest CPU and choose `pressure-kvm`. The build host downloads inputs. Every guest runs offline. A complete run prints the table header and ten checked rows with the prefix `KVM_CSV ` in the public log. No guest disk, console transcript or owner password is uploaded. An unavailable device stops the job before media preparation. Keep ARM64 marked unverified until a host exposes the device and the test passes.

#### Compare page sizes with hardware acceleration

In **Actions → Test Blasto OS → Run workflow** on `main`, choose the guest CPU and **pages-kvm**. Leave both host checks on **skip**. The default remains **simulate**. The existing **pressure-kvm** selection keeps the ten-trial comparison of two settings.

Use **pages-kvm** for one run each with Debian's default, the 64 KiB and 512 KiB combination and the disabled setting. These changes last for one boot. Each run uses a fresh overlay, the same workload, an interrupted package upgrade and Btrfs recovery. The build uses the network. Measurements, installation and recovery are offline.

Check the ISO digest before and after the trial. Look for the KVM confirmation from the monitor for each measured guest and the three complete `KVM_PAGES_CSV` data rows. A missing device or failed recovery leaves that CPU unverified. The initial software boots only check the media. Treat the results as VM measurements. A single sample cannot establish normal performance on physical machines.

#### Collect a Debian reference

Use an isolated Debian 13 installation with Debian's original packages, ext4 root, an EFI partition and an unprivileged test account named `blasto`. Select standard system utilities for the console baseline. For the graphical baseline also select the LXQt desktop with its default Xfwm4 window manager. Record any extra tasks the installer selected. Check the package mirror for errors before accepting a setup. Run `dpkg --audit` in the guest. For the QEMU desktop reference, also verify that `task-lxqt-desktop`, `qemu-guest-agent` and `spice-vdagent` all have status `install ok installed` with `dpkg-query -s`. Repeat incomplete installations before collecting results. Use temporary credentials and discard the test disk afterwards.

For a graphical run, confirm one sign-in and shut down before starting the five measurements. Debian’s SDDM greeter can remember the username. Check which field has focus and wait for the sign-in window to paint fully before typing. On each measured boot, verify a complete LXQt session using the same [readiness checks](tests/installed-sample). Discard an interrupted series and record the reason for repeating it.

Match the profile, architecture, virtual disk size, QEMU machine type, two virtual CPUs, 2,560 MiB RAM and UEFI settings. Remove the installation media and network adapter for measurements. Verify the account once. For each of five subsequent cold boots, time QEMU launch through console sign-in and, for Desktop, a sign-in to LXQt. Pass the [sampling script](tests/installed-sample) to the serial session and invoke it there as the test account.

```sh
bash installed-sample amd64 core debian
bash installed-sample arm64 desktop debian
```

Pick one command per VM and substitute the matching CPU and profile. Stop timing at `BLASTO_SAMPLE_READY` and collect the sample through `BLASTO_SAMPLE_DONE`. The same 120-second window and CPU counters apply to both distributions. The Debian mode reads kernel and filesystem statistics directly without installing Blasto tools. It requires ext4 and checks the Debian version. The [reader](tests/installed_metrics.py) accepts these records with `source="debian"`. Keep them separate from the Btrfs measurements and record the package selection, storage layout, shutdown method and any remaining differences.

#### Measure a single machine

The [twenty QEMU readings](RESULTS.md#five-starts-on-each-vm-check-preview) include all five measurements for each edition and CPU. They show how to report a missed target.

Use this procedure inside an installed Linux system. It works with one edition and CPU at a time. To compare Blasto with Debian, repeat the five starts on a matching Debian 13 system using the [same selection and layout](#collect-a-debian-reference). Keep test media, personal disks and data detached. Use a disposable VM for installation. This measurement does not add a physical installer.

1. Record the model family, host OS, VM product and version, firmware, kernel, ISO digest, package choices, guest tools, RAM, disk and display settings. Document differences between systems. Use root, optional separate `/boot` and a FAT EFI partition. Keep `/home`, `/usr` and `/var` on the root filesystem. Exclude encrypted home and other split layouts.
2. Copy [installed-sample](tests/installed-sample) to the guest before timing. Check the copy against the trusted checkout. Sign in once, dismiss any welcome screens and shut down. Disconnect networking and keep adapters down. Never change a machine’s network settings from a remote shell.
3. On each cold start, time power-on through sign-in and readiness with a separate stopwatch. From a local console as the unprivileged test user run the matching command. Use `core` for the console edition, `amd64` for x86-64 and `debian` for the reference. Replace `parallels` and the final number as appropriate. For Desktop, sign in to LXQt as the same user and leave it idle. Use the same sequence on every boot.
4. Stop the timer at `BLASTO_SAMPLE_READY`. Let the sample finish. The script waits 120 seconds and measures CPU activity over the last ten. Keep only the output from `BLASTO_SAMPLE_HOST` through `BLASTO_SAMPLE_DONE`. If either marker is missing or an app interrupts the reading, discard the incomplete series and note why.
5. Save each report privately off the measured system. Record the time separately in seconds, to at most two decimal places. Shut down completely and repeat on starts 2 through 5. Keep manual timings separate from the automated QEMU results. Include any time needed to type commands in the description of your method.

```sh
bash installed-sample arm64 desktop blasto --host parallels 1
```

Use the value from `systemd-detect-virt --vm`. Expected values include `parallels`, `vmware` for Fusion or Workstation, `microsoft` for Hyper-V, `qemu` and `kvm`. Check the actual product separately. The label `none` means systemd detected no VM. It cannot identify physical hardware. A `kvm` label cannot establish acceleration. The sampler checks the label, container status and inactive links at the start and end. It cannot prove that the machine stayed isolated in between.

On a trusted Linux build host, run `scripts/build-tools` and summarize the five files in order. Replace these example times with the measured values.

```sh
python3 tests/host_samples.py arm64 desktop blasto --host parallels \
    --start 48.3 run-1.txt --start 50.2 run-2.txt --start 47.8 run-3.txt \
    --start 49.1 run-4.txt --start 48.7 run-5.txt
```

The JSON includes all readings, medians, minima and maxima. For Blasto it also rechecks each memory and disk decision using the local native budget tool. Keep individual misses. Confirm that all five starts used the same hardware, edition and configuration. Numbers and labels alone cannot establish that. Share the measurements and relevant configuration after review. Keep raw records, device identifiers and login information private.

#### Compare ten starts on one machine

Use [the paired report](tests/compare_starts.py) on the trusted Linux build host when you have both five-start series for one CPU and edition. Use the same physical test machine or the same VM product and configuration. Keep power settings, display, networking and timing method consistent. Record kernel and package differences separately.

Put the ten short reports in a new private folder. Use the names `blasto-1.txt` through `blasto-5.txt` and `debian-1.txt` through `debian-5.txt`. For each system supply the five measured times in boot order. These times are examples. Choose the label that systemd reported on both systems.

```sh
python3 -B tests/compare_starts.py amd64 core readings --host none \
    --blasto 21.15 22.17 21.26 21.06 21.82 \
    --debian 22.03 23.08 21.72 20.46 21.15
```

The Markdown table shows all ten readings and subtracts the Debian median from the Blasto median for each metric. A negative memory difference means Blasto used less memory. CPU differences use percentage points. The Blasto target count includes only starts that met both limits. Check the reported RAM totals and the machine configuration before comparing results. The label `none` means systemd detected no VM. The report cannot verify the machine or establish physical support.

#### Compare the Desktop package lists

Before timing the Debian guest, record its package-list digest and installed package sizes. Run the first command unchanged to match the [input hashes](evidence/input-digests.csv). It includes every entry returned by dpkg. The second command keeps only installed packages. Keep its output off the measured filesystems.

```sh
dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\n' | LC_ALL=C sort | sha256sum
dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\t${source:Package}\t${Installed-Size}\t${db:Status-Status}\n' |
  awk -F '\t' '$6 == "installed"' | LC_ALL=C sort
```

Compare binary names with the `disk` rows in the matching [Blasto inventory](release/INVENTORY.md). An exact match also requires the same version and architecture. For the [size breakdown](RESULTS.md#which-desktop-packages-differ), verify name, version, architecture, source and declared size in the matching signed Debian indexes. Include the `non-free-firmware` index if Debian selected CPU firmware. Keep source packages installed on both Debian desktops and absent from both Blasto desktops. Sum `Installed-Size` in KiB per source and CPU. Rank by the two CPU totals combined and divide each CPU total by 1,024 for MiB. These figures estimate installed files. Use the separate filesystem readings for actual disk use.

#### Check an unusually busy desktop

Use a separate five-start series and leave the comparison intact. Keep the same CPU count, network isolation, disk sizes and sign-in steps. Use a 2,560 MiB guest and repeat separately with 1,024 MiB for the smaller amd64 Blasto Desktop case. When the desktop is ready, start a monotonic timer. At 110, 120, 150, 180 and 210 seconds, record the first eight fields after `cpu` on the first line of `/proc/stat`. Subtract consecutive samples. Sum those eight differences to obtain total ticks. The fourth and fifth differences are idle and I/O wait ticks. Exclude both from busy time.

For the [follow-up data](evidence/desktop-cpu.csv), calculate `100 × (total_ticks − idle_ticks − wait_ticks) / total_ticks` for each row. Round to two decimals. Group by architecture, system, RAM allocation and interval to find the median, minimum and maximum. The `sample_s` column records elapsed guest time between readings. Only aggregate CPU counts are included.

#### Rebuild the comparison tables

After `scripts/build-tools` on the amd64 build host, run the [comparison tool](tests/compare_installed.py) on the exported readings.

```sh
python3 tests/compare_installed.py evidence/installed-boots.csv
python3 tests/compare_installed.py evidence/earlier-installed-boots.csv
```

The first table gives exact median RAM in KiB. The second table rounds to tenths of a MiB. Use the per-boot decisions for the count within both limits. A median can hide an occasional miss.

Use these columns in this order.

```text
profile,architecture,system,boot,ready_seconds,memory_KiB,disk_KiB,swap_KiB,busy_percent
```

Record five rows numbered 1 to 5 for each combination of `core` or `desktop`, `amd64` or `arm64`, and `blasto` or `debian`. Keep only the numeric readings and those labels. Use whole KiB and up to two decimal places for seconds and CPU use. The tool checks the complete set of 40 readings and uses the native [budget program](src/budget.blasto) on each Blasto sample. Disk difference is the percentage change from the corresponding Debian median. RAM difference is Blasto minus Debian in MiB. Both compare the medians before rounding.
