# Windows dual boot

**Unsigned development work for disposable VMs.** A partition change can cause data loss or make a system unbootable. Keep real disks detached. Take a full VM backup and check that you can restore it, including firmware state.

The Windows wizard prepares space for Blasto OS. This first stage has no installable kit yet. Its standalone build has no embedded ISO record and cannot create partitions. The [blank VM installer](INSTALL.md) continues to refuse a partitioned disk. Do not try to use a standard preview ZIP for dual boot.

![Space review using a simulated Windows disk under Mono](evidence/windows/reserve.png)

## How the wizard works

1. A paired kit consists of `BlastoSetup.exe` and one matching ISO. Check the kit source before running anything as administrator. The app compares the entire ISO against the digest embedded in the executable on every scan and just before a reservation. This detects a mixed or changed ISO. A signed release executable names the publisher. An unsigned executable cannot prove who published it. See [code signing](docs/CODE_SIGNING.md).
2. **Check disk** reads Windows and storage information. It needs 64-bit Windows 10 build 19041 or later or Windows 11, the matching amd64 or arm64 image, UEFI and a healthy GPT system disk with 512-byte logical sectors. The firmware must already allow unsigned media in this test VM. Fast Startup must be off. Use a clean, fully decrypted NTFS C: volume. Suspended BitLocker still contains encrypted data. The wizard never changes these settings.
3. Choose 16, 32, 64 or 128 GiB. The wizard considers the largest aligned gap after C: on that disk. Free space inside C: does not count. A recovery partition between two gaps stays in place.
4. If space is short, use Windows **Disk Management** in the backed-up test VM. Right-click C: and choose **Shrink Volume** only if Windows offers sufficient space. A new 32 GiB gap needs about 32,770 MB with alignment room. Leave the space **Unallocated**. Choose a smaller size or stop if necessary. Never delete the EFI, reserved, Windows or recovery partitions. Check the disk again after any change.
5. Review the disk, starting location and sizes. Confirm the backup and the unsigned build. Type the exact `RESERVE` phrase displayed for this layout. **Reserve space** creates a 128 MiB boot partition and a system partition in the remainder. Neither receives a Windows drive letter. The wizard never shrinks C:, formats an existing partition, edits BCD, changes firmware or restarts Windows.
6. Copy the installation code. Reopening the same kit against the same layout retrieves it without creating anything. The code identifies a specific reservation. It grants no access and is not a password. A separate live installation and boot test are required.

## If anything stops

Close the wizard before confirming to cancel without writes. Once creation starts, keep the VM powered. A provider error or interruption can leave one or both reservations. The wizard does not automatically remove them or retry a partial layout. Keep them unchanged, refuse format prompts and restore the test VM backup if uncertain. A Blasto Btrfs checkpoint cannot restore the GPT, Windows files or firmware.

## Developer checks

Install the [build prerequisites](BUILD.md). `scripts/windows-setup` creates the unpaired Windows executable and the offline planner test program in `out/windows/`. On Windows, `scripts/windows-setup.ps1` builds `BlastoSetup.exe` with the Microsoft compiler. Local and CI builds stay unsigned. The [release workflow](docs/CODE_SIGNING.md) signs `BlastoSetup.exe` with Azure Artifact Signing. The GUI uses .NET Framework Windows Forms and the built-in [Windows Storage provider](https://learn.microsoft.com/en-us/windows-hardware/drivers/storage/createpartition-msft-disk). No third-party disk driver is required.

- `scripts/check` exercises [the Windows planner](spec/windows-setup.blastospec) under Mono with in-memory storage for each kit architecture. The screenshot uses that same fixture.
- [Windows CI](tests/windows/test.ps1) builds with the Microsoft compiler. It attaches a newly created temporary VHDX, creates synthetic partition entries, and uses the same Storage provider calls to reserve and re-read both new partitions. The test binary can select only a non-system file-backed virtual disk matching its generated ID and size.
- Neither test starts Windows from the new disk. Record a full Windows installation, both boot choices, cancellation, interruption and recovery on each target before claiming support.

## Handoff format

The type GUIDs are `d8225ec9-1512-4826-9104-05a9376faf34` for Blasto boot files and `622e59a7-8331-4eea-97a4-c3cdb76e9bf5` for the system. Both must be new, adjacent and aligned to 1 MiB. The code covers the disk and **every** partition, sorted by byte offset. Windows and Linux exchange no file on C:.

Use `blasto-dual-v1|cpu|disk-guid|disk-bytes|type:guid:start:size|...` as ASCII without a final newline, lower-case hyphenated GUIDs and unsigned decimal byte counts. Format the first 16 hexadecimal digits of SHA-256 as four groups of four uppercase characters separated by hyphens. Validate all geometry and ownership independently of the code.
