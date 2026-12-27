import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Partition:
    path: str
    size: int
    fstype: str
    label: str


@dataclass(frozen=True)
class Disk:
    path: str
    size: int
    model: str
    partitions: tuple[Partition, ...] = field(default_factory=tuple)

    def label(self) -> str:
        return f"{self.path} ({f'{format_size(self.size)} {self.model}'.strip()})"


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024:
            return f"{value:.0f}{unit}" if unit == "B" else f"{value:.1f}{unit}"
        value /= 1024
    return f"{value:.1f}PiB"


def _run(argv: list[str]) -> str:
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _kernel_cmdline() -> str:
    try:
        return Path("/proc/cmdline").read_text(encoding="utf-8")
    except OSError:
        return ""


def boot_disks() -> set[str]:
    """Disks the live system started from, which must never be offered as a target."""
    sources = [_run(["findmnt", "-no", "SOURCE", "/run/archiso/bootmnt"]).strip()]
    # With copytoram the medium is no longer mounted, but the boot line still names it.
    match = re.search(r"archisosearchuuid=(\S+)", _kernel_cmdline())
    if match:
        sources.append(_run(["blkid", "-U", match[1]]).strip())
    disks = set()
    for source in filter(None, sources):
        for line in _run(["lsblk", "-nslo", "PATH,TYPE", source]).splitlines():
            fields = line.split()
            if fields[1:] == ["disk"]:
                disks.add(fields[0])
    return disks


def _ventoy_stick(dev: dict) -> bool:
    removable = dev.get("rm") or dev.get("tran") == "usb"
    return bool(removable) and any(child.get("label") == "VTOYEFI" for child in dev.get("children", []))


def detect_disks() -> list[Disk]:
    raw = _run(["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,MODEL,TYPE,FSTYPE,PARTLABEL,LABEL,RM,TRAN"])
    if not raw:
        return []
    disks = []
    skip = boot_disks()
    for dev in json.loads(raw).get("blockdevices", []):
        if dev.get("type") != "disk" or dev["path"].startswith(("/dev/fd", "/dev/zram")) or int(dev.get("size") or 0) < 4 * 1024**3:
            continue
        if dev["path"] in skip or _ventoy_stick(dev):
            continue
        parts = tuple(
            Partition(
                path=child["path"],
                size=int(child.get("size") or 0),
                fstype=child.get("fstype") or "",
                label=child.get("partlabel") or "",
            )
            for child in dev.get("children", [])
            if child.get("type") == "part"
        )
        disks.append(
            Disk(
                path=dev["path"],
                size=int(dev.get("size") or 0),
                model=(dev.get("model") or "").strip(),
                partitions=parts,
            )
        )
    return disks


def detect_gpu_vendors() -> set[str]:
    vendors: set[str] = set()
    for line in _run(["lspci"]).splitlines():
        if not any(k in line for k in ("VGA", "3D controller", "Display")):
            continue
        if "AMD" in line or "ATI" in line:
            vendors.add("amd")
        if "Intel" in line:
            vendors.add("intel")
        if "NVIDIA" in line:
            vendors.add("nvidia")
    return vendors


def detect_microcode() -> str | None:
    try:
        cpuinfo = open("/proc/cpuinfo", encoding="utf-8").read()
    except OSError:
        return None
    if "GenuineIntel" in cpuinfo:
        return "intel-ucode"
    if "AuthenticAMD" in cpuinfo:
        return "amd-ucode"
    return None


@dataclass(frozen=True)
class Esp:
    """What a kept EFI partition already holds."""

    shared: bool = False
    free: int = 0
    reusable: tuple[tuple[str, int], ...] = ()


@contextmanager
def _read_only(device: str) -> Iterator[Path | None]:
    with tempfile.TemporaryDirectory() as folder:
        mounted = subprocess.run(["mount", "-o", "ro", device, folder], capture_output=True, timeout=30).returncode == 0
        try:
            yield Path(folder) if mounted else None
        finally:
            if mounted:
                subprocess.run(["umount", folder], capture_output=True, timeout=30)


def mounts_at_boot(fstab: str, names: set[str]) -> bool:
    for line in fstab.splitlines():
        fields = line.split()
        if len(fields) > 1 and not line.startswith("#") and fields[1] == "/boot" and fields[0] in names:
            return True
    return False


def inspect_esp(efi: str, root: str) -> Esp | None:
    """Looks, without writing, for another system's kernels on the EFI partition."""
    names = {efi}
    for tag in ("UUID", "PARTUUID", "LABEL", "PARTLABEL"):
        value = _run(["blkid", "-s", tag, "-o", "value", efi]).strip()
        if value:
            names.add(f"{tag}={value}")
    with _read_only(efi) as esp:
        if esp is None:
            return None
        kept = [*esp.glob("vmlinuz*"), *esp.glob("zzzyra/*/vmlinuz*")]
        boot_files = tuple((p.name, p.stat().st_size) for pattern in ("vmlinuz*", "initramfs*") for p in esp.glob(pattern))
        stats = os.statvfs(esp)
    reinstall = False
    if kept:
        with _read_only(root) as system:
            if system is not None:
                for fstab in (system / "etc/fstab", system / "@/etc/fstab"):
                    if fstab.is_file() and mounts_at_boot(fstab.read_text(errors="replace"), names):
                        reinstall = True
    shared = bool(kept) and not reinstall
    return Esp(shared, stats.f_bavail * stats.f_frsize, () if shared else boot_files)


def detect_timezone() -> str:
    tz = _run(["timedatectl", "show", "-p", "Timezone", "--value"]).strip()
    return tz or "UTC"


def has_windows(disks: list[Disk]) -> bool:
    return any(p.fstype == "ntfs" for d in disks for p in d.partitions)


def iwd_network_name(ssid: str) -> str:
    return ssid if re.fullmatch(r"[A-Za-z0-9 _-]+", ssid) else "=" + ssid.encode().hex()


def keyfile_value(value: str) -> str:
    """Escapes a value for the key files of NetworkManager and iwd."""
    value = value.replace("\\", "\\\\").replace("\r", "\\r").replace("\t", "\\t")
    return "\\s" + value[1:] if value.startswith(" ") else value


def wifi_device() -> str:
    for path in sorted(Path("/sys/class/net").glob("*/wireless")):
        return path.parent.name
    return ""


def connect_wifi(ssid: str, password: str) -> bool:
    device = wifi_device()
    if not device or "/" in ssid:
        return False
    if password:
        profile = Path("/var/lib/iwd") / f"{iwd_network_name(ssid)}.psk"
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.touch(mode=0o600)
        profile.write_text(f"[Security]\nPassphrase={keyfile_value(password)}\n", encoding="utf-8")
    try:
        result = subprocess.run(["iwctl", "station", device, "connect", ssid], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0
