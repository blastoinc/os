# Btrfs system recovery

**Release requirement, pending implementation and verification.** Blasto OS will keep a read-only Btrfs snapshot before a system update. The first implementation targets a single virtual disk with UEFI on amd64 and arm64. This choice keeps the ordinary APT workflow and uses copy-on-write storage for changed blocks. A fixed pair of full A/B system images would require separate update and capacity planning.

## Disk layout

| Location | Planned scope | Why |
| --- | --- | --- |
| Btrfs `@root` mounted at `/` | System files, `/etc`, `/boot` including kernels and initramfs, `/var/lib/dpkg` and APT state | Kernel, modules, libraries, configuration and package records must move together. |
| Separate Btrfs subvolumes | `/home`, `/var/log`, `/var/lib/docker` and `/var/lib/containerd` | Preserve user files, diagnostic history and container data across a system rollback. |
| Btrfs `@snapshots` | Read-only checkpoints and records of their boot tests | Keep the recovery source outside the tree being replaced. |
| FAT EFI system partition mounted at `/boot/efi` | UEFI boot files | Firmware must read it directly. A root snapshot cannot restore it. Keep tested recovery media and a separate EFI repair procedure. |

Nested subvolumes are excluded from a Btrfs snapshot. Remount them explicitly after recovery. Track applications that change persistent data formats. Restoring older software can leave it unable to read newer data. Keep separate, tested backups for important data and for device failure.

## Update and recovery flow

1. Check that the root layout is supported, no package transaction is active, package state is consistent and both Btrfs data and metadata have enough space for the update and recovery. Explain any refusal. Keep the last known-good checkpoint.
2. Coordinate with APT and unattended upgrades to take a read-only checkpoint before the transaction. Record the installed kernel, package inventory and checkpoint ID. Keep emergency boot independent of the changing root.
3. Apply the verified update. Mark the new system healthy only after the expected kernel, root mount, package database and chosen console or desktop pass checks. Show which checkpoints are retained and the space they use.
4. On failure boot the recovery environment. Show the exact disk, checkpoint and exclusions. Require confirmation, create a **writable clone** of the selected checkpoint and preserve the failed root for diagnosis. Switch the boot target only after checking the clone. Preserve a recovery path through an interrupted switch.
5. Reboot into the restored system. Verify the kernel, package database, writable root, user files and mounts. Reapply outstanding security fixes after diagnosing the regression.

## Acceptance tests

Use fresh virtual disks on both architectures. Exercise a successful update, a broken boot, an interrupted package transaction, insufficient data or metadata space, cancellation and power loss during recovery. Check that a file created in the home directory after the snapshot survives rollback. Verify the previous system package versions, kernel, initramfs and matching modules return together. Test the EFI repair path separately. Record the image and evidence before marking a test as passed.

Booting an older kernel alone leaves user space and the package database unchanged. Keep that fast fallback available as a separate test.
