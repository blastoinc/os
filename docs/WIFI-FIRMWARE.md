# Check a missing Wi-Fi firmware file

`blasto-firmware` can find a file by its exact name, prepare one Debian firmware package on a connected Linux computer and recheck the copy offline. It never installs software, changes APT sources, starts a radio scan or writes a system disk image.

Use this with `blasto-hw` 0.6.0-1 or newer on Debian 13. On a [prepared Linux build host](../BUILD.md#host-prerequisites), run `scripts/build-tools` and use `scripts/blasto-firmware` in place of `blasto-firmware`. The earlier preview ZIPs use 0.5.0-1 and lack this command.

## Check the connection first

**Inside Parallels, VMware or another VM**, connect the virtual network adapter in the host application when you want internet access. Most guests see Ethernet even when the host uses Wi-Fi. If the guest has a working virtual connection, an absent wireless interface is normal. Leave the host's Wi-Fi firmware alone.

**On Desktop with a wireless adapter**, open the network menu in the panel. Select a network you trust and enter any passphrase in the prompt. For a terminal menu, run `nmtui-connect`. Check the network name before saving a connection. A saved network profile may retain credentials. Do not put passphrases in shell commands, screenshots or shared logs. You can read the current software radio state with `nmcli radio wifi`.

**Core** has wired networking and diagnostics. The standard Core image omits NetworkManager, its menus and `wpasupplicant`. Looking up a firmware package alone cannot add the missing connection tools. Use Desktop for the [tested NetworkManager workflow](../RESULTS.md#simulated-wi-fi-after-installation-and-recovery). Physical radios remain unverified.

## First identify the file

1. Run `blasto-hw`. Check for hardware and software radio blocks. An absent interface alone cannot identify missing firmware.
2. On your own test machine, review the kernel's firmware messages locally. A driver may request multiple versions before one loads. Only pursue a missing file if the device still fails and you have confirmed which firmware it requires. Keep device names, identifiers and logs private.
3. Use the relative path under `/usr/lib/firmware/` exactly as requested, including case. The examples below use one Realtek file. Substitute the name for your device.

## On a connected Linux computer

Choose the target CPU, `amd64` for Intel or AMD x86-64, or `arm64` for 64-bit ARM. Run without sudo. The first command requests the signed release and two small indexes from Debian. The filename lookup happens locally.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin
```

Check the package name, version, size and index date. If you want a copy for your own test, choose a new folder. This second command downloads the selected package as well.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin --prepare wifi-kit
```

Copy the entire `wifi-kit` folder to storage you control. The folder contains one `.deb`, `InRelease`, `Contents-all.gz` and `Packages.xz`. Use the same CPU and filename when checking it.

## On the disconnected computer

Run the installed checker from a trusted system. From the directory containing the copied folder, check it with this command.

```sh
blasto-firmware amd64 rtw89/rtw8852a_fw.bin --verify wifi-kit
```

Verification stays offline, including on failure. Stop if it reports a mismatch. Get a fresh copy on the connected machine if the indexes have expired or a newer version is needed.

A successful check identifies one exact package. Review its terms and the proposed package changes separately. The check leaves package installation to the owner. A live session is temporary. Check the adapter, radio switch, network association and reconnection after reboot on the intended hardware before claiming support.

## What the check covers

The [reader](../scripts/blasto-firmware) uses Debian's local archive keyring and `sqv` to authenticate the Trixie release. It checks the release identity, date and any stated expiry, then verifies both index sizes and SHA-256 values. The selected architecture index must list the package as architecture `all`. [Blasto](../src/firmware-action.blasto) requires one supported package and an explicit preparation request before allowing a package download. Verification checks the package size, digest and the presence of the requested regular file and copyright notice.

The initial list covers `firmware-iwlwifi`, `firmware-atheros`, `firmware-brcm80211`, `firmware-mediatek` and `firmware-realtek` in Debian's `non-free-firmware` component. Other packages, ambiguous entries, links in place of a file and some board names with special characters cannot be resolved by this version. The checker cannot confirm adapter compatibility, determine the newest release offline or grant redistribution rights. Keep these optional packages separate from OS downloads pending [license review](../LICENSING.md).
