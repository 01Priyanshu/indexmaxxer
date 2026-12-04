#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

mkdir -p data/generated
destination=data/generated/online-retail.zip
partial="$(mktemp "${destination}.XXXXXX")"
trap 'rm -f -- "$partial"' EXIT

curl --fail --location --retry 3 --output "$partial" \
  'https://archive.ics.uci.edu/static/public/352/online%2Bretail.zip'
mv -f -- "$partial" "$destination"
printf 'Dataset downloaded to %s\n' "$destination"
