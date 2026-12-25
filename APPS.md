# Optional Blasto products

**The base OS installs offline.** On Desktop, every product starts on **Skip**. The console edition called Core is a base OS profile. Blasto Core is a separate product and service.

## What a selection means

| Choice | What happens |
| --- | --- |
| Skip all | Install the base OS with a [local login](INSTALL.md#local-sign-in). No service or download is required. |
| Add a link | Create a shortcut locally. Open it after sign-in to visit the service. This action installs no product and starts no trial. |
| Install a Blasto product | Require Blasto Core. Download the verified installer and selected software on demand. This path is pending [delivery qualification](PLAN.md#before-item-1--optional-product-setup). |

The current ISO offers links only. It never loads a product from installation media. The former private ISO option is retired. A package request without a trusted download fails before disk changes. It never turns into a link automatically.

Trial pages for [Vibe](https://blasto.dev/trial/?plan=vibe), [Bots](https://blasto.dev/trial/?plan=bots) and [Pulse](https://blasto.dev/trial/?plan=pulse) send only the selected product ID. [Command Center](https://blasto.dev/#command-center), [Node](https://blasto.dev/node/) and [Core](https://blasto.dev/core/) link to product information. The [trial service](https://blasto.dev/trial/) owns the available plans, invitation requirements, eligibility, start time, duration, expiry and billing. Never grant access based on a local clock, snapshot, selection file or a fixed number of days. Restoring an OS snapshot cannot reset a trial.

Installation must work without signing up. Visiting a page is separate from accepting a trial. Setup never collects product passwords, payment details or invitation codes. If signup fails, retry from the app menu. The OS keeps working.

## Choose products in setup

In [Desktop setup](INSTALL.md), review the virtual disk and open **Optional Blasto products**. Choose links individually or skip the page. The separate checkbox adds the general signup page. Review your choices, go back to change them or cancel.

| Product | CLI ID | Available link |
| --- | --- | --- |
| Vibe | `vibe` | Trial signup |
| Bots | `bots` | Trial signup |
| Pulse | `pulse` | Trial signup |
| Command Center | `command-center` | Product information |
| Node | `node` | Product information |
| Blasto Core | `core` | Product information only |

Preview a trial shortcut, product information and the general signup page in the terminal. Omit all options to skip.

```sh
blasto-install --preview --link vibe --link command-center --trial
blasto-install --link vibe --link command-center --trial
```

## Delivery requirements

1. Keep every Blasto application, Core, Stack Installer, service image and AI component out of installation media, VM downloads and container images. The [media checks](scripts/media-apps) reject the legacy build flag, extra archives and unexpected media files. The [base audit](live/audit.py) checks package records in the manifest and the disk. Build from a clean, verified source. These checks cannot detect arbitrary renamed binaries on a modified disk.
2. Use [Blasto Stack Installer](https://github.com/blastoinc/stack-installer) on demand to set up Core and the service components needed for AI. Download it only for a confirmed selection. Use trusted release artifacts for the correct CPU. Never use a source checkout, unsigned CI build or installer copied onto the ISO.
3. Explain the required services before consent. Selecting one desktop app must not silently deploy other services. A download, link or installer launch cannot prove Core setup succeeded. A failed or cancelled operation must leave the base usable.
4. Keep installation separate from signup. Keep billing and account decisions with the service. The [AI checklist](docs/ai/README.md) stays on hold until the non-AI prerequisites are complete.

## Check private product installers

The following procedure verifies a proposed desktop client delivery on the build host. It never adds software to an OS build. Keep private input, keys and staging output outside Git. Obtain the trusted public certificate independently of the packages.

1. Obtain approved Debian packages for one CPU. Place each package in a new private folder. Use names such as `vibe-desktop_amd64.deb` or `command-center-desktop_arm64.deb`. The package name in Debian control data must match the portion before the underscore and the architecture must match the target. These are file conventions, not a list of available releases.
2. Supply a detached OpenPGP signature named like `vibe-desktop_amd64.deb.asc` alongside each package. Another supported format is a single clear-signed `InRelease` containing one lowercase SHA-256, two spaces and the exact filename per line. With a signed list only the named packages are copied.
3. Run the staging command. Replace the example paths with the approved bundle and independently managed public certificate.

```sh
scripts/stage-stack amd64 /path/to/approved-apps --keyring /path/to/trusted/publisher.pgp
```

The command verifies signatures with `sqv`, verifies the copied files again and checks both metadata and complete data archive readability with `dpkg-deb` before publishing a new `out/apps-amd64/` directory. Use `arm64` for an ARM64 bundle. Existing output is left alone. No package script runs on the build host. Staging is a local preparation step. A shipping release still requires verified media, license review, per-CPU dependency checks and direct tests.

## Tests

Install the host tools listed in [Build](BUILD.md#host-prerequisites) and [Install](INSTALL.md#reproduce-the-checks), including APT, dpkg, sqv, desktop-file-utils and xdg-utils.

```sh
scripts/check
python3 tests/check-apps.py
python3 tests/check-setup.py
xvfb-run -a /usr/bin/python3 tests/installer-ui.py
```

The tests cover mixed choices, skip, cancellation, signatures, modified packages, wrong CPU, missing dependencies, low space and recovery. A local browser substitute records the exact URL handed to `xdg-open` and exercises a failed handoff. No account is created.

Earlier [private startup tests](RESULTS.md#private-amd64-application-startup) used a retired packaging path. Repeat installation, cancellation, login and rollback over the on-demand path before release.

### Verify the installed browser

Rebuild the Desktop disk if it predates the LXQt `qtxdg-tools` dependency. With a Core recovery ISO and a freshly built Desktop ISO, run each example in its own build tree with a new test disk.

```sh
python3 tests/install-vm.py amd64 --profile desktop --test-trial-link vibe
python3 tests/install-vm.py arm64 --profile desktop --test-trial-link bots
```

The test signs in as a local owner, opens the actual installed menu entry through the desktop launcher and checks that a new Firefox window belongs to that user and receives the selected URL. Inside the disposable VM, it selects and copies the address from the foreground Firefox window and requires an exact match. The clipboard contents stay inside the VM. It repeats after Btrfs rollback. Both runs have only a loopback interface. The page cannot load and the test sends no signup request. The browser can be changed in desktop settings after installation.

### Check public trial pages

An optional check on a Linux build host reads the public catalog and the general, Vibe, Bots and Pulse signup pages. Run it as a regular user after building the native policy with `scripts/check`.

```sh
python3 tests/trial_service.py --public-pages
```

The [check](tests/trial_service.py) makes five HTTPS GET requests to `blasto.dev` with no credentials, cookies, redirects or form submissions. It compares native URLs before making requests and requires the expected product IDs and a plan selector on each page. It reports a fallback response and any service default at the time of the check. The OS never uses this observation to choose trial terms. An unavailable page makes this test incomplete. It has no effect on installation.

A successful check establishes only that public links and catalog entries exist. It does not run the site's JavaScript or confirm plan preselection. Use an approved non-billable test account to check invitation handling, selection, service refusal, cancellation, eligibility and expiry before and after system recovery. Keep account details and invitation codes out of test logs.
