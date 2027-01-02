# Windows dual boot

**Unsigned development work for disposable VMs.** A partition change can cause data loss or make a system unbootable. Keep real disks detached. Take a full VM backup and check that you can restore it, including firmware state.

The Windows wizard reserves space. A dedicated Blasto ISO installs into those two new partitions and adds a menu with Windows first. Keep the matching ISO for recovery. This is a **development path for disposable VMs**. A real Windows boot, hardware support and release signing remain open.

The [ordinary VM installer](INSTALL.md) works only with a blank disk. A dual-boot ZIP contains `BlastoSetup.exe`, the matching ISO, `README.txt`, checksums and package notices. Both the wizard and the ISO are unsigned. The standalone wizard built with `scripts/windows-setup` has no ISO record and cannot create partitions.

## Build one Windows kit

On a [Linux build host](BUILD.md#host-prerequisites), install the additional tools listed under [the offline VM exercise](#reproduce-the-offline-vm-exercise). Use one command from a clean build directory.

```sh
scripts/build-iso amd64 desktop --windows-kit
```

Choose `amd64` for Intel or AMD x86-64 Windows guests. Choose `arm64` for ARM64 Windows guests. Choose `desktop` for the graphical installer or `core` for the command line. The build boots a clean Debian guest, creates dedicated installation media, runs the synthetic dual-boot test and verifies the final ZIP.

| Guest | Desktop | Core |
| --- | --- | --- |
| Intel or AMD | `blasto-desktop-amd64-windows.zip` | `blasto-core-amd64-windows.zip` |
| ARM64 | `blasto-desktop-arm64-windows.zip` | `blasto-core-arm64-windows.zip` |

Find the private ZIP under `out/windows-kits/`. Keep the printed ZIP hash separately. For a dedicated ISO already built and tested in this workspace, `scripts/windows-kit amd64 desktop` runs only the packaging checks. This command audits the guest, EFI architecture, live installer mode and kernel, embeds the exact ISO digest in the wizard and reads the Windows resource back before packaging. It reopens every archive entry and checks its hash. It does not start a VM, publish a release or contact a signing service.

Before handing off the kit, [compare the live dual-boot installer](release/INVENTORY.md#check-dedicated-dual-boot-media) with the original checkout. Use the private ISO digest and matching guest inventory. This read-only check covers the Linux installer. Keep the separate wizard pairing and disposable VM checks.

## Prepare the disposable Windows guest

1. Verify the ZIP against the original build output before using it. In PowerShell, for example, run `Get-FileHash -Algorithm SHA256 .\blasto-desktop-amd64-windows.zip`. Stop on any difference. Only use a build you trust.
2. Extract the ZIP. Keep one ISO copy accessible to the host for the VM's virtual optical drive. Copy the EXE and matching ISO together into a local folder in the test guest. Confirm the backup includes the VM disk **and** UEFI variables.
3. Right-click `BlastoSetup.exe` in the Windows guest and select **Run as administrator**. Close before confirming if anything looks wrong. An unsupported system or security policy is a reason to stop. The wizard never changes Secure Boot or BitLocker.

## Which hosts can start setup

The Windows wizard checks the computer manufacturer and model together before reading the system disk and again before each partition request. A PC can run a hypervisor for its own security features. That alone does not qualify it as a guest. The [development checks](windows/WindowsStorage.cs) recognize selected Hyper-V, VMware, Parallels, VirtualBox and QEMU guest pairs. A different version can report other values. Stop if the host is unrecognized. Never change the reported identity to get past this step.

The matching [live installer](installer/target.py) independently requires a recognized VM and a read-only virtual optical drive before disk discovery, including for recovery. Attach the ISO as a CD or DVD. USB startup remains a separate test with standard installation media.

**Keep real disks detached.** These checks can catch a mistaken launch. They cannot detect every disk passed through to a VM or prove a backup works. Earlier unsigned kits may lack these checks. Use a new matched pair and a disposable guest.

## How the wizard works

1. A paired kit consists of `BlastoSetup.exe` and one matching ISO. Check the kit source before running anything as administrator. The app compares the entire ISO against the digest embedded in the executable on every scan and just before a reservation. This detects a mixed or changed ISO. A signed release executable names the publisher. An unsigned executable cannot prove who published it. See [code signing](docs/CODE_SIGNING.md).
2. **Check disk** reads Windows and storage information. It needs 64-bit Windows 10 build 19041 or later or Windows 11, the matching amd64 or arm64 image, UEFI and a healthy GPT system disk with 512-byte logical sectors. The firmware must already allow unsigned media in this test VM. Fast Startup must be off. Use a clean, fully decrypted NTFS C: volume. Suspended BitLocker still contains encrypted data. The wizard never changes these settings.
3. Choose 16, 32, 64 or 128 GiB. The wizard considers the largest aligned gap after C: on that disk. It also leaves the final MiB out of every new reservation, including gaps that end at a recovery partition. Free space inside C: does not count. A recovery partition between two gaps stays in place.
4. If space is short, use Windows **Disk Management** in the backed-up test VM. Right-click C: and choose **Shrink Volume** only if Windows offers sufficient space. A new 32 GiB gap needs about 32,770 MB with alignment room. Leave the space **Unallocated**. Choose a smaller size or stop if necessary. Never delete the EFI, reserved, Windows or recovery partitions. Check the disk again after any change.
5. Review the disk, starting location and sizes. Confirm the backup and the unsigned build. Type the exact `RESERVE` phrase displayed for this layout. **Reserve space** creates a 128 MiB boot partition and a system partition in the remainder. Neither receives a Windows drive letter. The wizard never shrinks C:, formats an existing partition, edits BCD, changes firmware or restarts Windows.
6. Copy the installation code. Reopening the same kit against the same layout retrieves it without creating anything. The code identifies a specific reservation. It grants no access and is not a password. Shut Windows down fully. Attach the matching ISO as the VM's optical disc and select it once from the firmware boot menu.

### What you should see

These [wizard screens](tests/windows/ScreenTest.cs) use simulated disks and Mono. They show a 32 GiB selection. The location, confirmation phrase and installation code depend on the disk.

| Screen | What to check in your test VM |
| --- | --- |
| [24 GiB available](evidence/windows/shrink.png) | The largest gap holds 24,576 MiB. Choose a smaller size or stop. Free space inside C: does not count. |
| [One sector short](evidence/windows/one-sector-short.png) | A 32 GiB reservation needs 32,768 MiB together. Even 512 bytes short leaves only 32,767 whole MiB. The wizard hides the confirmation controls. |
| [Ready for review](evidence/windows/reserve.png) | Confirm the disk and starting location. The 128 MiB boot partition and 32,640 MiB system partition fit inside the 32 GiB reservation. Type only the phrase from your own wizard. |
| [Two partitions found](evidence/windows/code.png) | Copy the code from your VM. Leave both partitions unformatted in Windows. Shut down fully and start the matching ISO. |

**Stop if the layout differs from the plan.** Keep the verified backup until both operating systems start independently. The code identifies the layout. It is not a password.

## Install from the matching ISO

Use one fixed GPT test disk. The supported layout needs an EFI system partition and Microsoft Reserved partition before C: and allows up to two recovery partitions. Extra data partitions, multiple Windows installations, 4K logical sectors and legacy BIOS need separate qualification.

The live installer compares the NTFS length with the Windows partition and checks the backup boot sector at the end of that partition. If the two records disagree or the size is wrong, stop. Start Windows through its original firmware entry and check the resize and your backup. Never edit the boot sectors or force a smaller partition to pass this test.

In the disposable VM, run `blasto-guest` first. On the dedicated dual-boot ISO, `[windows]` means the VM check saw partitions and suggests comparing the preview with the Windows wizard. It cannot tell which partitions belong to Windows or whether the reservation is valid. If the disk appears empty, stop and check which virtual disk is attached. Never create another disk or delete partitions to pass this check.

1. In Desktop, open **Install alongside Windows**. In Core, run `blasto-install --preview` to inspect the plan and `blasto-install` to start. No network is required for base installation. Check the disk, start, size and partition names against the reservation. A Linux name such as `/dev/vda5` is an example.
2. Skip the optional apps for offline setup. Set a password for the local administrator. Automatic login is unavailable in this mode.
3. Enter the displayed `INSTALL` phrase, a space, then the four groups from the Windows wizard. Cancel before submitting to leave the disk and firmware unchanged. The installer checks both GPT copies, both NTFS boot sectors, the Windows EFI path, the boot order, the processor and the code again. It reads every byte of both new partitions before formatting either. This can take several minutes. [Progress](RESULTS.md#progress-before-the-first-disk-write) is shown separately for the Blasto boot and system partitions. A completed scan still leaves formatting, installation and startup checks to run.
4. Wait for a [checkpoint ID and successful boot registration](evidence/windows/dual-complete.png). Eject the ISO and restart. The menu starts **Windows Boot Manager** after ten seconds. Choose **Blasto OS** to sign in with the new password. The original Windows firmware option remains available.

![Unsigned warning and partition review in the amd64 QEMU Desktop guest](evidence/windows/dual-review.png)

![Dual-boot confirmation waiting for the Windows code in the same guest](evidence/windows/dual-confirm.png)

### What changes

- The Linux stage never writes a partition table. It uses bounded mappings for the new FAT32 boot partition and Btrfs system partition. The Windows EFI filesystem is opened read-only. Setup does not install a fallback loader in the Windows partition or change BCD.
- Debian's cloud-image initramfs normally tries to grow a root partition. Dual boot installs `/etc/growroot-disabled` before the initial snapshot and verifies the marker before restoring a snapshot. Keep this file in place.
- After the first read-only checkpoint and the new loader are durable, setup creates one firmware entry and places it before the existing boot order. The confirmation covers every option in the original boot order and the proposed new number. Before changing the order, setup checks the original entries and the new chooser again. It reads them back after changing the order. A firmware or power failure can still leave an incomplete change. Some firmware may not recognize a FAT volume with a custom partition type.

**A new partition can contain old bytes.** Windows shrinking a volume does not guarantee zero-filled space. Blasto stops if a single nonzero byte remains in either reservation, including old filesystem data and partial installations. Do not erase the area or force a retry. Revert the test VM to a verified backup. This restriction can rule out an otherwise valid Windows shrink.

## If anything stops

Close the wizard before confirming to cancel without writes. Once creation starts, keep the VM powered. A provider error or interruption can leave one or both reservations. The wizard does not automatically remove them or retry a partial layout. Keep them unchanged, refuse format prompts and restore the test VM backup if uncertain. A Blasto Btrfs checkpoint cannot restore the GPT, Windows files or firmware.

If setup reports a firmware change, stop. The new entry can exist even when setup leaves the boot order alone. Firmware updates happen in separate writes. If the final check fails, inspect the boot order before restarting. Setup never tries to undo another writer’s changes.

If the menu fails, use the VM's one-time boot picker to start the original **Windows Boot Manager**. For a damaged Blasto root with the boot partition still intact, start the dedicated ISO and run `blasto-install --checkpoints`, then `blasto-install --restore ID` using a verified ID. Review the UUID and ID before confirming. The previous root is retained and home files stay separate. This media refuses the whole-disk EFI repair command.

## Developer checks

Install the [build prerequisites](BUILD.md). `scripts/windows-setup` creates the unpaired Windows executable and the offline planner test program in `out/windows/`. On Windows, `scripts/windows-setup.ps1` builds `BlastoSetup.exe` with the Microsoft compiler. Local and CI builds stay unsigned. The [release workflow](docs/CODE_SIGNING.md) signs `BlastoSetup.exe` with Azure Artifact Signing. The GUI uses .NET Framework Windows Forms and the built-in [Windows Storage provider](https://learn.microsoft.com/en-us/windows-hardware/drivers/storage/createpartition-msft-disk). No third-party disk driver is required.

- `scripts/check` exercises [the Windows planner](spec/windows-setup.blastospec) under Mono with in-memory storage for each kit architecture. The screenshot uses that same fixture.
- [Windows CI](tests/windows/test.ps1) builds with the Microsoft compiler. It tests two fresh 96 GiB VHDX files in sequence. Each contains a 91 GiB NTFS test volume and a recovery partition. The first starts NTFS at 1 GiB. The second moves NTFS and recovery forward by 1 MiB so the last NTFS sector and the start of the new boot partition share a VHDX block. Setup must refuse a 32 GiB request. The test harness models the owner's separate Disk Management step by shrinking this **temporary volume** to 57 GiB. Only then may the wizard's Storage provider reserve the pair. A marker file, NTFS health, existing partition records and the Windows installation code are checked.
- The test binary accepts only a non-system file-backed virtual disk matching its generated ID and size. The [read-only test adapter](tests/windows/InspectVhdx.py) opens the detached VHDX as a file. It passes the real GPT and NTFS metadata through the live installer's parser. For each reservation it checks the backing data for nonzero bytes. The job reports actual bytes read, explicit zero blocks and unallocated space separately. For the shared block, the reader checks the NTFS backup boot sector against the primary and scans the reserved part of the block for stale bytes. Unsupported block states fail the test.
- This file check cannot establish how unallocated space reads on a physical device or whether another volume will leave old data after a shrink. The live ISO must still read every byte of both partitions. The test cannot establish Windows startup.
- [The live tests](spec/windows-live.blastospec) compare the actual Windows planner with Linux inspection of a synthetic disk. [The native policy](src/windows-action.blasto) checks whether the installer may inspect, format or add a boot choice.

The separate [Core reservation test](docs/VM-TRIALS.md#read-windows-reservations-in-installed-core) checks how installed Linux reads every byte of both new partitions on disposable copies of these Windows fixtures. It does not verify Windows startup or authorize changes on a PC.

At [`948985e`](https://github.com/blastoinc/os/commit/948985e3fcc9602f27d6a67d4baab2568470689f), the [x86-64 Windows job](https://github.com/blastoinc/os/actions/runs/52749960489/job/163264177758) and [Windows 11 ARM64 job](https://github.com/blastoinc/os/actions/runs/52749960489/job/163264177609) each checked four boundary cases in memory. Each also shrank the NTFS test volume on two disposable VHDX disks and verified the marker after creating both partitions. These checks do not establish that Windows can start after a dual-boot installation.

### Test the wizard on Windows 11 ARM64

In the [manual workflow](.github/workflows/ci.yml), select a reviewed branch other than `main`, choose `arm64` and keep `simulate`. This runs the Windows 11 ARM64 test, the Windows Server 2022 x86-64 test and the Linux tool checks without starting a guest. The Windows 11 job also runs for that selection on `main`, where separate guest steps may run. The jobs make no kit available for download.

The Windows tests use the wizard's native machine query. They stop before creating a VHDX if the machine type differs from the expected CPU or the test process is emulated. The ARM64 job also checks that the Windows client build is at least 22000. The media pairing, partition plan and Windows code all use that CPU. After detachment the Linux reader must reproduce the code for the same architecture and produce a different one for the other CPU.

A pass demonstrates reservation and handoff on two temporary data disks with different NTFS offsets. It leaves Windows startup, a real C: resize, the two boot choices and recovery after interruption open.

### Reproduce the offline VM exercise

For a slow Desktop guest, set the maximum seconds per boot with `--timeout`. The host keeps that limit throughout the boot. The GUI test tracks the boot and system scans separately. It stops after 2,850 seconds without a new high percentage on the visible scan. Once the system meter appears, earlier boot readings cannot extend the wait.

The image copy has no percentage. Its first visible spinner and matching copy message allow up to 5,700 seconds for completion. Repeated messages cannot restart the clock. The test still requires the completion screen, host acknowledgment and the original Windows boot entry.

Build the [ordinary guest disk and live tools](BUILD.md#live-iso) for the selected CPU and profile. Install `ntfs-3g` and `python3-virt-firmware` on the Debian 13 build host. Set up a temporary directory on a filesystem with sparse-file support. This example uses Core on amd64. Use `arm64` for ARM or `desktop` to run the GTK path.

```sh
scripts/check
scripts/cache-boot
scripts/cache-boot --windows-test
scripts/iso amd64 core --windows
tests/windows-vm amd64 core
tests/windows-vm amd64 core --interrupt
tests/windows-vm amd64 core --ntfs-error stale
tests/windows-vm amd64 core --ntfs-error missing

# For the graphical interruption test, build the matching Desktop guest first.
scripts/iso amd64 desktop --windows
tests/windows-vm amd64 desktop --timeout 7200
tests/windows-vm amd64 desktop --interrupt
```

The ISO is written under `out/dual-core-amd64/`. The test generates its own sparse 256 GiB disk, NTFS volume, recovery marker, firmware variables and a Windows-path **stand-in** from Debian’s GNU EFI package. No real Windows software is present. The test starts without networking, checks the write map after each boot and discards the VM. The test program stays on the synthetic disk and never enters the ISO.

Each `--ntfs-error` run starts from a fresh test disk. `stale` makes both NTFS records describe a volume 34 GiB too large. `missing` clears the backup. Both the preview and the terminal installer must stop for the correct reason. The test checks guest write counters, the empty overlay, the backing image digest and the original Windows firmware entry. It does not interrupt a real Windows resize.

### Interrupt setup on a virtual disk

Use `--interrupt` only with the disposable fixture above. On Desktop, the test uses the graphical installer for the power cut and the terminal installer to verify refusals. Core uses the terminal throughout. Each run has five starts.

1. Try setup with a nonzero sector in the reservation. Require refusal without writing to the test disk.
2. Switch to a clean reservation. Wait for Debian copying to begin, observe at least 4 MiB of additional writes to the target, pause the VM and quit QEMU. Reject a stop after the next setup stage. Check that every changed disk cluster is inside the reservation.
3. Keep the interrupted disk read-only. Boot the original EFI entry with a fresh writable layer on top. Require an empty write map in that layer.
4. Retry setup. Require refusal on the partially written reservation with no additional writes.
5. Start the original EFI entry again. Check the default boot choice, saved entry and backing files for changes. Check the original ISO again.

A clean result shows that the firmware stand-in still ran. It cannot establish that Windows, its recovery tools or disk encryption would work. Closing QEMU also cannot reproduce a physical drive losing power.

Before claiming Windows support, record an actual Windows installation, both boot choices, cancellation, interruption and recovery on each target. See [the outstanding test](PLAN.md).

## Handoff format

The protective MBR must have one inactive type `0xEE` entry starting at sector 1. Windows can write `0xFFFFFFFF` in the sector count even on small disks. The live installer accepts this value or the exact count after sector zero. It rejects other counts and extra entries. Both GPT copies must still agree and pass their checksums. Only the GPT records and measured device size define the partition boundaries.

The supported NTFS layout has 512-byte logical sectors and reserves its final sector for a copy of the first. The live installer checks the complete 64-bit sector count at offset 40 against the GPT length minus one sector. It reads the backup at the GPT boundary and requires identical bytes. The Linux confirmation covers the verified records, so a matching pair that changes also invalidates the preview. This check does not replace a Windows filesystem health check.

The type GUIDs are `d8225ec9-1512-4826-9104-05a9376faf34` for Blasto boot files and `622e59a7-8331-4eea-97a4-c3cdb76e9bf5` for the system. Both must be new, adjacent and aligned to 1 MiB. The code covers the disk and **every** partition, sorted by byte offset. Windows and Linux exchange no file on C:.

Use `blasto-dual-v1|cpu|disk-guid|disk-bytes|type:guid:start:size|...` as ASCII without a final newline, lower-case hyphenated GUIDs and unsigned decimal byte counts. Format the first 16 hexadecimal digits of SHA-256 as four groups of four uppercase characters separated by hyphens. Validate all geometry and ownership independently of the code.
