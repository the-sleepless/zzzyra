import re
from dataclasses import dataclass, field
from pathlib import Path

from zzzyra_installer.i18n import tr
from zzzyra_installer.lists import list_locales

KERNELS = {
    "zen": "linux-zen",
    "lts": "linux-lts",
    "normal": "linux",
    "hardened": "linux-hardened",
    "rt": "linux-rt",
    "rt-lts": "linux-rt-lts",
}
BOOTLOADERS = ("systemd-boot", "grub", "limine", "efistub")
NETWORKS = ("networkmanager", "systemd-networkd")
AUDIO_SERVERS = ("pipewire", "pulseaudio")
GPU_DRIVERS = ("auto", "mesa", "amd", "intel", "nvidia", "nouveau", "vm", "none")
FILESYSTEMS = ("ext4", "btrfs", "xfs", "f2fs")
DISK_MODES = ("auto", "manual")
SWAPS = ("zram", "partition", "file", "none")
EFI_SIZES = ("512M", "1G", "2G")

_USERNAME = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_HOSTNAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_PACKAGE = re.compile(r"^[A-Za-z0-9@_+][A-Za-z0-9@._+-]*$")
_KEYMAP = re.compile(r"^[A-Za-z0-9_.-]+$")


class ConfigError(ValueError):
    pass


FIREWALLS = ("none", "ufw", "firewalld")
BROWSERS = ("none", "firefox", "chromium")


@dataclass(frozen=True)
class DiskConfig:
    mode: str = "auto"
    device: str = ""
    root: str = ""
    efi: str = ""
    format_root: bool = True
    filesystem: str = "ext4"
    encrypt: bool = False
    separate_home: bool = False
    home: str = ""
    root_size: int = 50
    efi_size: str = "1G"
    swap: str = "zram"
    swap_partition: str = ""
    swap_size: int = 8


@dataclass(frozen=True)
class ExtraUser:
    name: str
    sudo: bool = False


