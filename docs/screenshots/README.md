# Blasto OS screenshots

[**Read the full PDF**](https://media.githubusercontent.com/media/blastoinc/os/main/docs/screenshots/Blasto-OS-Screenshots.pdf) · 484 pages · 62.3 MiB

On page 2, select a section to open its first screen. In the bookmarks panel, expand any of the 26 named sections to choose an individual screenshot. The navigation at the bottom of each screen lets you return to the contents or move one image at a time. Screen 001 is on page 3. Add two to any screen number to find its PDF page.

[**Download all 482 screenshots as a ZIP**](https://raw.githubusercontent.com/blastoinc/os/main/docs/screenshots/Blasto-OS-Screenshots.zip) · 57.2 MiB · [File list and SHA-256 hashes](screenshots.csv)

Extract the [ZIP](Blasto-OS-Screenshots.zip) and open `index.html` to browse offline. To see one image at full size on GitHub, choose a preview or a folder below.

## Windows and Blasto

The Windows wizard shows simulated disks under Mono. The Blasto installer runs in a disposable QEMU guest. Its default boot choice launches a test program at the Windows Boot Manager path. Real Windows startup still needs verification. The disk codes in these images apply only to the test fixtures.

| Check space | Review the reservation | Save the installation code |
| --- | --- | --- |
| [![Space warning](01-Windows/002-review-the-space-needed.png)](01-Windows/002-review-the-space-needed.png) | [![Reservation](01-Windows/003-reserve-free-space.png)](01-Windows/003-reserve-free-space.png) | [![Example code](01-Windows/004-installation-code.png)](01-Windows/004-installation-code.png) |

| Review the disk | Confirm dual boot | First checkpoint |
| --- | --- | --- |
| [![Review](02-Dual-boot/005-x86-64-review-the-disk.png)](02-Dual-boot/005-x86-64-review-the-disk.png) | [![Confirmation](02-Dual-boot/008-x86-64-confirm-installation.png)](02-Dual-boot/008-x86-64-confirm-installation.png) | [![Ready to boot](02-Dual-boot/009-x86-64-ready-to-boot.png)](02-Dual-boot/009-x86-64-ready-to-boot.png) |

## Desktop and optional software

| Debian on x86-64 | Debian on ARM64 |
| --- | --- |
| [![x86-64 desktop](03-Debian/018-x86-64-desktop.png)](03-Debian/018-x86-64-desktop.png) | [![ARM64 desktop](03-Debian/026-arm64-desktop.png)](03-Debian/026-arm64-desktop.png) |

| Choose Docker | Select apps and trial links | Review services |
| --- | --- | --- |
| [![Docker](03-Debian/019-x86-64-optional-docker-tools.png)](03-Debian/019-x86-64-optional-docker-tools.png) | [![Product choices](03-Debian/021-x86-64-app-and-trial-choices.png)](03-Debian/021-x86-64-app-and-trial-choices.png) | [![Service consent](03-Debian/025-x86-64-review-services-before-installing.png)](03-Debian/025-x86-64-review-services-before-installing.png) |

## Common Apps

After signing in, choose what to do first. Every optional app starts unchecked. Pick desktop shortcuts separately or skip the guide and open it later. The first three pictures use the GTK interface with simulated downloads.

| Choose an activity | Compare browsers | Pick a shortcut |
| --- | --- | --- |
| [![Choose an activity](13-Common-Apps/255-light-activities.png)](13-Common-Apps/255-light-activities.png) | [![Compare browsers](13-Common-Apps/256-light-apps-browse.png)](13-Common-Apps/256-light-apps-browse.png) | [![Choose shortcuts separately](13-Common-Apps/272-light-browser-shortcut.png)](13-Common-Apps/272-light-browser-shortcut.png) |

The [installed guest pictures](16-Installed-Apps/) show real Debian packages in disposable QEMU guests. App and VM hosting tests use a read-only copy of signed Debian packages. Early builds used a fallback image on the activity buttons. The newer preview includes the SVG loader for six distinct icons. Home files retain the user’s shortcuts after a rollback, even if a package needs reinstalling. The LUKS2 screens show a separate test build.

| First sign-in | Installation complete | Chromium on a local page |
| --- | --- | --- |
| [![Installed guide on first login](16-Installed-Apps/369-amd64-current-welcome.png)](16-Installed-Apps/369-amd64-current-welcome.png) | [![Chromium installed](16-Installed-Apps/351-amd64-apps-ready.png)](16-Installed-Apps/351-amd64-apps-ready.png) | [![Chromium using a desktop shortcut](16-Installed-Apps/352-amd64-browser.png)](16-Installed-Apps/352-amd64-browser.png) |

## Changing the display

The [resolution test](../../RESULTS.md#changing-resolution-in-lxqt) switched each live guest to 800 × 600 and back. The middle image shows an earlier attempt that still had a split background. The revised check waits for the wallpaper and panel to finish drawing.

| Smaller desktop | Incomplete redraw | After the redraw |
| --- | --- | --- |
| [![Smaller screen](17-Resolution/379-amd64-smaller.png)](17-Resolution/379-amd64-smaller.png) | [![Rejected frame](17-Resolution/380-amd64-early.png)](17-Resolution/380-amd64-early.png) | [![Full desktop](17-Resolution/381-amd64-restored.png)](17-Resolution/381-amd64-restored.png) |

## Installing on a small display

The [firmware display tests](../../RESULTS.md#desktop-on-a-firmware-display) kept the screen at 800 × 600. Setup, the disk check and the Common Apps window after recovery all fit at that resolution. These captures come from disposable QEMU guests.

| Review the new VM disk | Check that the disk is empty | Choose apps after recovery |
| --- | --- | --- |
| [![Review the disk](22-Firmware/442-arm64-review.png)](22-Firmware/442-arm64-review.png) | [![Check the disk](22-Firmware/438-amd64-scan.png)](22-Firmware/438-amd64-scan.png) | [![Common Apps after recovery](22-Firmware/447-arm64-restored.png)](22-Firmware/447-arm64-restored.png) |

## Check the guest and recover a desktop

Use [VM Check](../../INSTALL.md) on the live desktop. The guest reports marked **Sample data** use simulated devices. The remaining new captures come from QEMU. A test forces one failed desktop start. The kernel test uses a disposable disk with a second Debian kernel installed for the exercise.

| Check the guest | Choose an older kernel | Restart the live desktop |
| --- | --- | --- |
| [![VM Check in QEMU](23-VM-Check/448-amd64-open.png)](23-VM-Check/448-amd64-open.png) | [![Second kernel highlighted in GRUB](25-Kernels/471-amd64-kernel-selected.png)](25-Kernels/471-amd64-kernel-selected.png) | [![A simulated startup failure in QEMU](24-Startup/468-arm64-wait.png)](24-Startup/468-arm64-wait.png) |

## All captures

This collection from December 25–27, 2026 includes development builds, interface tests and earlier prototypes. The [test results](../../RESULTS.md) describe which features have been exercised. No installer or disk image is included in the gallery.

| Screens | Folder | What it shows |
| --- | --- | --- |
| 001–004 | [Windows wizard](01-Windows/) | Space checks and a sample installation code |
| 005–017 | [Dual boot](02-Dual-boot/) | The live installer and an installed and restored desktop |
| 018–030 | [Debian](03-Debian/) | Desktop, setup and optional software |
| 031–033 | [USB](04-USB/) | Startup from emulated removable media |
| 034–060 | [Products](05-Products/) | Optional product selection and test sessions |
| 061–070 | [Development](06-Development/) | Unsigned software warnings |
| 071–078 | [Recovery](07-Recovery/) | Offline fallback and restored guests |
| 079–094 | [Home](08-Home/) | Experimental encrypted home on a blank virtual disk |
| 095–194 | [Display sizes](09-Layouts/) | Compact windows, large text and dark mode |
| 195–246 | [Earlier designs](10-Earlier/) | Branding, installer revisions and browser tests |
| 247–253 | [First prototype](11-Prototype/) | Early Ubuntu experiments before the move to Debian |
| 254 | [Display transition](12-Transition/) | A blank frame retained during a session change |
| 255–274 | [Common Apps](13-Common-Apps/) | Activity, app selection, shortcuts, review and retry |
| 275–334 | [Common Apps display tests](14-Apps-Layouts/) | Dark mode, smaller windows and large text |
| 335–341 | [Product download recovery](15-Product-Recovery/) | Missing and changed downloads in an ARM64 VM |
| 342–377 | [Desktop trials in QEMU](16-Installed-Apps/) | First sign-in, shortcuts, home encryption and VM hosting |
| 378–385 | [Changing screen resolution](17-Resolution/) | Two sizes and the return to the original view |
| 386–399 | [Desktop recovery](18-Storage/) | SATA, VirtIO SCSI and one-ISO recovery |
| 400–413 | [Installer progress](19-Disk-checks/) | Whole disk and reserved partitions |
| 414–425 | [Hosting a Core VM](20-Hosting/) | The wizard, console and second start |
| 426–435 | [Virtual display drivers](21-Displays/) | Firmware video, basic graphics and input |
| 436–447 | [Setup at 800 × 600](22-Firmware/) | From disk selection through Btrfs recovery |
| 448–465 | [Blasto VM Check](23-VM-Check/) | Read the report before installing |
| 466–469 | [Restart the desktop](24-Startup/) | What a failed start looks like |
| 470–479 | [Start the previous kernel](25-Kernels/) | One boot followed by a normal restart |
| 480–482 | [Play a local video](26-Video/) | Three color bands in Firefox ESR |

## Verify a download

The [PDF](Blasto-OS-Screenshots.pdf) uses Git LFS. The direct link above works without a checkout. For a local clone with Git LFS installed, run `git lfs pull --include="docs/screenshots/Blasto-OS-Screenshots.pdf"` from the repository root.

The PDF and ZIP contain the same 482 images in the same order. Each image retains its original pixel dimensions. The [CSV](screenshots.csv) lists the size and SHA-256 of each PNG.

```text
a330a67c8af546f73e4e5a5ae8910afee3bfcf85c474b72d4c637dd487c7c451  Blasto-OS-Screenshots.pdf
571f3b3ac2656623c617b4da0d8a1b220d4cd58e109f070af25de03ad9b38098  Blasto-OS-Screenshots.zip
```
