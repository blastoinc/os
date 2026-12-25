# Sign Blasto OS Linux releases

A signature lets someone check who made an ISO, VM image or APT index and that nobody changed it. Ordinary local builds stay unsigned and need no credentials. A release signing run fails closed when the Linux GPG settings are missing. It never ships unsigned release artifacts.

## Settings

Use the same names as the other Blasto Linux releases.

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `LINUX_GPG_PRIVATE_KEY` | The exported signing key, including its `BEGIN` and `END` lines |
| Secret | `LINUX_GPG_PASSPHRASE` | The passphrase for the key |
| Variable | `LINUX_GPG_FINGERPRINT` | The full 40-character fingerprint of the **main** key |

Store the secrets and the fingerprint in the `blasto-linux-signing` GitHub environment. Limit that environment to `main`. Publish the fingerprint through a trusted channel before the first signed release. A key downloaded next to an ISO cannot prove who made it.

## What gets signed

`scripts/sign-linux` reads the three settings, imports the key into a private GnuPG home and checks the fingerprint.

| Command | Result |
| --- | --- |
| `scripts/sign-linux check` | Confirms every setting is present |
| `scripts/sign-linux artifacts <dir>` | Detached armored signatures for each ISO and VM image, `SHA256SUMS`, `SHA256SUMS.asc` and `blasto-release-key.asc` |
| `scripts/sign-linux verify <dir>` | Checks those signatures against `LINUX_GPG_FINGERPRINT` |
| `scripts/sign-linux apt <Release>` | Writes `InRelease`, `Release.gpg` and `blasto-release-key.asc` |
| `scripts/sign-linux verify-apt <Release>` | Checks the APT signatures against the same fingerprint |

ISO and VM names follow the [download list](../release/DOWNLOADS.md): `blasto-core-*` and `blasto-desktop-*` with `.iso`, `.qcow2`, `.vmdk`, `.vdi` or `.vhdx`.

## Local signing

```sh
scripts/sign-linux check
scripts/sign-linux artifacts out/release
scripts/sign-linux verify out/release
scripts/apt-channel prepare > out/Release
scripts/apt-channel check out/Release
scripts/sign-linux apt out/Release
scripts/apt-channel assemble --inrelease out/InRelease --release-gpg out/Release.gpg \
    --keyring /trusted/blasto-archive.pgp
```

Keep an independently obtained public keyring for `assemble` and for [download verification](../release/DOWNLOADS.md). Compare its fingerprint with the published value.

## GitHub Actions

[Test Blasto OS](../.github/workflows/ci.yml) runs on pull requests with no signing secrets. It uses a throwaway key for the signing tests.

[Sign Blasto OS release](../.github/workflows/release.yml) is a manual signing run. It downloads the unsigned ISO and VM images from an earlier workflow run, then checks the environment settings. If one setting is missing, the job fails and names the setting. It uploads signed files as a workflow artifact. It does not publish a GitHub Release.

## Check a download

Import the public key and compare the fingerprint with the published value. Then verify the checksum signature and the files.

```sh
gpg --import blasto-release-key.asc
gpg --fingerprint
gpg --verify SHA256SUMS.asc SHA256SUMS
gpg --verify blasto-desktop-amd64.iso.asc blasto-desktop-amd64.iso
sha256sum --check --strict SHA256SUMS
```

APT clients use the same key through `Signed-By` after `InRelease` or `Release.gpg` is in place. See the [APT channel guide](../release/README.md).

## Offline tests

```sh
python3 tests/check-linux-signing.py
python3 tests/check-download-index.py
python3 tests/check-channel.py
```

These tests create temporary keys and need no production credentials.
