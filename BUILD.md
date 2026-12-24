# Build a development preview

Use a Linux x86-64 host. Run the build as an ordinary user. Products go to `out/`. The reference host uses Debian 13 with gcc, gcc-aarch64-linux-gnu, libc6-dev-arm64-cross, binutils, dpkg-dev, Python 3, curl, xz-utils and qemu-user. On Ubuntu, install qemu-user or qemu-user-static with a matching command name.

## Native tools

Install [Rust](https://rustup.rs/) and [Blasto 0.7.0](https://github.com/blastoinc/blasto/releases/tag/v0.7.0). The Linux x64 release archive used here has SHA-256 `1ca8a7a9afa05469fb8f91125fc58b3922b23da6edd5c425700b66d4c4ebaa59`. From the repository root run these commands.

```sh
rustup toolchain install 1.90.0 --profile minimal --target aarch64-unknown-linux-gnu
export RUSTUP_TOOLCHAIN=1.90.0
scripts/build-tools
python3 tests/check-tools.py
```

Blasto emits Rust for both targets. The build uses rustc with explicit GNU linkers because the default linker on the build host targets x86-64. On a standard Debian install no sysroot override is needed. For an unpacked cross compiler set `ARM_SYSROOT` to its root and `QEMU_LD_PREFIX` to the target library prefix.

Run `BLASTO_ADVISER="$PWD/out/adviser-amd64" scripts/blasto-hw` to inspect local Wi-Fi interfaces without installing a package. The collector reads sysfs, including per-radio hard blocks when available. It never initiates a scan, guesses at missing firmware or changes the system.

The binary takes four observations for **one** adapter in this order.

| Field | Valid inputs |
| --- | --- |
| Interface | present, absent, unknown |
| Radio switch | open, blocked, unknown |
| Scan | passed, failed, untested |
| Required firmware | unknown, missing, verified-usb |

Try the fixture `out/adviser-amd64 present open failed unknown`. The final field is a simulation input for now. Only use `verified-usb` when the required file is missing and a verified copy of the matching Ubuntu linux-firmware package contains it. The live collector always supplies `untested unknown` for the last two fields. The CLI never installs firmware.

## Resource report

Run `blasto-status` in the guest. The Blasto budget tool compares one sample against the [Core and Desktop targets](GOALS.md). It computes used memory from MemTotal minus MemAvailable and adds the used space on the root, boot and EFI mounts. It assumes the VM's standard partition layout. A browser session or early boot can affect the result. This command alone cannot establish a benchmark.

## Two boots from disk

These disposable VMs automatically sign in an unprivileged user on the local serial console. Do not put sensitive files on them, expose their consoles or deploy them to hardware. For the host install `qemu-system-x86 qemu-system-arm qemu-utils ovmf qemu-efi-aarch64 dosfstools mtools`. Debian's default firmware paths are used. Set `QEMU_SHARE` to an alternate directory containing `OVMF/`, `AAVMF/` and `qemu/` if necessary.

After building the native tools, run from the repo root.

```sh
scripts/fetch
python3 tests/boot.py amd64
python3 tests/boot.py arm64
```

The download step checks SHA-256 pins for Ubuntu's [minimal 24.04 VM images](https://cloud-images.ubuntu.com/minimal/releases/noble/release-20261211/), the Noble InRelease, package indexes and GNU hello packages. Refresh these pins and review security updates before considering any release. This preview uses generic kernels and Ubuntu's original UEFI bootloaders. Secure Boot remains untested.

1. Provisioning copies the matching image and firmware variables under `out/<arch>/`. A read-only NoCloud drive includes the package built from this checkout and a small Ubuntu mirror. The guest verifies Ubuntu's original signed metadata with APT and installs GNU hello. It tests DHCP and local gateway name resolution on a restricted virtual network. External DNS and internet access are outside this test.
2. The guest removes the cloud metapackage, Snap daemon and SSH server packages to reduce background work. The system retains APT. Cloud-init runs only during provisioning. The VM shuts down.
3. The test boots that same disk offline with the setup drive detached. It checks the console account, architecture, network isolation, package persistence, native diagnostics and absence of the compilers. The host uses QEMU's control channel to press the virtual power button.

Logs stay under `out/<arch>/`. Use `--offline-only` to rerun the second boot. To provision again, move the existing output directory aside first. A slow emulated host can use `--timeout 3600` (seconds per boot).

For interactive use run `scripts/vm amd64 offline` or `scripts/vm arm64 offline` after provisioning. Use `blasto-hw` and `blasto-status` in the console. The `isolated` mode adds a restricted virtual NIC. No mode forwards host ports. These are development disks with per-VM identity and state. Rebuild them locally instead of redistributing initialized copies.

## Recovery check

`blasto-recovery` is read-only. It uses Blasto's inline Rust support to read the running kernel name, look for kernel images and optional matching initramfs files in `/boot`, and request available space from `/usr/bin/df`. The warning thresholds are 512 MiB on root and 128 MiB on boot. On a single filesystem both readings refer to the same free space, so never add them together. These thresholds are early warnings. The package manager must still estimate the space needed for an update. An alternate pair of files does not establish that a bootloader entry works.

## Measure Core

After both smoke tests, run `python3 tests/measure.py amd64` or `python3 tests/measure.py arm64`. Each run powers on an existing disk five times. It records wall time from VM launch to a checked serial session, waits 120 seconds in the guest, and collects memory, disk, swap and aggregate guest CPU utilization. The CPU interval is the final ten seconds, with idle and I/O wait excluded from busy time. The raw serial transcripts and `measurements.json` stay beside the disk. A failed boot stops the series. Compare times only on an otherwise idle host with identical emulation settings.

## Desktop development

The experimental desktop adds Xorg, LXQt, Openbox, PCManFM-Qt and QTerminal. It signs in the same preview user on the first virtual terminal. The local application menu includes **Blasto System Report**. A browser, a graphical installer, physical hardware support and a complete audio stack are still pending.

Use Debian 13 with the Core prerequisites plus `apt e2fsprogs inkscape`. Allow 8 GiB of working space per target. Run as a regular user from a checkout with no spaces in its path. Replace `amd64` with `arm64` for the second target.

```sh
scripts/cache-profile amd64 desktop
python3 tests/boot.py amd64 --profile desktop
```

The cache step reads the package status and Ubuntu archive keyring from the pinned disk image with debugfs. APT resolves [the desktop list](vm/desktop.packages) using its own temporary state and signed Ubuntu repositories. It only downloads packages on the host. Package versions can change with updates. Each build records SHA-256 sums beside `apps.img`. The guest checks the manifest from its seed drive before installing packages. Always regenerate the cache from trusted sources. Keep it private to the build user.

The second boot runs without either setup drive, checks the window manager, panel and desktop process, and saves the QEMU framebuffer in `out/desktop-amd64/offline.ppm`. Emulation without KVM can take many minutes. Increase `--timeout` if needed.

On a local graphical Linux machine with a QEMU GTK frontend, run `BLASTO_PROFILE=desktop scripts/vm amd64 offline` after creating the disk. Automatic login is intended only for this disposable VM.

## Kernel recovery drill

Use a separate VM to exercise GRUB's one-time boot selection. Keep the Core guest unchanged. The host prerequisites match Desktop except for Inkscape. These commands need a newer Ubuntu virtual kernel than the one on the pinned image.

```sh
scripts/cache-profile amd64 recovery
python3 tests/boot.py amd64 --profile recovery
```

The guest records the running version, installs the distribution update, and selects the original kernel's GRUB entry for one boot. The next two boots check the actual running version against the previous and updated versions respectively. Both must pass the offline console checks. A missing menu entry, unchanged kernel version or ignored one-time selection fails the drill. On a previously tested disk `--offline-only` checks just the updated kernel. Logs go in `out/vm-recovery-amd64/`. Substitute `arm64` for the other target.

This exercises manual fallback to an installed kernel. It does not simulate a power loss, roll back user data or test a whole-system snapshot.

## Record an image

After shutting down a VM, run `scripts/manifest amd64 core` with the appropriate architecture and profile. This verifies the QCOW2 structure, reads the installed dpkg database without mounting the disk, writes `packages.tsv` and records SHA-256 digests for the disk, setup drive and inventory. These are unsigned local records. Booting a writable disk changes its hash. The partition offset applies only to the pinned base images.

## Optional developer VM

```sh
scripts/cache-profile amd64 docker
python3 tests/boot.py amd64 --profile docker
```

This adds Ubuntu's docker.io, docker-compose-v2 and docker-buildx packages to a fresh VM. It never installs Docker on the build host. The guest provisioning test imports a scratch image containing the local Blasto adviser and its runtime libraries. Compose runs it as an unprivileged UID on a read-only filesystem with no network and no registry pulls. The test removes the temporary image and checks that the local preview user has no Docker group membership. The offline boot checks the service, CLI plugins and socket permissions.

The preview console cannot control this privileged daemon. Use the profile to test engine integration. A regular developer account needs a separate rootless setup or an explicit administrator decision. Membership in the docker group would grant effective root access.

## Read-only installation preview

Run `blasto-plan desktop vda` in a VM with the latest tool package, or `out/install-amd64 core vda` from a build directory. Supply a whole disk name without the `/dev/` prefix. Use `blasto-plan cancel vda` to skip inspection. The Blasto planner reads sysfs metadata only. It reports read-only devices, holders, existing partitions and insufficient capacity. A capacity pass says nothing about filesystems, raw data or mount state. There is no partition writer in this command. The provisional minimums are 4 GiB for Core and 8 GiB for Desktop, including room for updates.

## Experimental UEFI live ISO

Start with a powered-off, freshly provisioned, disposable Core or Desktop VM. The test builder captures its root filesystem. **Never use a personal or previously used disk.** Its files and logs are included. Keep generated images local until they have passed a separate privacy, licensing and security review.

Install `grub-common xorriso squashfs-tools cpio zstd e2fsprogs` on the Linux build host in addition to the VM dependencies. The scripts fetch Ubuntu's architecture-specific EFI modules and static BusyBox from pinned package archives.

```sh
scripts/cache-boot
scripts/iso amd64 core
python3 tests/boot.py amd64 --live
```

For Desktop use `scripts/iso amd64 desktop` and `python3 tests/boot.py amd64 --live --profile desktop`. Replace amd64 with arm64 as needed. An ISO attaches as an optical drive, with no installed disk required. The guest runs from read-only media and stores changes in a temporary overlay. Restarting discards the session. This preview has a custom unsigned UEFI loader and no legacy BIOS option. It targets a disposable test VM only.

The image builder assumes the original Noble partition map and kernel version. Keep the source VM powered off through the build. A boot test uses a virtual SATA optical drive on x86-64 and VirtIO SCSI on ARM64. It verifies that the live root is an overlay and the base is read-only.
