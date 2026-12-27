#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
vm="$root/build/vm"
disk="$vm/disk.raw"
vars="$vm/OVMF_VARS.4m.fd"
ovmf=/usr/share/edk2/x64
[[ -f "$ovmf/OVMF_CODE.4m.fd" ]] || ovmf=/usr/share/edk2-ovmf/x64

mkdir -p "$vm"
[[ -f "$disk" ]] || truncate -s 40G "$disk"
[[ -f "$vars" ]] || cp "$ovmf/OVMF_VARS.4m.fd" "$vars"

args=(
    -enable-kvm -cpu host -smp 4 -m 4096
    -drive "if=pflash,format=raw,readonly=on,file=$ovmf/OVMF_CODE.4m.fd"
    -drive "if=pflash,format=raw,file=$vars"
    -drive "file=$disk,format=raw,if=virtio"
    -nic user,model=virtio-net-pci
)

if [[ "${1:-}" != "--installed" ]]; then
    iso=$(ls -t "$root"/build/out/zzzyra-*.iso 2>/dev/null | head -1 || true)
    [[ -n "$iso" ]] || { echo "ISO not found. Run scripts/build-iso.sh" >&2; exit 1; }
    args+=(-cdrom "$iso" -boot d)
fi

exec qemu-system-x86_64 "${args[@]}"
