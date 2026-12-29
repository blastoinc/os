# Btrfs system recovery

**Btrfs system snapshots are required for release.** The [checkpoint store](recovery/checkpoints.py) and [Blasto space policy](src/snapshot.blasto) have passed isolated Linux tests in both amd64 and arm64 QEMU guests. The APT hook has also passed a [failed upgrade test](#apt-transaction-checkpoints) in both guests. The [live installer](INSTALL.md) creates the layout and can restore the system offline. Full release qualification is pending. This first implementation targets one virtual disk with UEFI. This choice keeps the ordinary APT workflow and uses copy-on-write storage for changed blocks. A fixed pair of full A/B system images would require separate update and capacity planning.

## Disk layout

| Location | Snapshot scope | Why |
| --- | --- | --- |
| Btrfs `@root` mounted at `/` | System files, `/etc`, `/boot` including kernels and initramfs, `/var/lib/dpkg` and APT state | Kernel, modules, libraries, configuration and package records must move together. |
| Separate Btrfs subvolumes | `/home`, `/var/log`, `/var/lib/docker` and `/var/lib/containerd` | Preserve user files, diagnostic history and container data across a system rollback. |
| Btrfs `@snapshots` | Read-only checkpoints and integrity records | Keep the recovery source outside the tree being replaced. |
| FAT EFI system partition mounted at `/boot/efi` | UEFI boot files | Firmware must read it directly. A root snapshot cannot restore it. Keep tested recovery media and a separate EFI repair procedure. |

**Account changes also roll back.** The system snapshot contains `/etc/shadow`, administrator groups and sign-in settings. Have the previous password available for recovery. Review users and groups and change passwords again after restoring an older account state. Restrict access to the disk and its backups. A system checkpoint contains unencrypted account records even if home encryption is enabled.

Nested subvolumes are excluded from a Btrfs snapshot. Remount them explicitly after recovery. Track applications that change persistent data formats. Restoring older software can leave it unable to read newer data. Keep separate, tested backups for important data and for device failure.

## Encrypted home and rollback

When the owner selects [home encryption](INSTALL.md#optional-encrypted-home), a third partition contains a LUKS2 volume. Debian unlocks it as `/dev/mapper/blasto-home` at boot. Its separate Btrfs `@home` subvolume must mount on `/home`. The original system-side `@home` subvolume remains empty and inaccessible to ordinary accounts. System checkpoints store the expected volume identifiers and verify the mount table, unlock settings, systemd helper and generator. They do not contain the passphrase or the home files.

The update hook checks the running mount against the expected decrypted filesystem and device. Live recovery verifies the encrypted partition identity and restores only the system. It never needs to unlock home. The unlock passphrase remains independent of login password changes and system rollback. A missing or damaged home volume requires separate recovery from a backup.

To test with [storage-enabled ISOs](BUILD.md#build-with-encrypted-home), use a different clean build directory for each run and repeat on `arm64`. The Desktop test also needs the matching Core recovery ISO.

```sh
python3 tests/install-vm.py amd64 --encrypt-home
python3 tests/install-vm.py amd64 --profile desktop --gui --encrypt-home
```

Each run creates a new 12 GiB virtual disk, requests distinct temporary credentials and verifies the LUKS2 mapping and a new checkpoint on the installed system. It boots Core recovery, checks that the encrypted partition stays closed, cancels once, restores the first checkpoint and reboots to verify the retained user file and configuration. The Desktop run types the unlock passphrase through the VM keyboard. Keep the temporary disk private. The test credentials are discarded.

## Checkpoint behavior

A standard Desktop VM can [restore from the same Desktop ISO](INSTALL.md#restore-a-checkpoint) used for installation. Keep that ISO and its checksum after ejecting the virtual DVD. Use the original Core ISO for Core. For Windows dual boot keep the [dedicated media](WINDOWS.md#if-anything-stops).

The privileged caller must hold the package transaction lock before creation. It must mount the top of a single-device Btrfs filesystem and check the disk identity. The store checks the top-level mount, a root-owned layout marker, the six subvolumes and private access to the snapshot directory. It audits the target package database and flushes pending writes before reading space counters.

The [Blasto gate](spec/recovery-checkpoint.blastospec) requires a positive update estimate, that estimate plus at least 512 MiB of data space, and at least 64 MiB of unused allocated metadata. A pass permits an attempt. It cannot reserve space or predict every package script. No old checkpoint is deleted to make room.

A private pending directory holds the read-only snapshot of `@root`. Before publishing, the store checks the kernel, initramfs, matching module index, boot configuration, filesystem table and dpkg status against SHA-256 hashes of those files in the original root. The manifest binds the checkpoint ID, subvolume ID and filesystem UUID to the files. These checks detect changes in a trusted local VM. They cannot authenticate an untrusted disk or certify a successful boot.

Recovery needs the top-level mount alone. The [restore rules](spec/recovery-restore.blastospec) require the exact disk UUID and checkpoint ID in the confirmation. The store makes and verifies a writable clone, syncs it, checks the mount set again and exchanges its name with `@root` using Linux `renameat2(RENAME_EXCHANGE)`. The displaced root stays under `@failed-…`. A failure before the exchange can leave an unused clone under that prefix. Never assume a name alone proves which root was active. A failure after the exchange requires inspection from recovery media before retrying.

## Reproduce the isolated tests

Follow the [build prerequisites](BUILD.md#host-prerequisites) and use only disposable guests. The runner creates its own fresh VM, builds a sparse 4 GiB test filesystem inside that VM and removes its temporary VM directory after the test. No host block device is attached.

```sh
scripts/check
scripts/fetch
tests/snapshot-vm amd64
tests/snapshot-vm arm64
```

On December 25, 2026, both QEMU guests passed on Debian 13 with Linux 6.12.122 and Btrfs tools 6.14. The tests copied real kernel and initramfs files, the module index and dpkg data. They intentionally removed the copied initramfs and damaged the copied fstab and dpkg status. A restore returned those files together and left newer home, log, Docker and containerd data untouched.

| Observed check | amd64 | arm64 |
| --- | --- | --- |
| Free data and unused allocated metadata before the attempt | 3,512 and 248 MiB | 3,487 and 248 MiB |
| Read-only checkpoint, writable replacement and retained old root | Passed | Passed |
| Refused excessive update estimate, cancellation, malformed ID and extra mount | Passed | Passed |
| Stopped the recovery process immediately before the name exchange and retried | Passed | Passed |
| Rejected writable checkpoint source | Passed | Passed |

A synthetic metadata reading of 63 MiB also caused refusal. A real full metadata pool, a VM power cut, a power cut during a package write and a complete boot of a restored installation need separate trials. Serial logs stay local.

## APT transaction checkpoints

The [staging helper](recovery/stage) installs a [pre-install hook](recovery/10blasto-checkpoint) in the target Btrfs system. Run it only as part of a controlled image build. An ordinary ext4 guest or live overlay is an unsupported target. The isolated tests below stage it inside a Btrfs chroot. The [installer](INSTALL.md) copies the hook only into the installed root. Its presence and a full failed upgrade followed by a reboot are separate checks.

1. Before handing a transaction to dpkg, APT passes archive paths to `blasto-checkpoint`. The hook adds each Installed-Size and rounded archive size. The [native estimator](src/transaction.blasto) rounds the total KiB up to MiB, adds 2 MiB per archive and 128 MiB for system work such as regenerating an initramfs. The [space gate](spec/recovery-checkpoint.blastospec) then applies the independent data and metadata reserves.
2. The hook validates the active root UUID and mount layout, audits package state, creates a read-only checkpoint and verifies it before returning success. A failure stops the dpkg step. Estimates cannot predict all maintainer scripts or reserve space. Keep a separate backup.
3. The local administrator can run `sudo blasto-checkpoint --estimate-mib 512` before a manual change expected to need 512 MiB. The command takes both dpkg locks without waiting. Never delete lock files. A direct dpkg call bypasses APT hooks.
4. A failed upgrade may leave dpkg in a partial state. Use offline recovery to restore the verified pre-upgrade checkpoint, check package state and review the failure before retrying. Retention is manual during development.

Run these checks on the [build host](BUILD.md#host-prerequisites) after `scripts/check` and `scripts/fetch`.

```sh
tests/apt-vm amd64
tests/apt-vm arm64
```

**December 25, 2026.** Both disposable QEMU guests ran real APT and dpkg inside separate 4 GiB Btrfs filesystems. Both refused a zero estimate and busy package locks, installed Debian hello and refused an oversized local package before its script ran. Both upgraded a data-only fixture from version 1 to version 2 with an intentionally failing post-install script. After unmounting the test system, the recovery code restored version 1 and the exact earlier dpkg status file. The audit was clean, hello still ran and a newer home file survived. The running kernel stayed outside the chroot during this test.

The separate [installed recovery drill](RESULTS.md#installed-upgrade-recovery) also passed on both CPUs. The live Core ISO restored the checkpoint from the failing APT transaction. The installed system rebooted from Btrfs, accepted its local password and matched the dpkg database hash from before the failure. See [how to reproduce the test](INSTALL.md#reproduce-the-checks).

### Low space and power loss during APT

On an unprivileged Linux build host with the [Core ISOs](BUILD.md#live-iso), exercise a fresh disposable 4 GiB QEMU disk for each architecture.

```sh
python3 tests/interrupt-update.py amd64
python3 tests/interrupt-update.py arm64
```

The guest checks the emulator, disk serial, device, capacity and Btrfs mount before reserving space. It uses `fallocate` inside the guest to take available data space below 512 MiB. A real APT upgrade must stop with the specified low-space error. The test compares the package database, installed payload and read-only subvolume list before freeing that reservation.

On retry, the harness waits for a distinct verified checkpoint. The new package script checks its payload, writes a marker, flushes the filesystem and signals the guest console. The host pauses only this VM and terminates its process during package configuration. The recovery ISO restores the pre-upgrade checkpoint. After reboot, the guest checks both the restored package and the version left in the displaced root. It checks that root through a read-only, non-executable mount and runs no files from it. The host checks the virtual disk after the interruption and again after recovery.

This deliberately interrupts a temporary VM. Never reproduce it on a machine containing personal data. A successful test does not show what happens during a physical power failure with writes still in a controller cache.

### Power loss during restore

**Wait for the restore command to report success before shutting down.** Btrfs exchanges the old and new root names together, then flushes the filesystem. Losing power between those operations can leave the original root active. After an interruption, keep both trees, check the running system and verify the checkpoint from the matching Core ISO. Retry the same restore only if the original system is still active and the checkpoint passes verification. If either state is uncertain, preserve the disk and investigate before trying another write.

Build the current [Core media](BUILD.md#live-iso). Use an ordinary account on the Linux build host. The test uses new temporary QEMU disks. Leave the original ISO and its checksum in the build directory.

```sh
python3 tests/interrupt-restore.py amd64
python3 tests/interrupt-restore.py arm64
```

The [test](tests/interrupt-restore.py) installs two disconnected guests. One holds an installed system and its first read-only checkpoint. The other runs the matching recovery code with a temporary copy of that system attached as a second virtual disk. The harness pauses and stops only this disposable controller VM at the specified boundary.

| Boundary | Expected active system after restart |
| --- | --- |
| Before exchanging the active root with its writable replacement | Original |
| Immediately after the atomic name exchange, before syncing Btrfs | Either complete tree |
| After the final filesystem sync | Restored |

A fresh controller attaches the interrupted disk read-only. The [inspection](tests/restore_interruption_guest.py) suppresses Btrfs log replay, checks the checkpoint, checks both sets of boot files and verifies that the post-checkpoint change survives in exactly one writable root. It checks the independent home data as well. The host then boots the interrupted system with no controller disk. If the old root is still active, the test signs in, retries recovery from the Core ISO and boots the restored system.

This is a VM interruption test. It leaves physical disk caches, power-loss protection and hardware write ordering unverified. Never simulate power failures on a disk containing personal data.

## Installed kernel fallback

For a blank screen, first try the [Basic graphics entry](INSTALL.md#if-the-desktop-stays-blank) at the bottom of the new Desktop menu. It uses the same kernel and initramfs as the normal default and adds `nomodeset` for this start. An older kernel is a separate choice.

Keep the ISO used for installation. New recovery media can read both the original menu and the updated Desktop format. Earlier media may reject a checkpoint that contains the new entry. A menu format error is a reason to stop and check the media version. Leave the saved configuration and checkpoint records intact.

On an installed guest with multiple kernels, press an arrow key during the four-second GRUB menu, select the previously working Linux version and press Enter. This affects one boot. Confirm the running version with `uname -r`. A kernel choice leaves the current userspace and package database in place. If the system is still broken, boot the matching Core ISO and follow [offline recovery](INSTALL.md#restore-a-checkpoint). Use media at least as new as the installed recovery tools.

Each new checkpoint covers the generated menu, the installed filesystem identifier and the kernel, initramfs and module dependency index for **every listed kernel**. Recovery verifies these files before activation. New recovery media also recognize the original fixed-kernel manifests. The FAT EFI partition still needs separate protection. The [update guide](UPDATES.md#debian-kernel-updates) describes the Debian hooks and their limits.

Use a separate fresh Core test directory for each CPU after building the [live ISO](BUILD.md#live-iso). Keep the guest offline. The older kernel is for disposable testing only.

```sh
scripts/cache-profile amd64 recovery
python3 tests/install-vm.py amd64 --kernel-recover
```

Repeat with `arm64`. The test uses a fresh 8 GiB virtual disk and passes a checked older Debian package on a read-only second device after setup. It exercises APT installation, the real GRUB menu, the running-kernel guard, a default boot, APT removal and a confirmed restore from live media. It compares the restored menu, both kernel pairs, module indexes and dpkg status with the saved checksums.

### Try an older kernel on Desktop

Use the same [recovery packages](#installed-kernel-fallback) as the Core test above. Build the standard Desktop ISO and its checksum. Install `tesseract-ocr` and `tesseract-ocr-eng` on the test host for reading the installed GRUB menu. Use a fresh output directory for each run.

```sh
python3 tests/install-vm.py amd64 --profile desktop --kernel-recover
python3 tests/install-vm.py arm64 --profile desktop --kernel-recover
```

The isolated test uses terminal setup, a new 8 GiB VirtIO disk and the matching Desktop ISO for recovery. It attaches the read-only package disk only at first sign-in. GRUB should show the current kernel first and the previous 6.12.117 kernel second. New Desktop builds also have a third entry, **Basic graphics**, for the current kernel. The test checks the versions, presses Down once and requires the same list with the highlight exactly one row lower before pressing Enter. Inside the guest it checks the running kernel, the absence of `nomodeset` on normal starts and the complete installed menu. It verifies that the next normal start uses the current kernel again.

The test removes the older package only after returning to the current kernel. It cancels one restore, confirms the next one, then checks both kernel and initramfs pairs, the menu, package status, the owner's home file and the graphical session. Keep `boot.ppm` and `selected.ppm` private if diagnosing a menu failure. This exercise requires no network access and must never use a real disk.

## Repair a missing EFI loader

A Btrfs restore cannot recreate the separate FAT boot file. Use this procedure only on a trusted, powered-off **virtual disk** created by the current installer. Back up the VM first. Detach other disks and boot the matching Core ISO. The installed disk must be offline.

```sh
blasto-install --check-efi
blasto-install --repair-efi
```

The first command inspects the disk read-only. Run the second only if the fallback file is missing. Check the disk name, identity, Btrfs UUID and EFI volume ID. Enter the exact phrase shown to proceed. An empty or different phrase cancels. Shut down, disconnect the ISO and verify that the guest starts again.

The [repair service](installer/efi.py) checks the paired partitions, the root marker, the EFI mount record, the generated GRUB menu, the files for each listed kernel and a read-only FAT consistency check. The [native decision](src/efi-action.blasto) requires a matching CPU and explicit confirmation. The system root stays read-only. The service generates a fresh loader using the live ISO, then publishes only `EFI/BOOT/BOOTX64.EFI` on amd64 or `EFI/BOOT/BOOTAA64.EFI` on arm64. It compares the saved bytes with the generated file and checks FAT again.

An existing loader is left untouched, even if it is broken. The inspection cannot establish the integrity of an existing binary or kernel. Unexpected paths, an old fixed menu, an inconsistent volume or a missing fallback directory require separate recovery. This operation cannot repartition a disk, repair damaged FAT structures, replace a firmware boot entry or enable Secure Boot.

Build the matching ISO first. Choose the command for your edition and run it in a separate [test directory](INSTALL.md#reproduce-the-checks) with no existing test disk. Substitute `arm64` for `amd64` to test the other CPU.

```sh
python3 tests/install-vm.py amd64 --efi-repair --timeout 4800
python3 tests/install-vm.py amd64 --profile desktop --gui --efi-repair --timeout 4800
```

Desktop uses the same optical image for installation and repair. Omit `--gui` to install from a terminal. The drill creates a new 8 GiB VirtIO disk, checks the ISO and its checksum before setup and between stages, then verifies both disk boots with the optical disc detached. Repair runs in a live terminal with no network adapter. Keep this drill separate from automatic checkpoint recovery.

The [guest exercise](tests/installed-efi) saves the original loader in the disposable account, then removes that one file from the test EFI partition. It requires QEMU, the tagged test disk and the expected mounts. It checks cancellation, repair, a second request that preserves the new file, and boot without the ISO. It also compares the menu, mount table and package database hashes and checks markers on the root and home subvolumes.

## Release workflow

1. Check that the root layout is supported, no package transaction is active, package state is consistent and both Btrfs data and metadata have enough space for the update and recovery. Explain any refusal. Keep the last known-good checkpoint.
2. Coordinate with APT and unattended upgrades to take a read-only checkpoint before the transaction. Record the installed kernel, package inventory and checkpoint ID. Keep emergency boot independent of the changing root.
3. Apply the verified update. Mark the new system healthy only after the expected kernel, root mount, package database and chosen console or desktop pass checks. Show which checkpoints are retained and the space they use.
4. On failure boot the recovery environment. Show the exact disk, checkpoint and exclusions. Require confirmation, create a **writable clone** of the selected checkpoint and preserve the failed root for diagnosis. Switch the boot target only after checking the clone. Preserve a recovery path through an interrupted switch.
5. Reboot into the restored system. Verify the kernel, package database, writable root, user files and mounts. Reapply outstanding security fixes after diagnosing the regression.

## Acceptance tests

Use fresh virtual disks on both architectures. Exercise a successful update, a broken boot, an interrupted package transaction, insufficient data or metadata space, cancellation and power loss during recovery. Check that a file created in the home directory after the snapshot survives rollback. Verify the previous system package versions, kernel, initramfs and matching modules return together. Test the EFI repair path separately. Record the image and evidence before marking a test as passed.

Booting an older kernel alone leaves user space and the package database unchanged. Keep that fast fallback available as a separate test.
