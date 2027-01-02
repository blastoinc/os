# Check a missing Wi-Fi firmware file

`blasto-firmware` can find a file by its exact name, prepare one Debian firmware package on a connected Linux computer and recheck the copy offline. It never installs software, changes APT sources, starts a radio scan or writes a system disk image.

Use `blasto-hw` 0.6.0-1 or newer on Debian 13. The [Atheros USB requests](#atheros-usb-adapters) need 0.6.2-1 or newer. [Broadcom links](#broadcom-and-cypress-files) need 0.6.3-1 or newer. The [board names with spaces](#broadcom-board-names-with-spaces) need 0.6.5-1 or newer on both computers. The [39 additional aliases](#qualcomm-and-broadcom-firmware-aliases) need 0.6.6-1 or newer. The [other package links](#more-debian-firmware-links) need 0.6.7-1 or newer. Check the installed version with `dpkg-query -W blasto-hw`. On a [prepared Linux build host](../BUILD.md#host-prerequisites), run `scripts/build-tools` and use `scripts/blasto-firmware` in place of `blasto-firmware`. The [0.6.4-1 ZIPs](PREVIEW-064.md) lack the board names with spaces. The earlier 0.5.0-1 builds lack this command.

## Check the connection first

**Inside Parallels, VMware or another VM**, connect the virtual network adapter in the host application when you want internet access. Most guests see Ethernet even when the host uses Wi-Fi. If the guest has a working virtual connection, an absent wireless interface is normal. Leave the host's Wi-Fi firmware alone.

**On Desktop with a wireless adapter**, open the network menu in the panel. Select a network you trust and enter any passphrase in the prompt. For a terminal menu, run `nmtui-connect`. Check the network name before saving a connection. A saved network profile may retain credentials. Do not put passphrases in shell commands, screenshots or shared logs. You can read the current software radio state with `nmcli radio wifi`.

**Core** has wired networking and diagnostics. The standard Core image omits NetworkManager, its menus and `wpasupplicant`. Looking up a firmware package alone cannot add the missing connection tools. Use Desktop for the [tested NetworkManager workflow](../RESULTS.md#simulated-wi-fi-after-installation-and-recovery). Physical radios remain unverified.

## Read the live network line

Choose **VM Check** on the live ISO. If it says **Live session only**, `Network` can show a [recognized driver](../evidence/drivers/wireless-bindings.csv) bound to an interface. For example, Linux may report `ath12k_pci` for the `ath12k` module or `rtw_8822be` for `rtw88_8822be`. Use the kernel's exact firmware request for the file lookup below. A driver label cannot establish that firmware loaded or a connection succeeded. `unknown` can also mean the driver is outside the list.

The 0.6.4-1 previews lack eight of these labels. A fresh build from this revision also recognizes `ath9k_htc` and `mt7921u` on USB, plus `ath12k_pci`, `mt7925e`, `rtw_8822be`, `rtw89_8852ae`, `rtw89_8852be` and `rtw89_8852ce` on PCI. The report never selects a package or starts a connection.

<details>
<summary>How we checked the labels on December 29, 2026 UTC</summary>

We matched 15 bus and driver pairs in Debian's signed `6.12.122-1` [kernel packages](../evidence/drivers/wireless-inputs.csv). The [amd64](../evidence/drivers/wireless-modules-amd64.csv) and [arm64](../evidence/drivers/wireless-modules-arm64.csv) module hashes, module names and kernel versions matched the recorded files. For each pair the module contained the name and at least one device alias for that bus. The counts describe alias patterns. They cannot tell us how many devices work.

The CSV paths start at `drivers/net/wireless/` in Linux 6.12.122. Follow the `.name` field in the bus driver registration. Resolve `KBUILD_MODNAME` with `modinfo -F name` and Intel's `DRV_NAME` at `intel/iwlwifi/iwl-drv.h` line 12. Count distinct `modinfo -F alias` entries beginning with the bus name and a colon. We checked the following source files by SHA-256 and found no Debian patch references to these registration paths.

| Source archive | SHA-256 |
|---|---|
| `linux_6.12.122.orig.tar.xz` | `3fea74c2b35232d805ab085dfae85cb606a99f42153ea42a2794fb29c60f8a4f` |
| `linux_6.12.122-1.debian.tar.xz` | `ce9ec9253b83ac663b10b5ee82ffb8a79bf4545a829b7286ac5b19d33c0e676d` |

The [binding tests](../spec/install-radio-bindings.blastospec) and [report tests](../spec/install-physical-drivers.blastospec) use simulated kernel device trees. Physical radio tests remain open.

</details>

## Record a Wi-Fi observation

On a live Desktop test machine, copy [wifi_observation.py](../tests/wifi_observation.py) from a reviewed checkout. Run it locally with the regular account. No installation or administrator privileges are required.

```sh
python3 -IB wifi_observation.py
```

Take a reading before connecting, after joining your test network, after disconnecting and after reconnecting. Use the normal network menu for these changes. Check that local traffic works separately. For an external adapter, record the model from its label. Keep the serial number, network name, addresses, login details and raw logs private.

- **Radio** reads one WLAN switch for this interface. **Carrier** is the kernel link indicator. An interface can be activated as an access point. Look for `manager=station` to identify an activated infrastructure client.
- **Firmware warning** comes from NetworkManager’s `FirmwareMissing` flag. A `no` means NetworkManager did not flag missing firmware. Check the kernel’s messages separately for a confirmed load or failure. A running service and the Python GIO bindings are optional. Without them the last two fields remain unknown.
- The tool reports interfaces with a Linux wireless PHY. It hides unrecognized bus and driver names and marks the simulated test module. Multiple interfaces can share a radio. Zero interfaces cannot rule out a missing driver. Run `blasto-hw` to check the laptop switch as well.
- The result is one reading. It cannot prove physical hardware, a lease, internet access or a supported device. The virtualization label comes from systemd. Confirm the machine separately. If the interface list or a link changes during the check, take a new reading when it settles.

The command reads kernel attributes and queries an existing local NetworkManager over D-Bus. It does not request a scan, contact a network, change settings or store a report. Review any output before sharing it.

## First identify the file

For the tested kernel versions, compare the [wireless firmware results](../RESULTS.md#wireless-firmware-names-in-two-debian-kernels) with your exact request. For a `link-refused` result, check the [Broadcom instructions](#broadcom-and-cypress-files). Checking a target separately cannot verify the original request. Avoid renaming firmware or substituting a similar board’s file.

1. Run `blasto-hw`. Check for hardware and software radio blocks. With [0.6.4-1 or newer](../BUILD.md), you may see a switch warning even without a Wi-Fi interface. Check the laptop’s radio key or network settings and run the report again. An absent interface alone cannot identify missing firmware.
2. On your own test machine, review the kernel's firmware messages locally. A driver may request multiple versions before one loads. Only pursue a missing file if the device still fails and you have confirmed which firmware it requires. Keep device names, identifiers and logs private.
3. Use the relative path under `/usr/lib/firmware/` exactly as requested, including case. The examples below use one Realtek file. Substitute the name for your device.

## On a connected Linux computer

Choose the target CPU, `amd64` for Intel or AMD x86-64, or `arm64` for 64-bit ARM. Run without sudo. For the Realtek example, the first command requests the signed release and two small indexes from Debian. The filename lookup happens locally.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin
```

Check the package name, version, size and index date. If you want a copy for your own test, choose a new folder. This second command downloads the selected package as well.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin --prepare wifi-kit
```

Copy the entire `wifi-kit` folder to storage you control. For this example the folder contains one `.deb`, `InRelease`, `Contents-all.gz` and `Packages.xz`. Use the same CPU and filename when checking it.

## On the disconnected computer

Run the installed checker from a trusted system. From the directory containing the copied folder, check it with this command.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin --verify wifi-kit
```

Verification stays offline, including on failure. Stop if it reports a mismatch. Get a fresh copy on the connected machine if the indexes have expired or a newer version is needed.

A successful check identifies one exact package. Review its terms and the proposed package changes separately. The check leaves package installation to the owner. A live session is temporary. Check the adapter, radio switch, network association and reconnection after reboot on the intended hardware before claiming support.

## Atheros USB adapters

If the `ath9k_htc` driver requested one of the two names below, use the exact name in every step. A request for a different version does not qualify.

| Adapter | File under `/usr/lib/firmware/` |
| --- | --- |
| AR7010 | `ath9k_htc/htc_7010-1.4.0.fw` |
| AR9271 | `ath9k_htc/htc_9271-1.4.0.fw` |

For example, on the connected computer, prepare a folder for an ARM64 target with the AR9271 request.

```sh
blasto-firmware arm64 ath9k_htc/htc_9271-1.4.0.fw --prepare ath9k-kit
```

Copy the whole folder and check it on the disconnected computer.

```sh
blasto-firmware arm64 ath9k_htc/htc_9271-1.4.0.fw --verify ath9k-kit
```

Debian ships `firmware-ath9k-htc` in `main`. The connected computer needs the target CPU’s larger `Packages.xz` index, about 10 MB for Debian 13.8. These two names have a known candidate, so there is no `Contents-all.gz` in this folder. A lookup without `--prepare` only reports the candidate package. Preparation checks the actual file inside the package. Stop if it is missing or the checker refuses the copy. Neither step installs the package or changes the target’s APT configuration.

## Broadcom and Cypress files

Debian sometimes supplies a requested Broadcom name as a link to a Cypress file. For an exact match in the first column of the [19 recorded pairs](../evidence/drivers/wireless-targets.csv), keep the original Broadcom name for both commands. Older tools, including those on the 0.6.2-1 media, refuse these links. Stop if the pair is absent, either tool is too old or any check fails.

For example, if an ARM64 device requested `brcm/brcmfmac4356-pcie.bin`, run this on a connected Linux computer.

```sh
blasto-firmware arm64 brcm/brcmfmac4356-pcie.bin --prepare brcm-kit
```

Copy the entire folder to the disconnected computer and check it there.

```sh
blasto-firmware arm64 brcm/brcmfmac4356-pcie.bin --verify brcm-kit
```

For this link the checker compares the stored text with `../cypress/cyfmac4356-pcie.bin`. The signed index must assign both names to `firmware-brcm80211` exactly once. The checker reads the target as a separate, nonempty regular entry in the same package. It never follows the link. A device may also require board settings or regulatory files. Check each exact name separately.

## Broadcom board names with spaces

If the kernel requests one of [these nine board configurations](../evidence/drivers/broadcom-boards.csv), keep the exact case and spacing. Put the whole file name in quotes. For example, use the following commands only when the **full** request matches the Raspberry Pi 4 Model B entry.

On the connected Linux computer, prepare a fresh folder for the target CPU.

```sh
blasto-firmware arm64 'brcm/brcmfmac43455-sdio.Raspberry Pi Foundation-Raspberry Pi 4 Model B.txt' --prepare pi-kit
```

Copy the whole folder to the offline computer and verify it there.

```sh
blasto-firmware arm64 'brcm/brcmfmac43455-sdio.Raspberry Pi Foundation-Raspberry Pi 4 Model B.txt' --verify pi-kit
```

Debian provides seven names as ordinary files. The Raspberry Pi 4 Model B and Compute Module 4 names are links to the same configuration, `brcmfmac43455-sdio.raspberrypi,4-model-b.txt`. The reader checks that literal link text and the separate regular file inside the package. Both names must have one matching owner in the signed index. Do not substitute a nearby model or enter a wildcard.

On December 28, 2026 UTC, we prepared one folder per CPU using Debian's signed Trixie indexes and `firmware-brcm80211` version `20250410-2`. The package SHA-256 was `266cc703e2299f5253fd1ff9a1fd625d85a2c8e5a88b1a65fcc190ac384ce3d7`. Each offline check accepted all nine board names and the common file. It refused altered spelling, an index for the other CPU and a changed package. The build host ran the x86-64 policy directly and the ARM64 policy under QEMU. These checks leave physical Wi-Fi and board startup unverified.

## Qualcomm and Broadcom firmware aliases

A driver can list a pattern such as `ath11k/WCN6855/hw2.1/*`. Wait for an exact name in the device's messages. The checker refuses wildcards. With `blasto-hw` 0.6.6-1 or newer on both computers, use the request column of the [39 verified aliases](../evidence/drivers/firmware-aliases.csv). Keep the requested path even when the target column mentions a different revision.

For example, if a WCN6855 on an x86-64 machine requests `ath11k/WCN6855/hw2.1/board-2.bin`, prepare the folder on a connected Linux computer.

```sh
blasto-firmware amd64 ath11k/WCN6855/hw2.1/board-2.bin --prepare wcn-kit
```

Transfer the entire folder and verify the same request on the offline machine.

```sh
blasto-firmware amd64 ath11k/WCN6855/hw2.1/board-2.bin --verify wcn-kit
```

Debian's `firmware-atheros` includes four WCN6855 links from `hw2.1` to files in `hw2.0`. Its `firmware-brcm80211` includes 35 more names for eight board files, including Raspberry Pi 5 and Pinebook Pro configurations. Each link must match the recorded text exactly. The signed index must assign the request and its target to the same package exactly once. The checker reads the target's archive record directly. It rejects a missing, empty, repeated or linked target. An ordinary nonempty file at one of these 39 requested names still follows the regular file checks.

### What we tested

We compared the [11 driver patterns](../evidence/drivers/wireless-declarations.csv) with Debian 13's signed file list. Of 82 matching entries in these [two packages](../evidence/drivers/wireless-packages.csv), 40 were regular firmware or board files, one was a `.notice` file and 41 were links. Two of the links already appear in the [board names with spaces](#broadcom-board-names-with-spaces).

The 0.6.5-1 tools verified all 12 distinct targets individually but refused the 39 additional links. With the same Debian `20250410-2` inputs, the 0.6.6-1 tools verified every listed pair and all 12 separate targets offline. They refused all 11 patterns, wrong-CPU indexes and changed packages. The build host ran the amd64 policy directly and the ARM64 policy under QEMU. These tests checked metadata without installing firmware. They do not establish board boot support, adapter detection or connectivity.

## More Debian firmware links

Use `blasto-hw` 0.6.7-1 or newer on both computers for the [additional names](../evidence/drivers/firmware-links.csv). Keep the exact name from the kernel message. The same package can serve different devices. For example, Intel's `firmware-iwlwifi` includes Bluetooth files under `intel/`. MediaTek also ships audio and video files in its package. Use the device message to identify which component needs a file.

Suppose an ARM64 machine asks for `intel/ibt-0040-1020.ddc`. On a connected computer, prepare a new folder.

```sh
blasto-firmware arm64 intel/ibt-0040-1020.ddc --prepare intel-kit
```

Move the folder to the offline machine and check the original request.

```sh
blasto-firmware arm64 intel/ibt-0040-1020.ddc --verify intel-kit
```

The reader compares the exact link text in the archive, including any parent directory components. It looks up the target recorded in the table without following the link. Both names need one matching owner in Debian's signed index and the archive must contain one nonempty regular target. Do not pass a link target or a path containing `..` in place of the request.

| Package | Additional requests | Different target files |
| --- | ---: | ---: |
| `firmware-iwlwifi` | 63 | 12 |
| `firmware-atheros` | 49 | 32 |
| `firmware-brcm80211` | 2 | 2 |
| `firmware-mediatek` | 12 | 12 |
| `firmware-realtek` | 16 | 8 |
| Total | 142 | 66 |

### Package checks on both CPUs

We checked all 859 names under `/usr/lib/firmware/` in the five [Debian packages](../evidence/drivers/wireless-packages.csv) from `non-free-firmware` version `20250410-2`. The 0.6.6-1 checker accepted 716 names per CPU. The 0.6.7-1 checker accepted all 858 firmware paths, including the extra 142 links. Both refused `ath11k/QCN9074/hw1.0/.notice`, a hidden notice file. Both checks used signed Debian 13 indexes. The build host ran the amd64 policy directly and the ARM64 policy under QEMU.

We verified files without installing firmware. Driver support, Bluetooth pairing and wireless connectivity on physical devices still need their own tests.

## What the check covers

The [reader](../scripts/blasto-firmware) uses Debian's local archive keyring and `sqv` to authenticate the Trixie release. It checks the release identity, date and any stated expiry, then verifies the size and SHA-256 of each required index. The selected architecture index must list the package as architecture `all`. [Blasto](../src/firmware-action.blasto) requires one supported package and an explicit preparation request before allowing a package download. Verification checks the package size and digest, the requested file and a nonempty regular copyright notice.

In addition to the two Atheros USB files in `main`, the checker supports `firmware-iwlwifi`, `firmware-atheros`, `firmware-brcm80211`, `firmware-mediatek` and `firmware-realtek` in Debian's `non-free-firmware` component. The checker refuses other packages, ambiguous entries and every firmware link outside the 19 Broadcom and Cypress pairs, the two Raspberry Pi board links the 39 Qualcomm and Broadcom aliases and the 142 [additional firmware links](../evidence/drivers/firmware-links.csv). A direct regular file needs no link or companion. Some board names with special characters are unsupported. The checker cannot confirm adapter compatibility, determine the newest release offline or grant redistribution rights. Keep these optional packages separate from OS downloads pending [license review](../LICENSING.md).
