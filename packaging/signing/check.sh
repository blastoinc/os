#!/usr/bin/env bash
# List every missing Linux signing setting by name. Never print a value.
set -euo pipefail

names='LINUX_GPG_PRIVATE_KEY LINUX_GPG_PASSPHRASE LINUX_GPG_FINGERPRINT'
missing=''
for name in $names; do
  [[ "${!name:-}" =~ [^[:space:]] ]] || missing="$missing $name"
done
if [[ -n "$missing" ]]; then
  echo "::error::Signing is on, but these linux settings are missing:$missing. See docs/CODE_SIGNING.md." >&2
  exit 1
fi
echo "Found every linux signing setting."
