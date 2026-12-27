#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
key="${1:?usage: release.sh <GPG key fingerprint> <Lume package>}"
lume="${2:?usage: release.sh <GPG key fingerprint> <Lume package>}"
public="$root/system/zzzyra.gpg"
out="$root/build/release"

[[ -f $public ]] || { echo "Missing public key: gpg --export $key > system/zzzyra.gpg" >&2; exit 1; }

rm -rf "$out"
"$root/scripts/build-package.sh" "$out"
mv "$out"/zzzyra-system-*.pkg.tar.zst "$out/zzzyra-system.pkg.tar.zst"
install -m644 "$lume" "$out/lume.pkg.tar.zst"
for pkg in zzzyra-system.pkg.tar.zst lume.pkg.tar.zst; do
    gpg --local-user "$key" --detach-sign "$out/$pkg"
    gpgv --keyring "$public" "$out/$pkg.sig" "$out/$pkg"
done
cp "$root/system/notes.md" "$out/notes.md"
"$root/scripts/check-versions.sh" "$out"

echo "Release files are in $out. Nothing was published."
