# Install Blasto OS in a disposable VM

Use the [live ISO](BUILD.md#live-iso) for your guest CPU. Choose Desktop to use a mouse or keyboard, or Core for the console. Both include the same terminal installer and offline recovery. A live session is temporary. Setup starts only when you open it.

**Development preview.** Use a private, isolated VM and one new virtual disk. Keep host disks, shared folders and personal data detached. The live session signs in automatically. An installed system asks for a local administrator password by default. Standard media leave the disk unencrypted. Special builds can [encrypt the home folder](#optional-encrypted-home). Secure Boot remains unqualified. [Host qualification](DOWNLOADS.md) is pending. On new installations, the EFI loader reads the [kernel menu](UPDATES.md#debian-kernel-updates) from the active Btrfs root. The newest complete kernel in that menu is the default. Keep the recovery ISO and a separate backup.

![Reviewing a blank virtual disk on Debian ARM64 in QEMU](evidence/arm64/installer.png)

Use the [dual-boot development guide](WINDOWS.md) for a Windows VM on the same disk. That path requires a matching Windows wizard and dedicated ISO. The whole-disk installer below refuses a partitioned disk.

## Prepare a virtual machine

**For your first private test**, choose Desktop in one disposable VM. Use UEFI, two virtual CPUs, 4 GiB of RAM and one blank 24 GiB virtual disk with 512-byte logical sectors. Choose arm64 for Apple silicon or amd64 for Intel and AMD. Start offline, with host disk access and shared folders off. Leave host security settings unchanged. Keep the [standard Desktop ISO](RESULTS.md#one-desktop-iso-for-setup-and-recovery) for offline checkpoint recovery.

Follow the four steps below. Set a new local owner password and skip optional products on the first install. Review Docker, encrypted home and product selection separately. Docker and encrypted home are choices on special installation media.

1. On a Linux build host, follow the [prerequisites](BUILD.md#host-prerequisites) and run `scripts/build-iso arm64 desktop` for Apple silicon guests or `scripts/build-iso amd64 desktop` for Intel and AMD guests. Only build a second Core ISO if you plan to run the two-ISO recovery test. Keep these files private.
2. Create a 64-bit UEFI VM with two virtual CPUs and at least 2.5 GiB RAM for the test. Attach the matching ISO as a read-only optical drive. For a separate QEMU test, use [read-only USB media](#test-installation-from-virtual-usb). Start offline.
3. Attach one empty virtual disk with 512-byte logical sectors. Core needs 4 GiB or more and Desktop needs 8 GiB or more. Use 16 GiB for update experiments. The safety limit for this preview is 128 GiB. On QEMU, use the [test runner](tests/install-vm.py). It supplies the required serial `BLASTO-TARGET` for the default VirtIO block device or sets up a [supported test controller](#test-a-storage-controller).
4. Boot from the optical drive. If no eligible disk appears, check the firmware, controller, model and existing partitions. Never attach a physical drive or change a real disk's identity to make it pass.

For an ARM64 VM, try an NVMe disk first. The [current ARM64 test kernel](RESULTS.md#guest-storage-controllers) lacks the VMware PVSCSI driver.

If you use VMware, start with a new, empty virtual disk. In the updated standard installer, Linux can omit the disk vendor for a direct NVMe namespace. In this case VM Check and the installer both require the exact model `VMware Virtual NVMe Disk` and a local VMware NVMe controller (`15ad:07f0`) with the NVMe driver bound. The installer also checks the model from `lsblk` and runs its usual safety checks. This path is still awaiting a [VMware host test](docs/VM-TRIALS.md). It does not apply to Windows dual boot or to the original 0.6.4-1 images.

Virtual controller checks for Parallels, VMware, Hyper-V and VirtualBox are preliminary. A recognized model does not establish host compatibility. Record unrecognized models for testing with the platform owner.

### Power settings during sign-in

On a recognized VM without a battery, power supply or lid, Desktop uses [session defaults](desktop/vm-power.conf) to keep LXQt power notices from covering the installer or app guide. Idle monitoring stays on. The [login check](desktop/vm-power) runs on the current machine, so a laptop or a VM with a power device keeps normal detection. Your own LXQt settings have priority. These defaults do not change the host or turn off other notifications.

### Inspect a VM before setup

In the live session, open **Blasto VM Check** in LXQt or run the following command in a terminal. It needs no administrator access.

```sh
blasto-guest
```

On a current Desktop ISO, **Blasto VM Check** opens a window. You can also start it with `blasto-guest --gui`. **Refresh** reads the hardware again and discards the old report even if the new check fails. **Copy report** copies the seven lines from the terminal view. Review them first, especially with a shared VM clipboard. Paste while the window is open. Nothing is copied automatically. Press Escape or choose **Close** to leave. Older media may open the same report in a terminal.

Check the guest CPU, hypervisor type, UEFI boot, live media, disk capacity, logical sector size, storage driver and detected network and display drivers. The report reads mount and kernel device information. On Parallels, VMware, Hyper-V and VirtualBox it compares the disk attributes Linux exposes with the installer's model rules. The report omits the raw model and vendor strings. It never opens a disk, checks a password or contacts a service. It omits serial numbers, disk identifiers, network addresses and host names. It is available only on the live ISO.

If you see **Live session only** on standard media, Linux did not detect a VM. Leave your disks alone. Use `blasto-hw` in the live terminal to check Wi-Fi. VM Check can show selected graphics and network drivers bound to PCI, USB or SDIO devices. For example, `Network | igc, iwlwifi` means Linux identified both drivers. For wireless adapters, compare the [driver label and module name](docs/WIFI-FIRMWARE.md#read-the-live-network-line). Test the wired link and Wi-Fi separately. A driver label alone cannot establish that the device works. The standard installer refuses physical disks.

`Graphics | virtio_gpu` means Linux reports the display driver directly or through a single VirtIO device bound below the graphics card’s PCI transport. Still check the display, keyboard, pointer and resizing in the actual VM. An `unknown` result leaves the driver unconfirmed.

If the report shows `Graphics | efi-framebuffer`, Linux found the primary firmware display without a DRM card. Expect a fixed screen size. This line describes the kernel driver. Confirm that the Desktop is visible and that you can use the pointer and keyboard. Use the VM’s normal graphics adapter for resizing.

On the dedicated [Windows dual-boot ISO](WINDOWS.md), the report looks for an existing partitioned disk in your test VM. If it suggests comparing the preview with the Windows wizard, check the start and size of both reserved partitions. The report cannot confirm the reservation. If you see no partitions, stop and check the VM disk attachment.

The table below applies to **standard media for a fresh installation**.

| Observation | What to check |
| --- | --- |
| No disk | Shut down and check that a controller and a new virtual disk are connected. Try NVMe for ARM64 if available. |
| PVSCSI controller without a driver | Shut down the VM. Try a fresh VM with a new blank NVMe disk and run VM Check again. The message means Linux saw the VMware PVSCSI controller without a driver attached and found no target disk. It cannot tell which disk is connected to the controller. The [ARM64 test kernel](RESULTS.md#guest-storage-controllers) lacks this driver. |
| Multiple disks or removable storage | Shut down, detach extra disks and boot from the read-only virtual optical drive. |
| 4,096-byte logical sectors | Use another blank VM disk with 512-byte logical sectors. A disk with 4,096-byte physical sectors may still have 512-byte logical sectors. |
| Partitions found | Keep the disk intact. For a fresh installation use a new disk. See [recovery](#restore-a-checkpoint) for an existing Blasto system. |
| Model unconfirmed | Check the virtual disk type. For VMware NVMe with no disk vendor field, updated setup checks the exact model and the PCI controller. A missing or conflicting observation can still stop setup. Use `blasto-install --preview` for the final read-only check. If it refuses the disk, stop. Never change a disk label or attach a physical disk to pass setup. |
| No partitions seen | Run `blasto-install --preview`. The installer independently checks the exact model, target identity, eligibility and confirmation. An unpartitioned disk can still contain data. In the [final-byte test](RESULTS.md#cancellations-and-disks-the-installer-refused), the full check stopped setup even though the preview found no partitions. |
| Missing or unknown driver | Check the VM device type. A driver name alone does not establish working graphics, networking or firmware startup. |

For a [host qualification](docs/VM-TRIALS.md) report, include the guest check, VM product and version, host OS version, guest CPU, ISO checksum and actual test results. Review what you share. Keep installation prompts and serial logs private.

## Use graphical or terminal setup

If the graphical session fails to start on an automatic login, the live session pauses. When you can see the console, press **Enter** for one more attempt. After a successful start, check `~/desktop.log` for the earlier error. Keep the log private. An installed system with password login ends a failed session and asks you to sign in again.

If the display is frozen, a retry prompt may be invisible. Shut down the VM before changing its virtual display adapter. If the boot menu offers **Basic graphics**, try it for one boot.

To change the resolution inside the VM, open **Monitor** from the LXQt menu or run `lxqt-config-monitor` from a terminal in the desktop session. Choose a mode listed for your screen. Give the desktop time to redraw before starting setup. If dragging the VM window leaves the guest at its original size, check the guest resolution separately. We [tested changes inside LXQt](RESULTS.md#changing-resolution-in-lxqt) on both QEMU targets.

The graphical installer adjusts to the space available in the VM. At 800 × 600 it uses a smaller sidebar. On narrower displays it drops the artwork. Use Tab and Shift+Tab to move between controls. Use the arrow keys to change a product selection. If the text needs more room, scroll through the details before continuing. The action buttons stay at the bottom of the window.

![Compact installer with sample product selections on a simulated 800 × 600 desktop](evidence/amd64/compact-products.png)

In LXQt open **Install Blasto OS** from System Tools or run `blasto-installer` in QTerminal. Review the disk name, model, capacity and partitions. Select **Cancel** to leave the disk alone.

On either edition, run the following in the live session to review the disk, then start the interactive installer.

```sh
blasto-install --preview
blasto-install
```

On Desktop, the next page offers [optional Blasto products](APPS.md). Every item starts on **Skip**. The base OS and menu links work without a product download or an account. A shortcut opens a product page only when you choose it after login. No edition carries product installers.

**UNSIGNED DEVELOPMENT BUILD** means these optional packages have no authenticated publisher. Use only a disposable VM without personal data or real credentials. Select **Back** to skip products or check the risk acknowledgment and choose **Allow unsigned build** for [development testing](APPS.md#unsigned-development-only). The CLI requires `DEV` before the disk phrase. Press Enter to cancel.

On a [build with approved downloads](APPS.md#choose-products-in-setup), choose desktop apps individually. Selecting an app requires **Blasto Core** and a password-protected local owner. Review the service list before confirming the disk. After reboot, open **Finish Blasto setup** or run `blasto-products`. Approving the full service stack is a separate choice. Press Enter at that prompt to stop. No desktop app installs until service setup succeeds.

To add links to the Vibe and Command Center pages from the terminal, preview the choices first. Omit all options to skip.

```sh
blasto-install --preview --link vibe --link command-center
blasto-install --link vibe --link command-center
```

### Optional Docker Engine

![Docker starts unchecked in the graphical installer test on developer media](evidence/amd64/optional-docker.png)

On [developer media](CONTAINERS.md#choose-docker-in-setup) the first page offers **Install Docker Engine, Compose and Buildx**. Leave it unchecked to keep the system small. This choice is independent of Blasto apps and product links. If you skip the Blasto apps step, the installer still reviews your Docker choice. Go back to the virtual disk page to change it.

```sh
blasto-install --preview --docker
blasto-install --docker
```

Docker needs a local owner password. Setup verifies the packages, dependencies and storage before writing. The system service starts at boot. Use `blasto-docker` for a local status report and `sudo docker version` to check the daemon. The owner stays out of the privileged docker group.

### Optional encrypted home

On a [storage-enabled ISO](BUILD.md#build-with-encrypted-home), select **Encrypt my home folder with LUKS2** when reviewing a new 12–128 GiB virtual disk. The option starts off. It requires a local administrator and a separate unlock passphrase. The system reserves two thirds of the disk in whole MiB for Btrfs. After EFI and partition overhead, the remaining space holds the encrypted home filesystem. A 12 GiB test disk gives the system 8 GiB and home just under 4 GiB before filesystem overhead.

![Simulated disk review with encrypted home selected and Docker left off](evidence/amd64/encrypted-home.png)

**Only files stored under `/home` are encrypted at rest.** System files, account records, EFI, logs, Docker data and any copies outside that filesystem remain unencrypted. An untrusted host or modified boot files can compromise the guest. Keep separate backups and use disposable VMs without personal data for these tests.

In the live terminal, run the following commands to review the layout and then request it.

```sh
blasto-install --preview --encrypt-home
blasto-install --encrypt-home
```

The confirmation phrase now ends in `HOME`. Choose a separate passphrase of 15–128 printable US keyboard characters with no leading or trailing spaces. Use both hidden unlock fields. An empty first entry in the terminal cancels setup. Neither the login password nor a Blasto account can unlock this volume. **There is no recovery key in this preview. Losing the passphrase can mean losing all home files.**

After ejecting the ISO, unlock the volume at startup and then sign in as `blasto` using your login password. Use `findmnt /home` to check the separate Btrfs mount and `df -h /home` to check its free space. The system disk budget covers the root filesystem and EFI. A [system rollback](RECOVERY.md#encrypted-home-and-rollback) leaves the home volume locked until the next installed boot.

### Local sign-in

![Local sign-in in the amd64 QEMU graphical installer, before entering a password](evidence/amd64/local-login.png)

The installed username is `blasto`. Choose a local password for sign-in and `sudo`. Use 15 to 128 printable characters within 255 UTF-8 bytes. Spaces are allowed. Choose a password you can enter with the guest's keyboard layout. No online account is involved.

After ejecting the ISO and booting the installed disk, enter `blasto` at the text login prompt, then your password. The password stays hidden while you type. On Desktop, signing in at the VM display starts LXQt. A serial console opens a shell. Use `sudo` and your local password for system updates.

On Desktop, complete **Local sign-in** after optional products. Review your choices and type the disk phrase. In the terminal, type the disk phrase and then enter the password twice at the hidden prompts. An empty first password cancels installation. Never put passwords on the command line.

For a disposable VM, **Use automatic login for a disposable VM** or `blasto-install --preview-account` keeps the password locked and leaves the account without administrator rights. Anyone at the console can use the session and read the account's files. Keep personal data off these machines.

### Confirm and install

The [native policy](src/install-action.blasto) and privileged live service are shared by both interfaces. The installer accepts no device path from the user. It checks the read-only live mounts, virtual machine, disk identity, size, sector size and state. Enter the exact displayed confirmation phrase to continue. An empty answer cancels. The service then opens the disk exclusively and checks every byte. Any data or incomplete read stops the operation. This scan can take several minutes. Both installers show [what percentage of the disk has been checked](RESULTS.md#progress-before-the-first-disk-write). At 100% the read check is complete. Wait for setup to finish copying the system and installing the bootloader before restarting.

Setup keeps the verified disk open exclusively through unmount and flush. Partitioning and formatting use a temporary Linux loop device backed by that open handle. The installer checks the kernel disk sequence, device number and capacity and stops on a detected change. Never swap a disk during setup. Recovery uses the same binding and checks the filesystem UUID before mounting.

**After confirmation, keep the VM running.** Setup writes a GPT, a 128 MiB FAT EFI partition and a Btrfs system partition. Selecting encrypted home also creates a third partition for LUKS2. It copies the read-only base, sets up the [subvolumes](RECOVERY.md#disk-layout), prepares the boot menu and verifies a read-only checkpoint. Setup checks the installed boot files against the checkpoint and flushes the Btrfs filesystem before putting the UEFI loader on the EFI partition. If interrupted, preserve the failed disk for inspection and attach a different new disk for another attempt.

Shut down, detach the ISO and boot the installed disk. Run `blasto-status`, `findmnt /` and `dpkg --audit`. Look for Btrfs mounted from `@root` and a clean package audit. The privileged live installer is absent on the installed system.

If the newest kernel fails, use the arrow keys during the four-second GRUB menu to [boot a previous kernel](RECOVERY.md#installed-kernel-fallback) when one is available. That choice lasts for one boot. Use the recovery ISO to restore the rest of the system.

### Try one memory setting for a single boot

The [amd64 Core measurements](RESULTS.md#memory-on-the-x86-64-console-edition) compare Linux transparent huge page settings. The default is unchanged. We tried [a package upgrade and checkpoint restore under memory load](RESULTS.md#core-under-load-during-an-interrupted-upgrade) on both CPU families. An [accelerated x86-64 test](RESULTS.md#core-on-an-accelerated-x86-64-guest) also found a tradeoff between idle memory and allocation time. To test the setting yourself, use an isolated, installed **amd64 or ARM64 Core VM**. Check how your applications run as well as the idle reading.

1. Check `cat /sys/kernel/mm/transparent_hugepage/enabled` and note the option in brackets. The tested preview starts with `[always]`.
2. Restart. In the four-second GRUB menu, highlight the usual kernel and press **e**. Move to the line starting with `linux`. It can wrap across the screen. Press **Ctrl+E** to move to the end of that command. Append one space and `transparent_hugepage=never`. Leave the remaining commands alone. Press **Esc** to discard an uncertain edit.
3. Press **Ctrl+X** to boot the edited entry. After sign-in, look for `transparent_hugepage=never` in `cat /proc/cmdline` and `[never]` in `cat /sys/kernel/mm/transparent_hugepage/enabled`. Close applications, wait two minutes and run `blasto-status`.
4. Restart without editing the entry. Verify that the extra option is gone, the original setting is active and `blasto-status` still works. There is no need to edit the saved boot menu or EFI files.

## Choose common apps

The last step runs after you sign in as the local owner. You can finish setup offline. Every optional app and shortcut starts unchecked. **Skip for now** closes the guide. Reopen **Common Apps** in the LXQt menu whenever you like.

1. **What would you like to do first?** Choose an activity or **See all apps**. The guide reads the installed packages on this computer.
2. Choose any apps to install. Use **All apps** to add choices across activities. Items marked **Installed** need no download.
3. Choose **Continue**. Tick **Add to desktop** separately for each shortcut you want. You can do this for an existing app such as Firefox without an internet connection or an administrator prompt. An unchecked graphical app stays in the menu.
4. Check both lists. Use **Back** to change them. Only **Install apps** or **Add shortcuts** applies the choices. For a download, connect to the internet and approve the system prompt with the local administrator password.

| Activity | Desktop choices |
| --- | --- |
| Browse the web | Firefox ESR, Chromium, GNOME Web |
| Work and study | LibreOffice Writer, Calc and Impress, Thunderbird, Atril PDF reader, Calculator |
| Play music and video | VLC, Audacity |
| Edit photos and draw | GIMP, Inkscape |
| Code and use the terminal | Geany, QTerminal, Git, tmux, htop |

Firefox ESR and QTerminal come with Desktop. Git, tmux and htop run in a terminal. On Core, the first interactive login gives a one-time hint. Run `blasto-apps` for w3m, Nano, Mutt, Git, tmux or htop. On either edition, `blasto-apps --list` shows local status and `blasto-apps --cli` starts the terminal guide. Press Enter at the activity question to skip. Press Enter at the final confirmation to cancel. The disposable preview account does not include this step.

### How much space to allow

These estimates are for a fresh installation, rounded to the nearest MiB. Each row includes the required dependencies of the selected apps. Shared libraries count only once in the combined rows.

| Selection | x86-64 download | x86-64 installed | ARM64 download | ARM64 installed |
| --- | ---: | ---: | ---: | ---: |
| Desktop · Firefox ESR | Already installed | Included | Already installed | Included |
| Desktop · Chromium | 120 MiB | 389 MiB | 113 MiB | 386 MiB |
| Desktop · GNOME Web | 73 MiB | 283 MiB | 67 MiB | 283 MiB |
| Desktop · all 16 optional apps | 537 MiB | 2,071 MiB | 499 MiB | 2,056 MiB |
| Core · all 5 optional apps | 27 MiB | 128 MiB | 26 MiB | 131 MiB |

Allow extra space for package indexes, temporary downloads, application data and future updates. These [APT estimates](RESULTS.md#package-estimates) use Debian 13.8. Your package versions and the security updates available at install time can change the totals.

### Downloads and recovery

The guide uses a [fixed list](src/common-app.blasto) of Debian 13 packages and their required dependencies. The catalog does not enroll you in a service or change your default browser. [Blasto products and links](APPS.md) have their own setup. Debian downloads use [signed main, updates and security indexes](installer/common.list) and a temporary Btrfs subvolume for the APT cache. The checkpoint leaves out downloaded archives and indexes. An empty cache directory may remain after a restore. APT must be able to create a verified [Btrfs checkpoint](RECOVERY.md#apt-transaction-checkpoints) before handing packages to dpkg.

If a download fails, check the connection and free space, then reopen Common Apps. If installation stopped partway through, run `dpkg --audit` and check the current list before trying again. The tool only adds shortcuts after it verifies that the requested apps are installed. Existing files are preserved. Shortcuts use your configured desktop folder and can survive a system restore because home is separate. Remove any unwanted shortcut there or reinstall its app.

## Restore a checkpoint

Back up the VM before restoring. For a standard Desktop VM, shut it down and attach the verified Desktop ISO used for setup as a read-only DVD. You can also use the matching Core ISO. For a Core VM, use its original ISO. Boot from the DVD with the installed disk still attached. For Desktop, open QTerminal from the live session. For dual boot use the [matching Windows kit](WINDOWS.md#if-anything-stops). Run the first command below. Review the UUID, checkpoint IDs and kernel versions. Replace the placeholder with a verified ID in the second command.

```sh
blasto-install --checkpoints
blasto-install --restore CHECKPOINT_ID
```

Check the disk identity again and enter the full restore phrase. An empty answer cancels. The [offline recovery routine](RECOVERY.md#checkpoint-behavior) verifies the checkpoint on a read-only mount first. It switches to a writable copy and keeps the displaced root for inspection. Home, logs, Docker and containerd data stay on separate subvolumes. Local account settings and passwords return to their earlier state. The EFI partition is outside the checkpoint. If the VM has lost the fallback boot file, use the separate [EFI repair procedure](RECOVERY.md#repair-a-missing-efi-loader). Shut down, eject the ISO and verify the restored boot.

## Reproduce the checks

Install `python3-gi gir1.2-gtk-3.0 xvfb xauth inkscape desktop-file-utils` for the host GUI checks. Build both ISO profiles for the target using the same checkout. Use separate fresh output directories for separate runs. The full-system tests create new QCOW2 files in `out/installed-PROFILE-ARCH/` and refuse to overwrite an existing disk.

```sh
scripts/check
desktop-file-validate installer/blasto-installer.desktop installer/blasto-apps.desktop installer/blasto-welcome.desktop
xvfb-run -a /usr/bin/python3 tests/installer-ui.py
xvfb-run -a -s '-screen 0 800x568x24' /usr/bin/python3 tests/installer-ui.py
BLASTO_UI_LARGE_TEXT=1 xvfb-run -a -s '-screen 0 640x448x24' /usr/bin/python3 tests/installer-ui.py
python3 tests/install-vm.py amd64 --recover
python3 tests/replace-vm.py amd64
python3 tests/check-owner.py
xvfb-run -a -s '-screen 0 1280x800x24 -nolisten tcp' /usr/bin/python3 tests/common-ui.py
BLASTO_UI_DARK=1 BLASTO_UI_LARGE_TEXT=1 xvfb-run -a -s '-screen 0 640x448x24 -nolisten tcp' /usr/bin/python3 tests/common-ui.py
python3 tests/install-vm.py arm64 --profile desktop --gui --recover
```

The small display commands reserve 32 pixels for a desktop panel. The [GTK check](tests/installer-ui.py) uses a simulated disk service. It verifies the window bounds, keyboard access to all six choices, the product notice, account fields and confirmation. It cannot install an OS or a product. The [Common Apps check](tests/common-ui.py) uses a simulated package manager to exercise activity selection, keyboard navigation, individual shortcuts, cancellation and retry. It also selects all 16 optional apps and checks that the buttons fit with a two-digit count. On narrow displays **All apps** moves to the top of the list. The [GitHub workflow](.github/workflows/ci.yml) runs both on virtual displays.

Repeat the VM commands with the other architecture. The installer smoke tests choose the explicit disposable account. Use a separate fresh output directory for each owner test.

```sh
python3 tests/install-vm.py amd64 --apt-recover
python3 tests/install-vm.py arm64 --profile desktop --gui --owner --recover
```

The owner tests generate a temporary password and verify console login and `sudo`. The Core test deliberately fails a package upgrade and restores the pre-upgrade checkpoint. The Desktop test also enters the password in GTK, signs in at the VM keyboard and checks LXQt after each installed boot. To include the signed data-only [app fixtures](APPS.md#tests), build the matching test ISO and add `--fixture-apps` to the Desktop command. The harness discards the password. Use only disposable test disks.

Run the separate [Docker recovery test](CONTAINERS.md#check-container-data-after-rollback) on a fresh Core disk to check that a local image and named volume survive a system restore.

Omit `--gui` for terminal setup on Desktop. The GUI harness checks real GTK widgets in a guest. The host GUI check uses a test client. The VM tests verify an installed boot, mount layout, package audit and absence of the live service. With `--recover` they write separate markers in home and the system root, cancel a restore, perform a confirmed restore and verify both markers after reboot. The separate replacement test uses the Core ISO. QEMU disconnects the checked disk as partitioning begins and attaches an occupied disk with the same guest serial. The test requires a failed install, a new kernel disk sequence for the replacement and a full image comparison against its original contents. Keep disk images, console logs and confirmation screens private.

### Interrupt the first checkpoint

Build each Core ISO, then install `dosfstools`, `mtools` and `qemu-utils` on the Linux test host. Run these commands as a regular user.

```sh
python3 tests/interrupted-install.py amd64
python3 tests/interrupted-install.py arm64
```

The test pauses and terminates only the new offline VM when setup starts the first checkpoint. It checks the temporary disk, reads the EFI partition without mounting it and requires an empty directory listing. It then retries setup on an overlay. Setup must report that the disk contains data, and the two logical disks must compare equal. The test does not simulate a power failure during a FAT write. Use a fresh disk for any real retry.

### Check cancellation and two sign-ins

Use a fresh build folder for each run. Build the [standard ISO](BUILD.md#live-iso) and its checksum file for the selected edition and CPU. These commands create and install on new disposable QEMU disks. Substitute `arm64` for `amd64` when testing an ARM64 build.

```sh
python3 tests/install-vm.py amd64 --test-first-use
python3 tests/install-vm.py amd64 --profile desktop --test-first-use
```

The five offline starts use one ISO and an emulated NVMe disk. The guest has no network adapter. Core uses 4 GiB and terminal setup. Desktop uses 24 GiB and the graphical installer.

1. Compare the VM report and installation preview before and after cancelling at the confirmation prompt. Require an unchanged preview, no partitions and zero completed writes or discards. Only then start setup again and install with a temporary owner.
2. Eject the virtual DVD and verify the owner can sign in. Record a file in home and another in the system. On Desktop, check that Common Apps opens once.
3. Restart from the disk and sign in again. Both files should remain. Common Apps should stay closed.
4. Check the original ISO digest again before using it to restore the first Btrfs checkpoint.
5. Boot the restored system. The home file should survive and the later system change should be gone. On Desktop, reopen Common Apps manually.

Keep VM disks, raw logs and screenshots private. This is a local rehearsal for part of the [host test sheet](docs/VM-TRIALS.md). Record tests on actual Mac and Windows products separately.

### Test setup and recovery with one Desktop ISO

Use a clean build folder and the standard [Desktop ISO](BUILD.md#live-iso) with its checksum file. Keep production disks detached. The following test creates a disposable QEMU guest with a 24 GiB NVMe disk and 4 GiB of RAM.

```sh
python3 tests/install-vm.py amd64 --profile desktop --gui --storage nvme --desktop-recovery
```

For an ARM64 build, substitute `arm64`. The `--desktop-recovery` option enables a temporary local owner and checkpoint recovery. It checks the ISO before installation, before recovery and after reboot. After a graphical installation and a boot from disk, the guest boots the original Desktop ISO. It waits for LXQt, checks the read-only optical source and occupied disk, lists the checkpoints, cancels a restore and then confirms a restore from the terminal. The final disk boot checks that a file in home survived and a later change to the root disappeared.

Use the optical test on its own, offline, without extra software, networking or additional devices. The ordinary `--recover` test still uses a Core ISO. Keep logs and confirmation screens private.

## Test installation from virtual USB

Build fresh standard Core and Desktop ISOs from the same revision. Use separate output directories for each test. Run the Core command for terminal setup or the Desktop command for GTK setup. Replace `amd64` with `arm64` for an ARM guest.

```sh
python3 tests/install-vm.py amd64 --profile core --usb-media
python3 tests/install-vm.py amd64 --profile desktop --gui --usb-media
```

The test attaches the matching ISO as read-only USB mass storage on an emulated xHCI controller. It creates a separate blank VirtIO disk and a temporary owner. Setup, the first installed boot, recovery from the Core USB image and the restored boot all run offline. The runner checks ISO digests before and after the exercise.

To exercise one Desktop download, build just the Desktop ISO and its checksum. In a fresh output directory run the command below.

```sh
python3 tests/install-vm.py amd64 --profile desktop --gui --usb-media --desktop-recovery
```

Substitute `arm64` for ARM64. This test uses the same read-only virtual USB image for graphical setup and offline recovery. Both installed boots have the stick detached. During recovery the test waits for LXQt, checks the mounted USB source, lists checkpoints and cancels a restore before completing it in the terminal. It verifies the original ISO digest before installation, before recovery and after the restored boot. No Core image is required.

The [installer](installer/target.py) can exclude one device from its target count when the mounted ISO uses that whole device. The mount must be read-only and its major and minor device numbers must match sysfs. The device must also be read-only, removable and attached through `usb-storage` or `uas`. Every other disk still counts. Setup requires exactly one eligible fixed virtual disk and verifies that the whole target is blank before installation.

These commands attach no host USB devices. They do not qualify physical flash drives, personal disks, Windows dual boot or another hypervisor.

## Test a storage controller

### Check early SCSI media discovery

Run this with the standard Core ISO and its checksum file. The [test](tests/early_scsi.py) uses the same kernel and initramfs extracted from that ISO. It reads the selected volume ID from the primary ISO descriptor, passes it directly to Linux with the kernel and initial filesystem, and presents the ISO as the only drive, a read-only SCSI CD. A legacy image with a shared label requires its original test revision. It runs each CPU with two controllers, LSI SAS1068 and 53C895A. Each test stops once the kernel finds `/dev/sr0` and starts the live RAM overlay.

```sh
python3 tests/early_scsi.py amd64
python3 tests/early_scsi.py arm64
```

Direct kernel loading isolates Linux driver support. Guest firmware must also recognize a controller to start from it. Check the [firmware and storage results](RESULTS.md#guest-storage-controllers) separately. Keep using the standard optical setup for VM trials. Passing this test grants no additional installer write permissions.

### Check firmware and installed disks

On a Linux build host, install `gdisk` for `sgdisk` alongside the [ISO build tools](BUILD.md#host-prerequisites). Build the matching Core ISO first and keep its verified GRUB package in the cache. For Desktop, build the matching Desktop ISO too. Leave each `.iso.sha256` file alongside its ISO. Run the firmware check once per CPU. For each installation exercise, use a fresh output directory as above.

```sh
python3 tests/firmware-storage.py amd64
python3 tests/firmware-storage.py arm64
python3 tests/install-vm.py amd64 --storage nvme
python3 tests/install-vm.py arm64 --storage scsi

# Use a fresh directory for each test. Keep both matching ISOs and checksums.
python3 tests/install-vm.py arm64 --profile desktop --gui --storage nvme
python3 tests/install-vm.py amd64 --profile desktop --gui --storage nvme
python3 tests/install-vm.py amd64 --profile desktop --gui --storage sata
python3 tests/install-vm.py arm64 --profile desktop --storage scsi
```

The [firmware check](tests/firmware-storage.py) puts a standalone GRUB marker on a temporary EFI partition and tries each controller without an ISO or network. A difference from the [recorded results](RESULTS.md#starting-and-recovering-from-a-virtual-disk) requires investigation. It never changes installer policy.

Use `--storage virtio`, `--storage nvme` or `--storage scsi` on either CPU. `scsi` selects VirtIO SCSI. Use `--storage sata` only on amd64. The runner rejects unsupported combinations before creating a disk. Each run installs offline with a local owner, verifies the boot disk, restores the first Btrfs checkpoint using Core and checks the disk again. Core uses a 4 GiB test disk. The Desktop storage test uses a 24 GiB disk and 4 GiB of RAM. Omit `--gui` to run the Desktop terminal installer. Both Desktop paths check that Common Apps opens at first login, stays closed after restore and can then be opened manually. The runner checks the ISO digests before and after testing. The new controller choices require the specific QEMU model, transport, device name and test serial checked by [Blasto](src/storage-action.blasto). A matching controller alone never permits installation.

## Test the installed network

The default installer tests have no guest network adapter. On a fresh test disk, opt in to one of the following modes after building a Core ISO. Use separate output directories and repeat on both guest CPUs.

```sh
python3 tests/install-vm.py amd64 --network-test isolated --recover
python3 tests/install-vm.py arm64 --network-test internet --recover
```

Both modes require a fresh local owner install and keep the live installer and recovery ISO offline. Both check the expected Ethernet adapter and a dynamic IPv4 lease. A guest with a default route must resolve its gateway. The restricted test reports a missing default route separately. Internet mode requires a route and a gateway. On the restored boot QEMU assigns a different network adapter address. The separate product, failed-upgrade, hot-replacement and kernel tests stay disconnected.

**Isolated** uses QEMU's restricted user network. **Internet** allows outbound traffic from the installed guest, including guest services. Enable it only on a test network you trust. There are no inbound port forwards. The internet test asks Debian for a signed Trixie release over HTTPS with the guest's normal CA store, refreshes the configured signed APT indexes and simulates an upgrade. By default, it leaves packages and trust settings unchanged. DNS, TLS or APT failures stop the test. Record failures separately from DHCP results. A working virtual Ethernet interface cannot establish Wi-Fi or physical hardware support.

### Check five Ethernet adapters after restore

Use a standard Core ISO for the guest CPU. For a graphical test, build the matching Desktop ISO as well. Start each trial with a fresh output directory. Do not attach host disks, a bridge or an external network.

```sh
python3 tests/install-vm.py amd64 --network-test adapters --timeout 4200
python3 tests/install-vm.py arm64 --profile desktop --gui --network-test adapters --timeout 4200
```

Use either architecture with either edition. This mode always runs an offline installation with a temporary owner, a disk boot, a restore from the offline Core ISO and a second disk boot. During each disk boot, QEMU supplies VirtIO, Intel E1000, E1000E, VMXNET3 and RTL8139 on five separate restricted IPv4 networks. The test replaces all five MAC addresses and changes all five subnets after restore. It checks the bound drivers, carrier, assigned dynamic addresses and absence of a default IPv4 route.

Expect five `installed isolated DHCP` lines and five `restored isolated DHCP` lines, followed by a clean disk check. This tests the guest network configuration across recovery. A QEMU device model cannot qualify VMware, Parallels or physical hardware. This trial does not check DNS, internet access, IPv6 or throughput.

### Install a common app and restore the previous system

Use a fresh owner VM with the [common app guide](#choose-common-apps). This test permits Debian internet access after installation. Run one command per clean test directory.

```sh
python3 tests/install-vm.py amd64 --profile core --network-test internet --recover --test-common-apps
python3 tests/install-vm.py arm64 --profile desktop --gui --network-test internet --recover --test-common-apps
```

The [test](tests/common_guest.py) uses the real terminal guide, first skips and then cancels. It approves htop on Core or Calculator on Desktop, checks the new APT checkpoint and verifies the installed files. Desktop also checks an existing Firefox shortcut, the automatic guide at sign-in and manual reopening. Recovery uses a separate Core ISO. The restored session must report the package as available again with no temporary indexes or downloaded archives in the snapshot. The test accepts only empty directories at the earlier cache paths. Even a zero-byte file, a symlink or a nested folder fails this check. Desktop files stay in the separate home volume. These tests use the local owner and the Debian servers. They do not authorize a Blasto service, product download or trial.

To run the Core test on GitHub, select **apps** in the [manual workflow](#run-the-internet-test-on-github).

### Use Calculator after a Desktop install

Build the Desktop ISO and keep its SHA-256 from a trusted build record. Run the [offline Calculator test](tests/desktop_calculator.py) as an ordinary user on a Linux test host with the Desktop QEMU prerequisites and xorriso. Leave space for a temporary 8 GiB virtual disk. Use the same architecture as the image. For example, with the expected hash in `ISO_SHA256`, run one of these commands.

```sh
python3 tests/desktop_calculator.py amd64 --sha256 "$ISO_SHA256" --fetch
python3 tests/desktop_calculator.py arm64 --sha256 "$ISO_SHA256" --cache /path/to/debian-files
```

With `--fetch`, only the host contacts Debian. For an offline host, place the original signed `InRelease`, the architecture's `Packages.xz`, the matching galculator package and, on AMD64, libquadmath0 directly in the cache. See the [exact filenames, sizes and SHA-256 values](tests/calculator_disc.py). If the mirror changes, use the verified originals or review new pins against Debian's signed release and package index. The VM has no network adapter. Its regular APT keyring and checkpoint hook remain active. A read-only disc supplies the selected package during one boot.

The test uses graphical setup, then skips, cancels and approves choices in the terminal guide. It signs in to LXQt, checks the welcome window, launches the user's Calculator desktop file and types `12 + 30` and `7 × 8` on the virtual keyboard. The guest checks both answers locally and closes Calculator. It boots the Desktop ISO for recovery, restores the pre-install checkpoint and signs in again. The program should be gone and personal files should remain. The temporary VM and owner password are discarded.

An app shortcut is a personal file. If a restore removes an app, reinstall it from Common Apps to use the existing shortcut or delete the shortcut yourself. The test opens the desktop file through GIO. Use the manual check below for a graphical package approval and a pointer launch.

### Open the restored Firefox shortcut

Add `--restored-firefox` to the [offline Calculator test](#use-calculator-after-a-desktop-install). For example, use the matching ARM64 build and package cache.

```sh
python3 tests/desktop_calculator.py arm64 --sha256 "$ISO_SHA256" --cache /path/to/debian-files --restored-firefox
```

After Btrfs recovery the test signs back in, verifies the owner's Firefox shortcut and opens a unique local HTML page through that desktop file. Firefox runs with a temporary home in the disconnected guest. The host waits for two matching foreground checks before sending Alt+F4 to the VM. Success requires the browser to exit, the shortcut to remain intact and the guest to shut down.

The check covers desktop file activation through GIO. Mouse handling, network access and any user browser profile are outside this check. The expected launcher digest comes from the Debian Firefox ESR 153.9.0esr packages for both architectures. If it changes, inspect the new packages and review the launch command and digest in [the probe](tests/firefox_restored.py) before updating the reference.

### Check the graphical browser install

Use a disposable Desktop VM with a fresh owner, internet access for Debian and enough space for [Chromium and its dependencies](#how-much-space-to-allow). The automated test above installs a small package through the terminal. This separate check exercises desktop approval and launching a browser.

1. At first sign-in, select **Browse the web**. Firefox ESR should already be installed. Neither Chromium nor GNOME Web should be selected.
2. Select only Chromium, continue and check that no shortcut is selected. Request only the Chromium shortcut. Review both lists, then cancel. Run `blasto-apps --list` and confirm Chromium is still available to install. No Chromium shortcut should exist.
3. Reopen **Common Apps** from LXQt and repeat the choices. Select **Install apps** and approve the system’s administrator prompt. Keep passwords and the prompt out of screenshots. Confirm Chromium appears under both **Installed** and **On your desktop**.
4. Disconnect the VM network. Open the shortcut and use a local HTML file to verify the browser runs offline. Check `dpkg --audit` and `dpkg --verify chromium` for unexpected output.
5. Record the CPU, ISO checksum, VM software and version, and which steps succeeded. If a step fails, record the last working screen without including account information. Reopen the guide and check the package status before retrying.

### Upgrade one Debian package and roll back

For a real transaction on a fresh, disposable Core VM, select the internet test and explicitly request the [upgrade check](tests/online_upgrade.py). Substitute `arm64` for `amd64` to run on the other CPU.

```sh
python3 tests/install-vm.py amd64 --profile core --network-test internet --recover --test-debian-upgrade
```

The guest installs Debian’s `iotop-c` from Trixie, then upgrades only that utility to a newer version from Trixie backports. The test checks both APT plans, pins each proposed version and requires the Btrfs hook to verify a distinct checkpoint for each transaction. It stops if either version is unavailable, if the plan includes another package or if the installed binary stays the same. This leaves the default APT release preference unchanged.

The recovery ISO restores the checkpoint immediately before the upgrade. After reboot, the test checks the stable version, the executable and the entire dpkg status file against their previous hashes. It also checks the retained home marker and runs `dpkg --audit`. A successful run covers one utility. A complete distribution upgrade needs separate testing.

### Test simulated Wi-Fi

Build the standard Desktop and Core ISOs for the guest CPU. Use a fresh test disk for each run. This test uses NetworkManager on the installed Desktop and the matching Core ISO for Btrfs recovery.

```sh
python3 tests/install-vm.py amd64 --profile desktop --network-test virtual-wifi --recover
python3 tests/install-vm.py arm64 --profile desktop --network-test virtual-wifi --recover
```

QEMU attaches no network adapter. In the [test guest](tests/virtual_wifi.py), the temporary owner loads Debian’s `mac80211_hwsim` module through sudo. Before each power change, the test checks for exactly two simulated radios and their two Wi-Fi switches. It turns Wi-Fi off, then on. Each time it waits for NetworkManager, the kernel switches and `blasto-hw` to agree. NetworkManager starts a simulated WPA2 access point on one virtual radio and connects the other as a client. The test checks the active peer, disconnects and reconnects, then removes both temporary profiles and the simulator. The test uses static addresses and checks for the absence of a default route. A second run after rollback starts with no radios again.

This tests the software path inside one disposable VM. It cannot establish physical radio support, firmware availability, DHCP or internet access.

### Check DHCP on the simulated radios

From the same build directory, use a separate fresh Desktop VM for this test. Keep the corresponding Core ISO available for recovery.

```sh
python3 tests/install-vm.py amd64 --profile desktop --network-test wifi-lease --recover
python3 tests/install-vm.py arm64 --profile desktop --network-test wifi-lease --recover
```

The [test guest](tests/virtual_wifi.py) starts offline. NetworkManager runs the same simulated WPA2 access point. A temporary systemd-networkd rule in `/run` serves one IPv4 address on that radio only. The client uses NetworkManager’s automatic IPv4 configuration. Neither this test nor the original fixed-address test attaches a host network adapter.

On each connection the test reads the lease options from NetworkManager and the active address from Linux. It requires the correct server, a 600-second offer and a finite lifetime for `192.0.2.2/30`. It checks for a different or missing access point, unexpected addresses and default routes. After each disconnect, the station must lose the address. The guest removes the temporary rule and both connection profiles and unloads the simulated radios.

A clean run exercises two connections before recovery and two after it. This measures simulated DHCP and reconnect behavior. It does not wait for expiration or test a physical radio, firmware, DNS or internet access.

### Check WPA3 Personal on the simulated radios

Run this check on two fresh Desktop guests. Keep the corresponding Core images in the same build directory for recovery.

```sh
python3 tests/install-vm.py amd64 --profile desktop --network-test wifi-sae --recover
python3 tests/install-vm.py arm64 --profile desktop --network-test wifi-sae --recover
```

Each guest runs without a host network adapter. NetworkManager creates a temporary access point and a station using SAE, the authentication method for WPA3 Personal. Both require protected management frames and explicitly select CCMP for pairwise and group traffic. The [test](tests/virtual_wifi.py) checks that the access point advertises SAE and CCMP without a WPA or PSK fallback. It reads the active connection from `wpa_cli` to verify the access point address and name, negotiated ciphers and mandatory frame protection. The guest keeps the passphrase and status details private.

The station must obtain and release a DHCP lease twice before recovery and twice after it. The [WPA2 test](#check-dhcp-on-the-simulated-radios) remains available separately. A pass measures the Debian software on simulated radios. Physical adapter, firmware, roaming and internet tests remain separate. The `blasto-hw` report remains a read-only inventory. It never starts a wireless connection.

### Run the internet test on GitHub

Under **Actions → Test Blasto OS → Run workflow**, select `main` and one guest CPU. Keep **simulate** for the connectivity test alone. Choose **upgrade** to apply a Debian upgrade, or **apps** to install htop through Common Apps and restore the previous system. Repeat for the other CPU. The runner downloads and verifies Debian build inputs, makes a fresh Core ISO, boots the installer offline and allows the installed system to reach the internet. It repeats the DNS, HTTPS, signed APT refresh and upgrade simulation after an offline restore with a different virtual adapter. Allow time for software emulation. A failed build stops before the connected test.

This test runs only on manual request. Normal pushes and pull requests keep their existing checks. The runner uses no signing credentials and uploads no disk images, installer kits or guest logs. The job log records which network stages passed. This tests QEMU on a hosted Linux runner. It cannot qualify Wi-Fi, physical network adapters or a different hypervisor.

## Test a local Debian mirror

This separate Core test checks Debian package delivery over a restricted virtual network. The builder needs current Debian inputs. The VM has no external route. Use the [host prerequisites](BUILD.md#host-prerequisites), a matching Core ISO and a fresh test directory.

```sh
scripts/fetch
scripts/cache-profile amd64 docker
scripts/docker-packages amd64
python3 tests/install-vm.py amd64 --network-test mirror --timeout 5600
```

Repeat with `arm64`. The [mirror builder](tests/guest_mirror.py) checks the current signed trixie, trixie-updates and trixie-security releases and the matching package indexes. It takes only Debian’s small `tini` package from the Docker cache. No engine or container is needed.

During the first installed boot, QEMU forwards the guest-only HTTP address to a temporary, fixed [file reader](tests/mirror_http.py). It opens no host listening port. The [guest](tests/installed-mirror) uses separate APT source, cache and index paths, Debian’s keyring and the installed checkpoint hook. It refreshes all three suites, simulates an upgrade and installs the package. The second boot checks the original package database after rollback with no mirror attached. Keep the production HTTPS sources unchanged. This test does not cover public connectivity, backports or a full distribution upgrade.
