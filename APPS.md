# Optional Blasto products

**The base OS installs offline.** On Desktop, every product starts on **Skip**. The console edition called Core is a base OS profile. Blasto Core is a separate product and service.

The [common application catalog](src/common-app.blasto) is independent of these products. It maps a fixed ID to a Debian package and, where applicable, the installed launcher. Its [policy checks](spec/apps-common-catalog.blastospec) cover 18 Desktop choices and six Core choices on each CPU. Looking up an offer never downloads software, signs anyone up or starts a service.

## What a selection means

| Choice | What happens |
| --- | --- |
| Skip all | Install the base OS with a [local login](INSTALL.md#local-sign-in). No service or download is required. |
| Add a link | Create a shortcut locally. Open it after sign-in to read about the product. This action installs no product. |
| Install a Blasto product | Require Blasto Core. Download the pinned installer and selected software on demand. This path is pending [delivery qualification](PLAN.md#before-item-1--optional-product-setup). |

The standard build offers links only. A Desktop build with [approved download metadata](#prepare-a-download-feed) also offers installation for the available products. It never loads a product from installation media. The former private ISO option is retired. A package request without a trusted download fails before disk changes. It never turns into a link automatically.

Every Blasto product is free. There is no license key, trial, invitation or subscription. The links open the product pages for [Vibe](https://blasto.dev/vibe/), [Bots](https://blasto.dev/bots/), [Pulse](https://blasto.dev/pulse/), [Command Center](https://blasto.dev/#command-center), [Node](https://blasto.dev/node/) and [Core](https://blasto.dev/core/). They carry no information about you or your computer. Model providers, Cloudflare or your database host may still charge you for their own services.

Setup never collects product passwords or payment details and sends nothing to Blasto Inc.

## Choose products in setup

In [Desktop setup](INSTALL.md), review the virtual disk and open **Optional Blasto products**. Choose each app or link individually, or skip the page. Choosing any installation requires a local administrator with a password. Core becomes required automatically and returns to your previous choice if you remove all the apps.

![GTK test with Vibe selected, links for Bots and Command Center and Blasto Core required](evidence/amd64/product-choices.png)

The [illustrated setup guide](https://raw.githubusercontent.com/blastoinc/os/main/evidence/amd64/Blasto-OS-Product-Setup.zip) includes 20 screens and a PDF in one ZIP. The examples use a test catalog and simulated service records. Standard media offer product links. App installation depends on approved releases for your CPU.

| Product | CLI ID | Available link |
| --- | --- | --- |
| Vibe | `vibe` | Product information |
| Bots | `bots` | Product information |
| Pulse | `pulse` | Product information |
| Command Center | `command-center` | Product information |
| Node | `node` | Product information |
| Blasto Core | `core` | Product information |

Preview product page links in the terminal. Omit all options to skip.

```sh
blasto-install --preview --link vibe --link command-center
blasto-install --link vibe --link command-center
```

On a Desktop build offering downloads, select Vibe and Pulse, and just the information link for Command Center.

```sh
blasto-install --preview --app vibe --app pulse --link command-center
blasto-install --app vibe --app pulse --link command-center
```

### Confirm services separately

![Test installation review with the full service list, an example transfer size and a separate decision after reboot](evidence/amd64/product-review.png)

1. **Review the disk and products.** The preview works offline. The installer shows the required service list and initial transfer size. You can cancel, change the selection or skip it. Choose `--app core` for Core alone.
2. **Confirm the OS installation.** Setup downloads only the pinned Stack Installer package and its required Debian libraries, checks the files and simulates the package plan before partitioning. If this fails, retry or skip products. There is no unattended service deployment during OS setup.
3. **Sign in as the local owner.** Open **Finish Blasto setup** from the app menu or run `blasto-products` in a terminal. Use `blasto-products --review` to view the selection without starting setup.
4. **Decide about the whole stack.** Stack Installer sets up Blasto Core, Bots, Pulse, Vibe and Command Center together. It needs no license key. This applies even if you picked one desktop app. Press Enter to leave everything pending. Type `SET UP SERVICES` to open the interactive installer. Review its sign-in, local or cloud destination and any costs there. Only agree to the changes you want.
5. **Confirm a saved installation.** Before starting a new installation, setup checks `blasto-stack show` as the local owner. If Stack Installer already has a saved installation, check privately that it is yours and the destination is correct. Type `USE SAVED SETUP` to reuse it or press Enter to stop. Setup checks again after confirmation or after `blasto-stack install` returns successfully. It discards all output because it can contain sign-in details. Opening a browser for a cloud sign-in alone leaves setup pending. A saved installation is a local record.
6. **Finish the selected clients.** Only the chosen desktop apps install. If a download fails, reopen setup and type `INSTALL APPS` to retry missing apps. Setup rechecks the saved result first, including after rollback. It will never provision services again on a client retry.

If you see **Core setup pending**, check the original service installation privately as the same owner. Do not share the output of `blasto-stack show`. A missing result can mean an unfinished setup, a different user profile or an older installer. If an earlier deployment might still exist, recover its saved state before authorizing new infrastructure or charges. After a browser handoff with no installation, reopen **Finish Blasto setup** and confirm the full service list again. If the OS already has a retry record but Stack Installer lacks a result, finish or restore the original installation in Stack Installer first. Reopen the OS guide to retry. The base OS stays usable offline.

If setup asks you to review a build, run `dpkg-query -W -f='${Version} ${Architecture} ${Installed-Size}\n' node-desktop` with the package named in the message. Two builds can reuse a version. Setup checks the installed CPU, version and size of Stack Installer and the selected clients. A mismatch stops setup before provisioning or downloading clients. It never replaces a conflicting package automatically. Debian runtime libraries can receive separate security updates. These metadata checks can detect a conflict but cannot prove that installed files match. Setup verifies each downloaded archive against the catalog’s SHA-256 digest.

After a service error or interruption, inspect progress in Stack Installer before retrying. A partial deployment can outlive the VM. A successful run records a digest of the chosen release metadata on the separate home volume. It prevents automatic provisioning after a client failure or OS rollback. It contains no credentials and does not prove service health. Restoring a system checkpoint does not reverse cloud changes.

## Delivery requirements

1. Keep every Blasto application, Core, Stack Installer, service image and AI component out of installation media, VM downloads and container images. The [media checks](scripts/media-apps) reject the legacy build flag, extra archives and unexpected media files. The [base audit](live/audit.py) checks package records in the manifest and the disk. Build from a clean, verified source. These checks cannot detect arbitrary renamed binaries on a modified disk.
2. Use [Blasto Stack Installer](https://github.com/blastoinc/stack-installer) on demand to set up Core and the service components needed for AI. Download it only for a confirmed selection. Require signed packages for distribution. For [private developer testing](#unsigned-development-only), allow explicitly approved, checksum-pinned packages for the correct CPU. Never put the installer on the ISO.
3. Explain the required services before consent. Let people choose desktop clients individually. Show the full service stack and obtain separate consent before running Stack Installer. Declining the services leaves the base usable and the clients uninstalled. A download, link or installer launch cannot prove Core setup succeeded. A failed or cancelled operation must leave the base usable.
4. Never require a license key, trial, invitation or payment. The [AI checklist](docs/ai/README.md) stays on hold until the non-AI prerequisites are complete.

## Verify a published Debian package

Before preparing an installation feed, test one published version from an unprivileged Linux build account. Use a trusted public keyring authorized for that product. Confirm its fingerprint with the publisher through a separate channel. Never use a certificate from the download as its own proof of identity.

```sh
scripts/check-product-release amd64 node 1.0.0 --keyring /path/to/authorized-publisher.pgp
```

Choose `amd64` or `arm64`. For the product use `core` for Stack Installer, or choose `vibe`, `bots`, `pulse`, `node` or `command-center`. Supply the approved release number for that product. The example shows the command format. A release can be missing on either CPU.

The [checker](release/product_release.py) reads the version tag on [GitHub Releases](https://github.com/blastoinc), such as `https://github.com/blastoinc/node-desktop/releases/download/v1.0.0/`. It sends no credentials, so the product repository must be public. It authenticates `SHA256SUMS` with `SHA256SUMS.asc` before selecting the package and signature. It checks both digests and the package signature before reading Debian metadata. The package must match the product, CPU and version. Stack Installer must contain the expected root-owned command. GitHub answers each download with one HTTPS redirect to `release-assets.githubusercontent.com`. The checker follows exactly that redirect. Any other host, port, protocol or second redirect stops the check, and so does an unsigned file. It uses a temporary folder and removes the downloads when it finishes.

Choose the versioned file even when the release also advertises a generic download. For example, the [Node 1.0.5 manifest](https://github.com/blastoinc/node-desktop/releases/tag/v1.0.5) lists the same digest for `Blasto-Node-1.0.5-amd64.deb` and `Blasto-Node-linux-x64.deb`. Only the versioned name has a listed `.asc` file. The checker requires exactly one package ending in the selected CPU suffix, the requested version in that filename and the signature for that exact name. It stops on ambiguity, even if both digests match.

Record the product, version, CPU, date and SHA-256 for each pass. A missing file leaves that product and CPU unverified. The build host can use an HTTPS proxy. Check the installer separately against the approved [download feed](#prepare-a-download-feed) in a fresh VM. A build host pass cannot establish guest connectivity. The command never executes a product.

### Compare the installer catalog with published releases

Run this check as an unprivileged build user before distributing a [download feed](#prepare-a-download-feed). Use a trusted local `products.json` and a separate public keyring. Confirm that every key in it is authorized to sign every product you plan to check.

```sh
scripts/check-product-catalog amd64 out/delivery-amd64/products.json \
  --keyring /path/to/authorized-publishers.pgp --require-all
```

Repeat with `arm64` and its own catalog. Use `--require-all` for Stack Installer and all five clients. Omit the flag for a smaller feed. The [checker](release/product_catalog_check.py) requires Stack Installer in every catalog. It refuses unsigned development catalogs and unsupported release numbers before downloading anything.

The command checks Stack Installer first, then each listed client at the exact version specified in the catalog. For each package it follows the [GitHub Releases verification procedure](#verify-a-published-debian-package) and discards the temporary downloads. A change in CPU, version, SHA-256 digest, download size, installed size or tracked library dependencies stops the check. Results appear only when all listed products match. Record the date, CPU, versions and digests with the private build results.

This comparison leaves the catalog’s delivery URL and Debian libraries untested. Use the [isolated guest procedure](#exercise-the-whole-flow-in-an-isolated-vm) to test downloads, separate service consent, setup and recovery from an outage. The checker never installs or runs the products.

## Check private product installers

The following procedure verifies a proposed desktop client delivery on the build host. It never adds software to an OS build. Keep private input, keys and staging output outside Git. Obtain the trusted public certificate independently of the packages.

1. Obtain approved Debian packages for one CPU. Place each package in a new private folder. Use names such as `vibe-desktop_amd64.deb` or `command-center-desktop_arm64.deb`. The package name in Debian control data must match the portion before the underscore and the architecture must match the target. These are file conventions, not a list of available releases.
2. Supply a detached OpenPGP signature named like `vibe-desktop_amd64.deb.asc` alongside each package. Another supported format is a single clear-signed `InRelease` containing one lowercase SHA-256, two spaces and the exact filename per line. With a signed list only the named packages are copied.
3. Run the staging command. Replace the example paths with the approved bundle and independently managed public certificate.

```sh
scripts/stage-stack amd64 /path/to/approved-apps --keyring /path/to/trusted/publisher.pgp
```

The command verifies signatures with `sqv`, verifies the copied files again and checks both metadata and complete data archive readability with `dpkg-deb` before publishing a new `out/apps-amd64/` directory. Use `arm64` for an ARM64 bundle. Existing output is left alone. No package script runs on the build host. Staging is a local preparation step. A shipping release still requires verified media, license review, per-CPU dependency checks and direct tests.

## Prepare a download feed

**Publisher workflow.** Use approved Linux releases for one CPU. [Stack Installer](https://github.com/blastoinc/stack-installer) supplies the interactive setup for Blasto Core. Obtain its Debian package and detached OpenPGP signature through an authorized distribution channel. Name the two files `stack-installer_amd64.deb` and `stack-installer_amd64.deb.asc` in the approved folder. Renaming the pair must preserve their contents. Include only the approved desktop clients in that folder. A [signed checksum list](#check-private-product-installers) can also authenticate the complete set.

Use a keyring you verified independently. Include only keys authorized to sign all of these packages. Run these commands in a clean checkout, replacing the example paths and the reserved example URL. Use `arm64` throughout for the other CPU.

```sh
scripts/fetch
scripts/cache-app-runtime amd64
scripts/stage-stack amd64 /path/to/approved --keyring /path/to/authorized-publishers.pgp
scripts/product-feed amd64 --keyring /path/to/authorized-publishers.pgp \
  --url https://packages.example.invalid/release/amd64
```

The [feed builder](vm/product_catalog.py) verifies each signature or signed checksum, package, CPU and archive. It obtains required copies of libnotify4 and libnss3 from the local Debian cache and verifies them against pinned, signed Debian metadata. An app-only set, a missing library, an unexpected architecture or an existing destination stops the build. Keep the private inputs and certificate outside the download directory.

`out/delivery-amd64/downloads/` contains only the requested release inputs named by SHA-256. `out/delivery-amd64/products.json` records the approved origin, versions, lengths, installed sizes, library requirements and digests. The script does not upload files or change any ISO. Review the [redistribution terms](THIRD_PARTY_LICENSES.md), notices, sources and release authorization for the downloads separately. Never publish CI fixtures or a commercial release without authorization.

Use an immutable HTTPS directory with no redirects, URL parameters or embedded credentials. The [download client](apps/product_feed.py) sends only the digest filename under that directory. It enforces time and size limits and verifies the entire package before installation. A product mirror cannot provide its own new trust key or change the approved version.

### Check every client combination

On the Linux build host, add `--check-desktop` to the feed command to check dependencies before the delivery directory appears. Build and shut down a clean Desktop guest for the same CPU first. Run `scripts/manifest amd64 desktop` after a successful build if its manifest is missing. Use the same trusted checkout, publisher keyring and inputs as in the preceding workflow. Allow enough temporary space for the guest filesystem and archives.

```sh
scripts/product-feed amd64 --check-desktop --keyring /path/to/authorized-publishers.pgp \
  --url https://packages.example.invalid/release/amd64
```

The [offline check](vm/product_matrix.py) locks the local build, verifies its manifest and reads the package database without mounting the guest disk. It requires a clean baseline without the packages and runtime libraries being staged. APT first simulates Stack Installer and its Debian libraries. The check then models that installation in a temporary database and tries each combination of the available clients. Five clients give 31 combinations. A missing dependency or a conflict stops staging, even if each app works on its own.

This is a build-host simulation. It does not run package scripts, test upgrades, start services or check accounts. It cannot predict system changes made later by the user or by Stack Installer. Keep the checks and consent prompts on the actual device. The same option works with the [private development workflow](#unsigned-development-only) and keeps its separate warning and checksum requirements.

### Configure the Desktop build

After the approved files are available at their digest URLs, use the same verified publisher keyring and HTTPS directory to build a new image.

```sh
BLASTO_PRODUCT_URL=https://packages.example.invalid/release/amd64 \
BLASTO_PRODUCT_TRUST=/path/to/authorized-publishers.pgp \
  scripts/build-iso amd64 desktop
```

The [metadata step](scripts/media-products) rechecks the staged packages, including the root-owned executable `/usr/bin/blasto-stack`. It writes a small catalog into the live installer. The VM trusts this catalog via the verified image. Changing a release or origin requires rebuilding the image. There is no runtime field for an arbitrary URL, keyring or local package. No production publisher or endpoint ships by default.

## Unsigned development only

> [!WARNING]
> **UNSIGNED DEVELOPMENT BUILD**
> These optional packages can run code as administrator. A checksum confirms which bytes the builder approved. It cannot establish who published them. Use an isolated, disposable VM with test data and no production credentials. Keep these builds private.

![Unsigned warning and disabled approval button in the graphical installer](evidence/amd64/unsigned-development.png)

The developer option applies only to Blasto downloads. Debian repository verification, OS release signing and standard preview checks still apply. Start on **Skip**. The graphical installer displays this warning after you choose a product. Check **I accept the risk of unsigned Blasto packages** and choose **Allow unsigned build** to continue. **Back** clears your approval and lets you skip the products. The terminal asks for `DEV` before the usual disk confirmation. Press Enter to cancel. A preview makes no requests.

The warning appears again before service setup and on retries. Approving unsigned packages gives no permission to deploy services or bypass Blasto Core. The full stack requires [its own decision](#confirm-services-separately) after login.

### Build with private development packages

Use a fresh working directory. Choose a known build and review its origin and checksums independently. When a CI job supplies a digest for a ZIP, verify the ZIP first, then record the digest of the **extracted Debian package**. Use a separate approved list. Never accept the package server's checksum as proof of origin.

1. Put only regular `.deb` files in `out/development-apps-amd64/`. Include `stack-installer_amd64.deb` and the desired clients from the [feed conventions](#prepare-a-download-feed). Keep signatures and signed inputs separate.
2. Outside that directory, prepare a private SHA256SUMS file with one lowercase SHA-256 digest, two spaces and the exact filename per line. Include every package once. Do not include paths. Each filename must match its Debian package and CPU.
3. Replace the sample paths and URL below. Use `arm64` throughout for ARM64 packages. The address must serve the exact approved files over HTTPS without redirects.

```sh
scripts/fetch
scripts/cache-app-runtime amd64
pins=/absolute/private/approved-amd64.sha256
url=https://packages.example.invalid/development/amd64
scripts/product-feed amd64 --development-pins "$pins" --url "$url"
```

Keep the generated `out/delivery-amd64/downloads/` on the private test server. The script never uploads files. Once those files are available under `$url`, build with the same inputs.

```sh
BLASTO_PRODUCT_URL="$url" BLASTO_PRODUCT_DEV_PINS="$pins" \
  scripts/build-iso amd64 desktop
```

The build checks the package set again and records only download metadata in the installer. A distinct catalog version requires the development marker, including in the installed copy. The live installer has no runtime switch for an arbitrary URL or digest. Never set `BLASTO_PRODUCT_TRUST` alongside `BLASTO_PRODUCT_DEV_PINS`. A signature failure stops the signed build.

## Tests

Install the host tools listed in [Build](BUILD.md#host-prerequisites) and [Install](INSTALL.md#reproduce-the-checks), including APT, dpkg, sqv, desktop-file-utils and xdg-utils.

```sh
scripts/check
python3 tests/check-apps.py
python3 tests/check-product-feed.py
python3 tests/check-setup.py
xvfb-run -a /usr/bin/python3 tests/installer-ui.py
```

The tests cover mixed choices, skip, cancellation, signatures, modified packages, wrong CPU, missing dependencies, low space and recovery. A local browser substitute records the exact URL handed to `xdg-open` and exercises a failed handoff. No account is created.

The [GTK test](tests/installer-ui.py) simulates a catalog with all five clients. It checks the Core requirement for all 32 subsets and the product page link for Core. It reviews the service list before confirmation, goes back to remove a client and checks that a link alone leaves offline setup available. No real package, signup or service is used in this check.

The HTTPS test requires OpenSSL, curl and a temporary loopback listener. It generates a disposable certificate and tests valid downloads, untrusted TLS, modified files and a missing object. The signed fixtures use an inert CLI simulator and data-only clients. No account or service is involved.

### Exercise the whole flow in an isolated VM

Use a fresh checkout per CPU with the [build tools](BUILD.md#host-prerequisites), a regular user, OpenSSL and QEMU. The following example uses a reserved guest IP. It makes no downloads from a product publisher and provisions no service. Debian and build dependencies still require access to their normal sources.

```sh
arch=amd64
scripts/build-iso "$arch" core
tests/prepare-app-fixture "$arch" --downloads
python3 tests/guest_products.py "$arch"
scripts/cache-app-runtime "$arch"
key="$PWD/tests/fixtures/apps/feed-publisher.asc"
url=https://10.0.2.100:9443/test
scripts/product-feed "$arch" --keyring "$key" --url "$url"
BLASTO_PRODUCT_URL="$url" BLASTO_PRODUCT_TRUST="$key" \
BLASTO_PRODUCT_TEST_CA="$PWD/out/fixture-tls-$arch/server.pem" \
  scripts/build-iso "$arch" desktop
python3 tests/install-vm.py "$arch" --profile desktop --fixture-apps --timeout 4800
```

For the graphical Docker combination, set `arch=arm64`, add `BLASTO_INCLUDE_DOCKER=1` to the Desktop build environment and append `--gui --install-docker` to the last command. Run these tests in disposable directories. The test certificate lasts two days. Keep the temporary private key and disk private. Never distribute the test ISO. The test uses a restricted QEMU adapter and verifies the exact HTTPS request sequence. It declines consent, cancels the simulated installer and checks that a simulated browser handoff with exit status zero leaves no receipt and downloads no client. It then verifies the saved result, interrupts a client download and restores the initial Btrfs checkpoint. It also tests declining and then confirming reuse of a saved installation after an interrupted OS record. It checks that retries after the selected clients are installed make no further requests, both before and after recovery.

To exercise the warning with **unsigned fixtures**, use another clean checkout. From the preceding example keep the Core build, TLS fixture, cache step and test URL. Replace the package preparation, feed, Desktop build and VM invocation with the following commands.

```sh
tests/prepare-app-fixture "$arch" --development-downloads
pins="$PWD/out/fixture-$arch.sha256"
scripts/product-feed "$arch" --development-pins "$pins" --url "$url"
BLASTO_PRODUCT_URL="$url" BLASTO_PRODUCT_DEV_PINS="$pins" \
BLASTO_PRODUCT_TEST_CA="$PWD/out/fixture-tls-$arch/server.pem" \
  scripts/build-iso "$arch" desktop
python3 tests/install-vm.py "$arch" --profile desktop --fixture-apps --recover --timeout 4800
```

Append `--gui` for the GTK warning and consent test. These commands create a simulator and data-only packages for the isolated guest.

### Test an unavailable installer

Prepare either the signed or unsigned fixture in a clean build. For the final command use `python3 tests/install-vm.py "$arch" --profile desktop --fixture-outage --timeout 4800`. Append `--gui` to exercise the same failures and offline fallback in GTK.

Both paths select Vibe twice. The test service withholds Stack Installer on the first attempt and serves an altered copy of the same size on the second. Each attempt with unsigned packages requires fresh development approval. After each failure the installer must report that the disk is unchanged. The test verifies zero writes and zero discards on the blank target. GTK also checks that **Review setup again** clears the previous choices.

The test skips all products, installs the base system on that same disk, removes the virtual network adapter and checks for leftover product tools. It repeats the checks after an offline rollback. These fixtures cannot activate accounts.

Earlier [private startup tests](RESULTS.md#private-amd64-application-startup) used a retired packaging path. Repeat installation, cancellation, login and rollback over the on-demand path before release.

### Verify the installed browser

Rebuild the Desktop disk if it predates the LXQt `qtxdg-tools` dependency. With a Core recovery ISO and a freshly built Desktop ISO, run each example in its own build tree with a new test disk.

```sh
python3 tests/install-vm.py amd64 --profile desktop --test-product-link vibe
python3 tests/install-vm.py arm64 --profile desktop --test-product-link bots
```

The test signs in as a local owner, opens the actual installed menu entry through the desktop launcher and checks that a new Firefox window belongs to that user and receives the selected URL. Inside the disposable VM, it selects and copies the address from the foreground Firefox window and requires an exact match. The clipboard contents stay inside the VM. It repeats after Btrfs rollback. Both runs have only a loopback interface. The page cannot load. The browser can be changed in desktop settings after installation.

### Check public trial pages

This check is gone. Blasto products are free and have no trial or signup pages. Earlier [results](RESULTS.md) still link here.
