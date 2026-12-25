# Optional Blasto products

Setup should let people pick individual desktop apps, leave any of them out or continue offline without a Blasto account. Product setup is [required before AI item 1](PLAN.md#before-item-1--optional-product-setup). Project recommendations are a separate, later feature.

**Development status.** The [selection rules](src/app-choice.blasto), package verification and creation of menu links can be tested independently. The installer must still connect these pieces and pass installation and reboot tests with approved product builds. No commercial software or trial rights ship in this source tree.

## What a selection means

| Choice | Result |
| --- | --- |
| Skip | No package, link, service call or enrollment. This is the default for every product. |
| Install app | Request one signed native desktop package matching the guest CPU. Reject missing packages, dependency problems and unknown CPU types. |
| Add a link | Create a clearly named menu entry for the product or trial page. Open it only when the user chooses it. This installs no app. |

The package allowlist covers Vibe, Bots, Pulse, Command Center and Node. Blasto Core has a product information page. Deploying a Core server requires separate configuration and permissions. Desktop choices are unavailable on the console-only Core edition.

Trial pages for [Vibe](https://blasto.dev/trial/?plan=vibe), [Bots](https://blasto.dev/trial/?plan=bots) and [Pulse](https://blasto.dev/trial/?plan=pulse) send only the selected product ID. [Command Center](https://blasto.dev/#command-center), [Node](https://blasto.dev/node/) and [Core](https://blasto.dev/core/) link to product information. The [trial service](https://blasto.dev/trial/) owns the available plans, invitation requirements, eligibility, start time, duration, expiry and billing. Never grant access based on a local clock, snapshot, selection file or a fixed number of days. Restoring an OS snapshot cannot reset a trial.

Installation must work without signing up. Visiting a page is separate from accepting a trial. The OS should never collect a password, payment method or invitation code for these services.

## Prepare a trusted private package bundle

Use a Linux build account and the [build prerequisites](BUILD.md#host-prerequisites). Keep product packages, signing keys and private build output out of Git. Verify the publisher certificate fingerprint through an independent trusted channel. Use a dedicated public keyring that contains only publishers authorized to install software as root. Never use a key offered by the package download itself.

1. Obtain approved Debian packages for one CPU. Place each package in a new private folder. Use names such as `vibe-desktop_amd64.deb` or `command-center-desktop_arm64.deb`. The package name in Debian control data must match the portion before the underscore and the architecture must match the target. These are file conventions, not a list of available releases.
2. Supply a detached OpenPGP signature named like `vibe-desktop_amd64.deb.asc` alongside each package. Another supported format is a single clear-signed `InRelease` containing one lowercase SHA-256, two spaces and the exact filename per line. With a signed list only the named packages are copied.
3. Run the staging command. Replace the example paths with the approved bundle and independently managed public certificate.

```sh
scripts/stage-stack amd64 /path/to/approved-apps --keyring /path/to/trusted/publisher.pgp
```

The command verifies signatures with `sqv`, verifies the copied files again and checks both metadata and complete data archive readability with `dpkg-deb` before publishing a new `out/apps-amd64/` directory. Use `arm64` for an ARM64 bundle. Existing output is left alone. No package script runs on the build host. Staging is a local preparation step. A shipping release still requires verified media, license review, per-CPU dependency checks and direct tests.

## Tests

```sh
scripts/check
python3 tests/check-apps.py
```

Install `desktop-file-utils` on the build host for the second command. The tests build small data-only packages locally, use public fixture certificates for signature tests and exercise both native targets. They cover mixed choices, skipping everything, signed lists, individual signatures, tampering, wrong CPU, missing packages and menu entry syntax. They never start a browser, install a commercial app or create an account.
