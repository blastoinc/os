# Authenticate VM and container downloads

The [download tool](../scripts/download-index) prepares a versioned file list for review and verifies downloads against a separate OpenPGP signature. It works offline. It cannot approve a release, upload files, inspect a guest OS or qualify a hypervisor. Sign a reviewed candidate with [Linux release signing](../docs/CODE_SIGNING.md). Windows setup signing is described in the same guide. There is no official signed public release yet.

## Check one download

Use a trusted checkout on Linux with Python 3.11 or later and Debian 13's `sqv`. Obtain the expected tag and dedicated publisher public keyring from a trusted source independent of the downloads. Confirm the fingerprint with the release operator. Treat every key in that keyring as authorized to sign Blasto OS releases. Keep it outside the download directory. Never import a key offered alongside the ISO.

Put `SHA256SUMS`, `SHA256SUMS.asc` and `downloads.json` in the same directory. Download only the files you plan to use. This example uses a placeholder version, a local keyring and the Desktop installer for an Apple silicon VM. Use `amd64` on Intel Macs and x86-64 Windows hosts.

```sh
scripts/download-index verify --version v0.1.0-rc.1 \
    --keyring /trusted/blasto-os-releases.pgp --index ./downloads \
    ./downloads/blasto-desktop-arm64.iso
```

The command checks the signature on the entire checksum list before trusting it. It then checks the JSON digest, project, expected version, complete filename list and each chosen file's size and SHA-256 value. It never fetches a file or follows a path from the metadata. Pass `--all` with every file to check a complete transfer. Stop on any failure. A valid older signature does not establish that a release is current. Never choose the expected version by reading the downloaded file.

To transfer a verified ISO to another computer, retain its trusted digest separately. Compare the final copy with that value using `shasum -a 256` on macOS or `Get-FileHash -Algorithm SHA256` in Windows PowerShell. Only attach a verified ISO for the target CPU.

## Prepare a candidate

Use a new index directory. Pass the exact local files reviewed by the release team. An example with two installer builds follows.

```sh
scripts/download-index prepare --version v0.1.0-rc.1 --index out/candidate \
    out/previews/desktop-amd64/blasto-desktop-amd64.iso \
    out/previews/desktop-arm64/blasto-desktop-arm64.iso
```

This writes only `downloads.json` and `SHA256SUMS`. Input order has no effect on their contents. The JSON includes the version, project and each download's basename, edition, CPU, format, size in bytes and SHA-256 value. The checksum list covers the JSON as well as all the files. The tool recognizes planned ISO, QCOW2, VMDK, VHDX, VDI, Docker save and multi-platform OCI archive names. The hash of an archive is different from a registry manifest digest. Publish immutable registry references only after checking them separately.

Review every byte source and compare with the [platform matrix](../DOWNLOADS.md), actual tested digests, [notices and source obligations](INVENTORY.md), support dates and known issues. Check for local user data, test certificates, private app packages and other unapproved content. Recognizing a filename cannot establish any of these properties. **Keep development media and private test kits private.**

For an approved set, the authorized release operator signs each ISO and VM image, then the reviewed `SHA256SUMS` bytes, with the Linux GPG key. Place each ASCII-armored detached signature at `<file>.asc` and publish `blasto-release-key.asc`. `scripts/sign-linux artifacts` writes those files and checks them against `LINUX_GPG_FINGERPRINT`. A missing credential stops the run. Rerun the full verification on an independent copy, supplying the expected tag and separately trusted release keyring. Follow every [release check](../DOWNLOADS.md) before publishing.

## Reproduce the signature test

With GnuPG, Python and `sqv` installed, run `python3 tests/check-download-index.py` as a normal build user. It creates two temporary test identities, signs a sample list and checks one file and the complete set. It exercises changed bytes, the wrong signer, a key from the download directory, missing signatures, changed metadata, an incomplete set and a wrong version. It removes the test keys on exit.

You can also pass explicit local file paths to repeat the signature and verification workflow without modifying those files. These test signatures stay in a temporary directory and confer no publication rights.
