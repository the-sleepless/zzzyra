#!/usr/bin/env bash
# zzzyra-update only installs a higher version, so a changed package that kept
# its version would never reach installed systems.
set -euo pipefail

out="${1:?usage: check-versions.sh <release files>}"
repo=the-sleepless/zzzyra
published=$(mktemp -d)
trap 'rm -rf "$published"' EXIT

tag=$(gh release list --repo "$repo" --exclude-pre-releases --limit 1 --json tagName --jq '.[0].tagName // empty')
[[ -n $tag ]] || exit 0
gh release download "$tag" --repo "$repo" --dir "$published" --pattern '*.pkg.tar.zst'

for new in "$out"/*.pkg.tar.zst; do
    old=$published/${new##*/}
    [[ -f $old ]] || continue
    cmp -s "$old" "$new" && continue
    read -r name version < <(pacman -Qp "$new")
    read -r _ previous < <(pacman -Qp "$old")
    if (($(vercmp "$version" "$previous") <= 0)); then
        echo "$name $version is not higher than the published $previous: raise pkgver or pkgrel." >&2
        exit 1
    fi
done
