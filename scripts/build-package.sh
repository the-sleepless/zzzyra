#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?usage: build-package.sh <output dir> [package dir]}"
source="${2:-$root/system}"
mkdir -p "$dest" "$root/build/sources"

cd "$source"
PKGDEST="$dest" SRCDEST="$root/build/sources" BUILDDIR=/tmp/zzzyra-makepkg \
    PKGEXT=.pkg.tar.zst PACKAGER=Zzzyra makepkg -d -f -c
