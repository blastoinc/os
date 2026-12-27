# Sign Blasto OS releases

A signature lets someone check who made an ISO, VM image, APT index or Windows setup program and that nobody changed it. Ordinary local builds stay unsigned and need no credentials. Pull request and CI checks also stay unsigned. A release signing run fails closed when a required setting is missing. It never ships unsigned release artifacts.

Store every setting as a repository secret or variable under **Settings → Secrets and variables → Actions**. This repository does not use GitHub environments.

## Linux settings

Use the same names as the other Blasto Linux releases.

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `LINUX_GPG_PRIVATE_KEY` | The exported signing key, including its `BEGIN` and `END` lines |
| Secret | `LINUX_GPG_PASSPHRASE` | The passphrase for the key |
| Variable | `LINUX_GPG_FINGERPRINT` | The full 40-character fingerprint of the **main** key |

Publish the fingerprint through a trusted channel before the first signed release. A key downloaded next to an ISO cannot prove who made it.

## Windows settings

Windows release signing uses Azure Artifact Signing and GitHub OIDC. Azure keeps the private key. GitHub requests a short-lived token. No certificate file or Azure password is stored in GitHub.

| Kind | Name | Value |
| --- | --- | --- |
| Variable | `AZURE_CLIENT_ID` | Application (client) ID of the Entra app |
| Variable | `AZURE_TENANT_ID` | Directory (tenant) ID of the Entra app |
| Variable | `AZURE_SUBSCRIPTION_ID` | Subscription of the signing account |
| Variable | `AZURE_SIGNING_ENDPOINT` | Account URI, such as `https://eus.codesigning.azure.net` |
| Variable | `AZURE_SIGNING_ACCOUNT` | Name of the signing account |
| Variable | `AZURE_CERTIFICATE_PROFILE` | Name of the Public Trust profile |
| Secret | `AZURE_SIGNER_NAME` | Optional. Exact certificate publisher name, without `CN=` |

The six Azure identifiers are repository variables only. `AZURE_SIGNER_NAME` is an optional secret. If it is set, verification requires an exact publisher match. If it is unset, verification requires a non-empty publisher from the signed binary.

Add a federated credential on the Entra app so this repository can sign in:

| Field | Value |
| --- | --- |
| Issuer | `https://token.actions.githubusercontent.com` |
| Subject | `repo:blastoinc@372207722/os@1510711918:ref:refs/heads/main` |
| Audience | `api://AzureADTokenExchange` |

Add a second credential with subject `repo:blastoinc@372207722/os@1510711918:ref:refs/tags/v*` only if Azure accepts that pattern. Otherwise add one credential for each release tag that must sign. Grant the app **Artifact Signing Certificate Profile Signer** on the selected profile.

## What gets signed

`scripts/sign-linux` reads the three Linux settings, imports the key into a private GnuPG home and checks the fingerprint.

| Command | Result |
| --- | --- |
| `scripts/sign-linux check` | Confirms every Linux setting is present |
| `scripts/sign-linux artifacts <dir>` | Detached armored signatures for each ISO and VM image, `SHA256SUMS`, `SHA256SUMS.asc` and `blasto-release-key.asc` |
| `scripts/sign-linux verify <dir>` | Checks those signatures against `LINUX_GPG_FINGERPRINT` |
| `scripts/sign-linux apt <Release>` | Writes `InRelease`, `Release.gpg` and `blasto-release-key.asc` |
| `scripts/sign-linux verify-apt <Release>` | Checks the APT signatures against the same fingerprint |

ISO and VM names follow the [download list](../release/DOWNLOADS.md): `blasto-core-*` and `blasto-desktop-*` with `.iso`, `.qcow2`, `.vmdk`, `.vdi` or `.vhdx`.

Windows release signing builds `BlastoSetup.exe`, signs it with SHA256, adds an RFC3161 timestamp from `http://timestamp.acs.microsoft.com` with a SHA256 timestamp digest, then checks the file with `Get-AuthenticodeSignature`. The signature must be `Valid`, a timestamp must be present, and the publisher must pass the check above.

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

### Retry a local signing run

Run the same command again to verify an already signed set. The tool leaves valid files in place. Images and APT metadata may share the same folder and identical publisher key. For a new build or a partial set, prepare a fresh directory with the unsigned inputs and any reviewed checksums. Keep the old folder until verification succeeds.

Signing uses a private directory on the same filesystem. It checks the output before linking each file into place. Choose a local Linux filesystem with hard links and directory locking. A failed retry preserves earlier signatures. An interruption during publication can leave an incomplete set, so run the matching verification command before sharing any release.

Keep an independently obtained public keyring for `assemble` and for [download verification](../release/DOWNLOADS.md). Compare its fingerprint with the published value.

Local Windows builds stay unsigned. Azure signing runs only in the release workflow.

## GitHub Actions

[Test Blasto OS](../.github/workflows/ci.yml) runs on pull requests with no signing secrets. It uses a throwaway key for the Linux signing tests. The Windows CI job builds `BlastoSetup.exe` and leaves that file unsigned. A separate step signs a temporary copy with a throwaway certificate and checks `Get-AuthenticodeSignature` for a valid timestamped signature, an unset or matching publisher, an unexpected publisher, a missing timestamp and an unsigned file.

[Sign Blasto OS release](../.github/workflows/release.yml) signs release files. A manual run from `main` downloads the unsigned ISO and VM images from an earlier workflow run, then checks the Linux settings. A dispatch from any other ref fails before Linux credentials are used. The same workflow builds and signs `BlastoSetup.exe` on `main` or a `v*` tag. If one required setting is missing, the job fails and names the setting. It uploads signed files as a workflow artifact. It does not publish a GitHub Release.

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

On Windows, check the setup program in PowerShell. `Status` must be `Valid`, a timestamp must be present, and the certificate must name the publisher.

```powershell
Get-AuthenticodeSignature .\BlastoSetup.exe | Format-List Status, SignerCertificate, TimeStamperCertificate
```

## Offline tests

```sh
python3 tests/check-linux-signing.py
python3 tests/check-windows-signing.py
python3 tests/check-download-index.py
python3 tests/check-channel.py
```

These tests create temporary keys or fixture values and need no production credentials.