@dataclass(frozen=True)
class InstallConfig:
    locale: str = "en_US.UTF-8"
    keymap: str = "us"
    mirror_countries: tuple[str, ...] = ("Brazil",)
    timezone: str = "UTC"
    ntp: bool = True
    hostname: str = "zzzyra"
    username: str = ""
    sudo: bool = True
    extra_users: tuple[ExtraUser, ...] = ()
    network: str = "networkmanager"
    wifi_ssid: str = ""
    kernels: tuple[str, ...] = ("zen",)
    bootloader: str = "systemd-boot"
    audio: str = "pipewire"
    gpu_driver: str = "auto"
    multilib: bool = False
    amd_corectrl: bool = False
    game_mode: bool = False
    windows_compat: bool = False
    snapshots: bool = False
    bluetooth: bool = False
    printing: bool = False
    power_profiles: bool = False
    firewall: str = "none"
    fonts: bool = False
    browser: str = "none"
    text_editor: bool = False
    image_viewer: bool = False
    pdf_viewer: bool = False
    archiver: bool = False
    flatpak: bool = False
    parallel_downloads: int = 5
    color: bool = True
    interface: str = "none"
    extra_packages: tuple[str, ...] = ()
    multilib_packages: tuple[str, ...] = ()
    aur_packages: tuple[str, ...] = ()
    disk: DiskConfig = field(default_factory=DiskConfig)

    def validate(self) -> None:
        if self.browser not in BROWSERS:
            raise ConfigError(tr("invalid browser: {}").format(self.browser))
        if self.firewall not in FIREWALLS:
            raise ConfigError(tr("invalid firewall: {}").format(self.firewall))
        if self.locale not in list_locales():
            raise ConfigError(tr("invalid language: {}").format(self.locale))
        if not _KEYMAP.match(self.keymap):
            raise ConfigError(tr("invalid keyboard: {}").format(self.keymap))
        for country in self.mirror_countries:
            if not country.strip() or "," in country or country.startswith("-"):
                raise ConfigError(tr("invalid mirror: {}").format(country))
        if not Path(f"/usr/share/zoneinfo/{self.timezone}").is_file():
            raise ConfigError(tr("invalid timezone: {}").format(self.timezone))
        if not _HOSTNAME.match(self.hostname):
            raise ConfigError(tr("invalid hostname"))
        names = [self.username, *(u.name for u in self.extra_users)]
        if not all(_USERNAME.match(name) and name != "root" for name in names):
            raise ConfigError(tr("invalid username"))
        if len(set(names)) != len(names):
            raise ConfigError(tr("duplicate users"))
        if not self.kernels or any(k not in KERNELS for k in self.kernels):
            raise ConfigError(tr("invalid kernel: {}").format(", ".join(self.kernels) or "-"))
        if self.bootloader not in BOOTLOADERS:
            raise ConfigError(tr("invalid bootloader: {}").format(self.bootloader))
        if self.audio not in AUDIO_SERVERS:
            raise ConfigError(tr("invalid audio server: {}").format(self.audio))
        if self.network not in NETWORKS:
            raise ConfigError(tr("invalid network: {}").format(self.network))
        if self.wifi_ssid and ("\n" in self.wifi_ssid or "/" in self.wifi_ssid or len(self.wifi_ssid) > 32):
            raise ConfigError(tr("invalid Wi-Fi network name"))
        if self.interface not in ("none", "lume"):
            raise ConfigError(tr("invalid graphical interface: {}").format(self.interface))
        if self.gpu_driver not in GPU_DRIVERS:
            raise ConfigError(tr("invalid GPU driver: {}").format(self.gpu_driver))
        if not 1 <= self.parallel_downloads <= 20:
            raise ConfigError(tr("invalid parallel downloads"))
        for pkg in (*self.extra_packages, *self.multilib_packages, *self.aur_packages):
            if not _PACKAGE.match(pkg):
                raise ConfigError(tr("invalid package: {}").format(pkg))
        self._validate_disk()

    def _validate_disk(self) -> None:
        d = self.disk
        if d.mode not in DISK_MODES:
            raise ConfigError(tr("invalid disk mode: {}").format(d.mode))
        if d.filesystem not in FILESYSTEMS:
            raise ConfigError(tr("invalid filesystem: {}").format(d.filesystem))
        if d.swap not in SWAPS:
            raise ConfigError(tr("invalid swap type: {}").format(d.swap))
        if d.efi_size not in EFI_SIZES:
            raise ConfigError(tr("invalid EFI size: {}").format(d.efi_size))
        if d.swap in ("file", "partition") and not 1 <= d.swap_size <= 256:
            raise ConfigError(tr("invalid swap size"))
        if d.mode == "auto":
            if not d.device.startswith("/dev/"):
                raise ConfigError(tr("choose the disk"))
            if d.separate_home and not 20 <= d.root_size <= 4096:
                raise ConfigError(tr("root size must be 20 to 4096 GiB"))
        else:
            if not (d.root.startswith("/dev/") and d.efi.startswith("/dev/")):
                raise ConfigError(tr("choose the root and EFI partitions"))
            used = [d.root, d.efi]
            if d.separate_home:
                if not d.home.startswith("/dev/"):
                    raise ConfigError(tr("choose the /home partition"))
                used.append(d.home)
            if d.swap == "partition":
                if not d.swap_partition.startswith("/dev/"):
                    raise ConfigError(tr("choose the swap partition"))
                used.append(d.swap_partition)
            if len(set(used)) != len(used):
                raise ConfigError(tr("the same partition was used twice"))
            if d.encrypt and not d.format_root:
                raise ConfigError(tr("encryption requires formatting root"))
        if d.encrypt and d.separate_home:
            raise ConfigError(tr("encryption with a separate /home is not supported yet"))
        if d.encrypt and d.swap == "partition":
            raise ConfigError(tr("with encryption use zram or a swap file"))
        if d.swap == "file" and d.filesystem == "f2fs":
            raise ConfigError(tr("swap files are not supported on F2FS"))
        if self.snapshots and d.filesystem != "btrfs":
            raise ConfigError(tr("snapshots require btrfs"))
