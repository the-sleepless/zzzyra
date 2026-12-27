#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
work="$root/build/work"

if [[ $EUID -eq 0 ]]; then
    echo "Run as a regular user; sudo is asked when needed." >&2
    exit 1
fi

if ! command -v mkarchiso >/dev/null; then
    read -rp "archiso is not installed. Install it with pacman? [y/N] " answer || answer=""
    if [[ $answer != [yY] ]]; then
        echo "Nothing was changed." >&2
        exit 1
    fi
    sudo pacman -S --needed archiso
fi

if [[ -d $work ]]; then
    if findmnt -rno TARGET | grep -qF "$work/"; then
        echo "Something is still mounted under $work. Reboot or unmount it, then run again." >&2
        exit 1
    fi
    sudo rm -rf -- "$work"
fi

"$root/scripts/build-iso.sh" --fast

echo "ISO ready:"
ls -1t "$root"/build/out/*.iso | head -n 1
