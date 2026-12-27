#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
releng="${RELENG:-/usr/share/archiso/configs/releng}"
profile="$root/build/profile"
work="$root/build/work"
out="$root/build/out"

if [[ ! -f "$releng/profiledef.sh" ]]; then
    echo "archiso not found. Install it with: sudo pacman -S archiso" >&2
    exit 1
fi

rm -rf "$profile"
mkdir -p "$root/build"
cp -a "$releng" "$profile"

cp -a "$root/iso/airootfs/." "$profile/airootfs/"
cp "$root/iso/syslinux/splash.png" "$profile/syslinux/splash.png"
mkdir -p "$profile/airootfs/usr/local/lib/zzzyra"
cp -a "$root/src/zzzyra_installer" "$profile/airootfs/usr/local/lib/zzzyra/"
"$root/scripts/build-package.sh" "$profile/airootfs/usr/local/share/zzzyra"
mv "$profile"/airootfs/usr/local/share/zzzyra/zzzyra-system-*.pkg.tar.zst \
    "$profile/airootfs/usr/local/share/zzzyra/zzzyra-system.pkg.tar.zst"

lume="${LUME_PKG:-}"
if [[ -z $lume && -d $root/../lume/dist ]] && command -v cargo >/dev/null; then
    rm -rf "$root/build/lume"
    "$root/scripts/build-package.sh" "$root/build/lume" "$root/../lume/dist"
    lume="$(find "$root/build/lume" -name 'lume-*.pkg.tar.zst' | head -n 1)"
fi
if [[ -n $lume ]]; then
    install -m644 "$lume" "$profile/airootfs/usr/local/share/zzzyra/lume.pkg.tar.zst"
else
    echo "Lume package not found: the ISO will not offer the graphical interface." >&2
fi

find "$profile/airootfs/usr/local/lib/zzzyra" -name __pycache__ -type d -prune -exec rm -rf {} +

sort -u "$profile/packages.x86_64" "$root/iso/packages.extra" -o "$profile/packages.x86_64"
cat "$root/iso/zlogin" >> "$profile/airootfs/root/.zlogin"

find "$profile/efiboot" "$profile/syslinux" "$profile/grub" -type f \( -name '*.conf' -o -name '*.cfg' \) \
    -exec sed -i -e 's/Arch Linux/Zzzyra/g' \
    -e 's/archisobasedir=%INSTALL_DIR%/quiet loglevel=3 systemd.show_status=true &/' {} +

sed -i \
    -e 's/^iso_name=.*/iso_name="zzzyra"/' \
    -e 's/^iso_application=.*/iso_application="Zzzyra Installer"/' \
    -e 's/^iso_label=.*/iso_label="ZZZYRA_OS"/' \
    -e 's|^iso_publisher=.*|iso_publisher="Zzzyra <https://github.com/the-sleepless/zzzyra>"|' \
    -e 's/^install_dir=.*/install_dir="zzzyra"/' \
    "$profile/profiledef.sh"
echo 'file_permissions["/usr/local/bin/zzzyra-installer"]="0:0:755"' >> "$profile/profiledef.sh"

if [[ " $* " == *" --fast "* ]]; then
    echo "airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '3' '-b' '1M')" >> "$profile/profiledef.sh"
fi

if [[ " $* " == *" --prepare "* ]]; then
    echo "Profile prepared in $profile"
    exit 0
fi

# mkarchiso names the EFI partition after Arch and takes no option for it.
mkarchiso="$root/build/mkarchiso"
sed 's/-n ARCHISO_EFI/-n ZZZYRA_EFI/' "$(command -v mkarchiso)" >"$mkarchiso"
grep -q -- '-n ZZZYRA_EFI' "$mkarchiso" || echo "mkarchiso changed: the EFI partition keeps its name." >&2

sudo bash "$mkarchiso" -v -r -w "$work" -o "$out" "$profile"

iso="$(ls -t "$out"/*.iso | head -n 1)"
(cd "$out" && sha256sum "${iso##*/}" | sudo tee "${iso##*/}.sha256" >/dev/null)
