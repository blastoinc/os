# Blasto artwork

The two horizontal wordmarks and the square Speed-B icon are the official Blasto Inc. files for this project. The [checksum list](SHA256SUMS) pins their original bytes. Blasto Inc. owns these marks. The [OS source license](../LICENSE) does not grant trademark rights. Keep this attribution with the images. Confirm any separate permissions required for redistribution before publishing an image or using the marks for a downstream product.

## Where the artwork appears

- GitHub picks the light or dark wordmark in the [README](../README.md).
- The [wallpaper](../desktop/screen.svg) places the dark wordmark over the open sky of [First light](../desktop/horizon.svg). The desktop uses proportional zoom. A very wide display can crop the edges of the landscape.
- The optional [private file comparison page](../DOWNLOADS.md#compare-private-files-offline) embeds the dark wordmark and landscape for offline use.
- The Windows setup wizard embeds the square icon in its executable.
- The application menu and system report use the square icon. The desktop also carries an unmarked landscape for small panels where cropping the logo would distort it.
- The preview identifies itself as Blasto OS through the console greeting, `PRETTY_NAME` and `IMAGE_ID`. APT, drivers and system tools still see Debian 13 and the Trixie codename. The original operating system metadata remains available in `/usr/lib/os-release`.

No build needs access to a separate branding repository or a font service. The vector wordmarks have outlined text. Use the supplied aspect ratios and leave open space around them.

## Verify the assets

On the [Linux build host](../BUILD.md) with Inkscape installed, run these commands from the root of the checkout.

```sh
sha256sum -c branding/SHA256SUMS
mkdir -p out
scripts/brand-assets "$(mktemp -d out/brand.XXXXXX)"
python3 tests/branding.py
```

The build renders the desktop and the unmarked landscape at 1920 × 1080. The menu icon stays at its supplied 512 × 512 resolution. The [guest tests](../tests/guest-check) verify installed artwork, the application icon and release identity on both architectures. Check the running display as well as the files before a release.
