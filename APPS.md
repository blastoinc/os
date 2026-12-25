# Optional Blasto products

Choose apps individually in the graphical or terminal installer on the Desktop ISO. The base OS installs offline with a [local login](INSTALL.md#local-sign-in). No online account is required. All products start on **Skip**. The [roadmap](PLAN.md#before-item-1--optional-product-setup) requires product and trial qualification before AI item 1.

**Development preview.** Standard builds contain no commercial software. They offer optional menu links. An authorized packager can include signed apps on private media. [Verified results](RESULTS.md#optional-products) distinguish installation tests from product approval. No trial rights ship in this source tree.

![Product choices at their defaults on the ARM64 QEMU test desktop](evidence/arm64/products.png)

## What a selection means

| Choice | Result |
| --- | --- |
| Skip | No package, link, service call or enrollment. This is the default for every product. |
| Install app | Request one signed native desktop package matching the guest CPU. Reject missing packages, dependency problems and unknown CPU types. |
| Add a link | Create a clearly named menu entry for the product or trial page. Open it only when the user chooses it. This installs no app. |

The package allowlist covers Vibe, Bots, Pulse, Command Center and Node. Blasto Core has a product information page. Deploying a Core server requires separate configuration and permissions. Desktop choices are unavailable on the console-only Core edition.

Trial pages for [Vibe](https://blasto.dev/trial/?plan=vibe), [Bots](https://blasto.dev/trial/?plan=bots) and [Pulse](https://blasto.dev/trial/?plan=pulse) send only the selected product ID. [Command Center](https://blasto.dev/#command-center), [Node](https://blasto.dev/node/) and [Core](https://blasto.dev/core/) link to product information. The [trial service](https://blasto.dev/trial/) owns the available plans, invitation requirements, eligibility, start time, duration, expiry and billing. Never grant access based on a local clock, snapshot, selection file or a fixed number of days. Restoring an OS snapshot cannot reset a trial.

Installation must work without signing up. Visiting a page is separate from accepting a trial. Setup never collects product passwords, payment details or invitation codes. If signup fails, retry from the app menu. The OS keeps working.

## Choose products in setup

In [Desktop setup](INSTALL.md), review the virtual disk, then open **Optional Blasto products**. Choose one action per row. Use the separate trial checkbox to add a general signup link, including when you select an app to install. Review the summary, go back to change it, or cancel. The installer checks dependencies and space before changing the disk. A missing or invalid bundle leaves the base OS and links available.

| Product | CLI ID | Available link |
| --- | --- | --- |
| Vibe | `vibe` | Trial signup |
| Bots | `bots` | Trial signup |
| Pulse | `pulse` | Trial signup |
| Command Center | `command-center` | Product information |
| Node | `node` | Product information |
| Blasto Core | `core` | Product information only |

Run `blasto-install --preview` to see which packages the ISO offers. The first example below works on standard Desktop media. The last two commands require signed Vibe and Bots packages. Review the preview before repeating the same choices without `--preview`. No command installs to disk until you enter the matching disk phrase.

```sh
blasto-install --preview --link vibe --link command-center --trial
blasto-install --preview --app vibe --app bots --link command-center --trial
blasto-install --app vibe --app bots --link command-center --trial
```

The [native selection policy](src/app-choice.blasto) checks the action, product, edition and CPU. The [installer](installer/products.py) simulates an offline APT transaction against the immutable base and checks available space. If an app requires an unavailable dependency, change the selection or skip it. Setup follows APT’s unpack and configuration order. It configures required pre-dependencies before unpacking the apps that need them. It installs selected packages and necessary bundled libraries into the new root before taking the first Btrfs checkpoint. A package failure after partitioning stops setup. Use another fresh disk for a retry.

After reboot, look for the selected entries in the app menu. The **Blasto trial signup** shortcut opens the service in the default browser. You need a network connection only to visit the service. The installer never opens it automatically.

## Prepare a trusted private package bundle

Use a Linux build account and the [build prerequisites](BUILD.md#host-prerequisites). Keep product packages, signing keys and private build output out of Git. Verify the publisher certificate fingerprint through an independent trusted channel. Use a dedicated public keyring that contains only publishers authorized to install software as root. Never use a key offered by the package download itself.

1. Obtain approved Debian packages for one CPU. Place each package in a new private folder. Use names such as `vibe-desktop_amd64.deb` or `command-center-desktop_arm64.deb`. The package name in Debian control data must match the portion before the underscore and the architecture must match the target. These are file conventions, not a list of available releases.
2. Supply a detached OpenPGP signature named like `vibe-desktop_amd64.deb.asc` alongside each package. Another supported format is a single clear-signed `InRelease` containing one lowercase SHA-256, two spaces and the exact filename per line. With a signed list only the named packages are copied.
3. Run the staging command. Replace the example paths with the approved bundle and independently managed public certificate.

```sh
scripts/stage-stack amd64 /path/to/approved-apps --keyring /path/to/trusted/publisher.pgp
```

The command verifies signatures with `sqv`, verifies the copied files again and checks both metadata and complete data archive readability with `dpkg-deb` before publishing a new `out/apps-amd64/` directory. Use `arm64` for an ARM64 bundle. Existing output is left alone. No package script runs on the build host. Staging is a local preparation step. A shipping release still requires verified media, license review, per-CPU dependency checks and direct tests.

For a new Desktop build, pass the same independently managed public certificate for this command only. The builder fetches matching optional Debian libraries using the pinned, signed package index. It verifies the product bundle a second time while building the ISO.

```sh
BLASTO_APP_KEYRING=/path/to/trusted/publisher.pgp scripts/build-iso amd64 desktop
```

If the underlying Desktop image was built already, run `scripts/fetch`, `scripts/cache-app-runtime amd64` and `BLASTO_APP_KEYRING=/path/to/trusted/publisher.pgp scripts/iso amd64 desktop` with no existing ISO at the destination. Build Core for recovery separately without this variable. Use a clean local checkout for each build.

Only trust media from an authorized builder. A certificate carried on an unsigned ISO cannot establish the origin of that ISO. The installer rechecks signatures and hashes from read-only media. Package installation disables normal service startup and uses an isolated network namespace. Debian maintainer scripts run with root privileges. Approve the publisher and packages before building.

## Tests

Install the host tools listed in [Build](BUILD.md#host-prerequisites) and [Install](INSTALL.md#reproduce-the-checks), including APT, dpkg, sqv, desktop-file-utils and xdg-utils.

```sh
scripts/check
python3 tests/check-apps.py
python3 tests/check-setup.py
xvfb-run -a /usr/bin/python3 tests/installer-ui.py
```

The tests cover mixed choices, skip, cancellation, signatures, modified packages, wrong CPU, missing dependencies, low space and recovery. A local browser substitute records the exact URL handed to `xdg-open` and exercises a failed handoff. No account is created.

To test an end-to-end installation, start with a clean build tree. These commands use data-only test packages and a public test certificate. Never distribute these ISOs or mix test certificates with trusted publisher keys.

```sh
tests/prepare-app-fixture amd64
scripts/build-iso amd64 core
BLASTO_APP_KEYRING="$PWD/tests/fixtures/apps/publisher.asc" scripts/build-iso amd64 desktop
python3 tests/install-vm.py amd64 --profile desktop --gui --fixture-apps --recover
```

Repeat with `arm64` and use a separate fresh target without `--gui` for terminal setup. The guest has no network adapter. Check the expected packages, absent packages, signup and information links after installation and again after restoring the checkpoint. See the [separate private amd64 results](RESULTS.md#private-amd64-application-startup) for app startup. Production packages on each CPU and signup, eligibility and expiry with a service test account still need verification.

### Check public trial pages

An optional check on a Linux build host reads the public catalog and the general, Vibe, Bots and Pulse signup pages. Run it as a regular user after building the native policy with `scripts/check`.

```sh
python3 tests/trial_service.py --public-pages
```

The [check](tests/trial_service.py) makes five HTTPS GET requests to `blasto.dev` with no credentials, cookies, redirects or form submissions. It compares native URLs before making requests and requires the expected product IDs and a plan selector on each page. It reports a fallback response and any service default at the time of the check. The OS never uses this observation to choose trial terms. An unavailable page makes this test incomplete. It has no effect on installation.

A successful check establishes only that public links and catalog entries exist. It does not run the site's JavaScript or confirm plan preselection. Use an approved non-billable test account to check invitation handling, selection, service refusal, cancellation, eligibility and expiry before and after system recovery. Keep account details and invitation codes out of test logs.
