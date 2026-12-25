#!/usr/bin/env bash
# List every missing signing setting by name. Never print a value.
set -euo pipefail

platform="${1:-linux}"
case "$platform" in
  linux)
    names='LINUX_GPG_PRIVATE_KEY LINUX_GPG_PASSPHRASE LINUX_GPG_FINGERPRINT' ;;
  windows)
    names='AZURE_CLIENT_ID AZURE_TENANT_ID AZURE_SUBSCRIPTION_ID AZURE_SIGNING_ENDPOINT
      AZURE_SIGNING_ACCOUNT AZURE_CERTIFICATE_PROFILE' ;;
  *) echo 'Usage: check.sh [linux|windows]' >&2; exit 2 ;;
esac

missing=''
for name in $names; do
  [[ "${!name:-}" =~ [^[:space:]] ]] || missing="$missing $name"
done
if [[ -n "$missing" ]]; then
  echo "::error::Signing is on, but these $platform settings are missing:$missing. See docs/CODE_SIGNING.md." >&2
  exit 1
fi
echo "Found every $platform signing setting."
