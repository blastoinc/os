# Prepare the Blasto APT channel

This is a **local staging workflow**. There is no public update endpoint, production certificate or automatic enrollment. Debian continues to supply the kernel, drivers and the rest of Debian through the [existing sources](../UPDATES.md).

The [builder](channel.py) accepts only the first-party `blasto-hw` package for amd64 and arm64. Both files must have the same version, matching architecture fields and valid `Installed-Size` values for [Btrfs checkpoints](../RECOVERY.md#apt-transaction-checkpoints). The builder also checks that dpkg can list the data archive of each captured package. The signed metadata binds the package indexes to exact SHA-256 digests. The indexes bind the package names to the approved bytes. This channel excludes commercial product installers, service accounts, trial grants and Debian mirrors.

## Build and review

On the [Linux build host](../BUILD.md#host-prerequisites), use a reviewed checkout and a synchronized UTC clock. Use a new Debian package version for changed bytes. Keep the prior archive and version ledger available to detect accidental reuse or downgrades.

```sh
scripts/check
dpkg-deb --info out/blasto-hw-amd64.deb
dpkg-deb --info out/blasto-hw-arm64.deb
sha256sum out/blasto-hw-*.deb
scripts/apt-channel prepare >out/Release
```

Review the changes, control fields, payloads, notices, test evidence and both package hashes. On a separate trusted checkout, have the release operator compare the proposed metadata with the approved packages using `scripts/apt-channel check out/Release`. This step checks the contents before signing. Keep the build inputs unchanged through assembly.

## Sign outside the build

The authorized release operator signs the approved `Release` file with the Linux GPG key described in [code signing](../docs/CODE_SIGNING.md). The same key writes clear-signed `InRelease` and detached `Release.gpg`. Use a supported modern OpenPGP signature. Obtain the **public** certificate through an independent trusted channel and verify its fingerprint with the operator.

```sh
scripts/sign-linux apt out/Release
scripts/apt-channel assemble --inrelease out/InRelease --release-gpg out/Release.gpg \
    --keyring /trusted/blasto-archive.pgp
```

The command invokes `sqv` with the explicit keyring, checks both `InRelease` and `Release.gpg`, and compares the verified text with a new calculation from the two local package files. It rejects future dates, expired metadata, a changed package, a changed origin or suite and a previous output directory. The validity window is seven days. Plan signed refreshes before expiry even when there is no package change.

A successful build produces `out/apt-channel/` containing the pool, compressed and uncompressed indexes, by-hash paths, `dists/trixie/Release`, `dists/trixie/InRelease` and `dists/trixie/Release.gpg`. Keep existing package versions and their by-hash indexes available to clients of earlier signed releases. Promote new package data first and the signed metadata last. The tool never uploads anything or manages old releases.

## Before enabling a client

1. Approve the actual HTTPS endpoint, key custodians, rotation and revocation procedures, update cadence, access controls, source obligations and support window. Record those decisions in [open questions](../QUESTIONS.md).
2. Ship the independently verified public certificate through trusted media or an existing authenticated update. Scope the certificate to this source with `Signed-By`. Keep Debian's own keyring and sources intact. Restrict the archive to the intended packages with a reviewed APT preferences file.
3. On fresh test guests check the origin and version with `apt-cache policy blasto-hw`. Inspect `sudo apt -s install --only-upgrade blasto-hw` before applying a candidate. Verify checkpoint creation, reboot, rollback and an expired or invalid repository on both CPU families. Do not weaken signature, time or TLS checks.
4. Publish installation instructions only after those tests and the [distribution checks](../LICENSING.md). A private test certificate cannot authorize a public update.

## Reproduce offline tests

Install `gnupg`, `sqv` and APT 3 on the Linux build host. Run as an ordinary user. The guest tests also need the [QEMU inputs](../BUILD.md) and a functioning local GnuPG agent.

```sh
scripts/check
python3 tests/check-channel.py
scripts/fetch
tests/apt-vm amd64 --channel
tests/apt-vm arm64 --channel
```

The [local test](../tests/check-channel.py) creates a temporary signing identity, uses isolated APT directories and a local file source, and compares the downloaded packages byte for byte. It checks a damaged package, untrusted publisher, edited metadata, expired release, unexpected origin, changed build and repeat assembly. It installs no packages on the host. The [guest test](../tests/apt-guest) receives only the public test certificate and verified repository, installs the tool inside an isolated Btrfs system and verifies it again after a separate failed upgrade and restore. Keep test media private.

## Verification on December 25, 2026

On the Linux build host, isolated APT clients for amd64 and arm64 accepted the test certificate, fetched their matching guest packages byte for byte and rejected modified payloads. A client with only Debian's public keyring refused the test archive.

In both disposable QEMU guests, APT installed the guest tool from the signed local source after a verified Btrfs checkpoint. The new VM hosting report ran in the chroot. A deliberately oversized package stopped before its install script. A subsequent failing package upgrade was rolled back offline. The package status checksum matched the pre-failure copy, the audit was clean, a home marker survived and the guest tool still ran. The test covers a local repository and an isolated filesystem. Production HTTPS delivery, rotation and upgrades between published tool versions are pending.
