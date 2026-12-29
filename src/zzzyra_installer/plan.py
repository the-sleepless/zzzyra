import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from zzzyra_installer.config import KERNELS, ConfigError, InstallConfig
from zzzyra_installer.hardware import Esp, iwd_network_name, keyfile_value
from zzzyra_installer.i18n import tr

MNT = "/mnt"
MAPPER = "cryptroot"
MAPPER_PATH = f"/dev/mapper/{MAPPER}"
BASE_PACKAGES = ["base", "linux-firmware", "sof-firmware"]
AUDIO_PACKAGES = {
    "pipewire": ["pipewire", "pipewire-alsa", "pipewire-pulse", "wireplumber"],
    "pulseaudio": ["pulseaudio", "pulseaudio-alsa"],
}
FONT_PACKAGES = ["noto-fonts", "noto-fonts-emoji", "ttf-dejavu", "ttf-liberation"]
APP_PACKAGES = {"text_editor": "kate", "image_viewer": "gwenview", "pdf_viewer": "okular", "archiver": "ark", "flatpak": "flatpak"}
SYSTEM_PACKAGE = "/usr/local/share/zzzyra/zzzyra-system.pkg.tar.zst"
CACHED_PACKAGE = "/var/cache/pacman/pkg/zzzyra-system.pkg.tar.zst"
LUME_PACKAGE = "/usr/local/share/zzzyra/lume.pkg.tar.zst"
CACHED_LUME = "/var/cache/pacman/pkg/lume.pkg.tar.zst"
AUR_SUDO_RULE = "/etc/sudoers.d/99-zzzyra-install"
LOG_PATH = "/var/log/zzzyra-install.log"

Action = Callable[[dict], None]


@dataclass(frozen=True)
class Secrets:
    user_password: str = ""
    disk_password: str = ""
    root_password: str = ""
    wifi_password: str = ""
    extra_passwords: tuple[str, ...] = ()


@dataclass(frozen=True)
class Step:
    description: str
    argv: tuple[str, ...] | None = None
    stdin: str | None = None
    secret: bool = False
    retries: int = 0
    capture: str | None = None
    out_file: str | None = None
    append: bool = False
    action: Action | None = None
    optional: bool = False


def partition(disk: str, number: int) -> str:
    return f"{disk}p{number}" if disk[-1].isdigit() else f"{disk}{number}"


def split_partition(path: str) -> tuple[str, str]:
    match = re.match(r"^(/dev/(?:nvme\d+n\d+|mmcblk\d+))p(\d+)$", path) or re.match(r"^(/dev/[a-z]+)(\d+)$", path)
    if not match:
        raise ConfigError(tr("unrecognised EFI partition: {}").format(path))
    return match[1], match[2]


def chroot(*args: str) -> tuple[str, ...]:
    return ("arch-chroot", MNT, *args)


FIXED_GPU_PACKAGES = {
    "amd": ["mesa", "vulkan-radeon"],
    "intel": ["mesa", "vulkan-intel", "intel-media-driver"],
    "nouveau": ["mesa", "vulkan-nouveau"],
    "vm": ["mesa"],
    "none": [],
}


def gpu_packages(driver: str, vendors: frozenset[str], kernels: tuple[str, ...]) -> list[str]:
    if driver in FIXED_GPU_PACKAGES:
        return list(FIXED_GPU_PACKAGES[driver])
    pkgs: list[str] = []
    nvidia = driver == "nvidia" or (driver == "auto" and "nvidia" in vendors)
    open_stack = driver == "mesa" or (driver == "auto" and (bool(vendors - {"nvidia"}) or not vendors))
    if open_stack:
        pkgs.append("mesa")
        if "amd" in vendors:
            pkgs.append("vulkan-radeon")
        if "intel" in vendors:
            pkgs += ["vulkan-intel", "intel-media-driver"]
        if "nvidia" in vendors and driver == "mesa":
            pkgs.append("vulkan-nouveau")
    if nvidia:
        if kernels == ("normal",):
            pkgs.append("nvidia-open")
        elif kernels == ("lts",):
            pkgs.append("nvidia-open-lts")
        else:
            pkgs += ["nvidia-open-dkms", *(f"{KERNELS[k]}-headers" for k in kernels)]
        pkgs.append("nvidia-utils")
    return pkgs


def multilib_packages(cfg: InstallConfig, vendors: frozenset[str]) -> list[str]:
    if not cfg.multilib and not cfg.multilib_packages:
        return []
    pkgs: list[str] = []
    if cfg.multilib:
        gpu = gpu_packages(cfg.gpu_driver, vendors, cfg.kernels)
        mapping = {
            "mesa": "lib32-mesa",
            "vulkan-radeon": "lib32-vulkan-radeon",
            "vulkan-intel": "lib32-vulkan-intel",
            "vulkan-nouveau": "lib32-vulkan-nouveau",
            "nvidia-utils": "lib32-nvidia-utils",
        }
        pkgs += [mapping[p] for p in gpu if p in mapping]
        if cfg.game_mode:
            pkgs.append("lib32-gamemode")
    pkgs += list(cfg.multilib_packages)
    return list(dict.fromkeys(pkgs))


def packages(cfg: InstallConfig, vendors: frozenset[str], microcode: str | None) -> list[str]:
    d = cfg.disk
    pkgs = [*BASE_PACKAGES, *(KERNELS[k] for k in cfg.kernels)]
    if microcode:
        pkgs.append(microcode)
    pkgs += AUDIO_PACKAGES[cfg.audio]
    if cfg.audio == "pulseaudio" and cfg.bluetooth:
        pkgs.append("pulseaudio-bluetooth")
    if cfg.network == "networkmanager":
        pkgs.append("networkmanager")
    elif cfg.wifi_ssid:
        pkgs.append("iwd")
    if cfg.sudo or any(u.sudo for u in cfg.extra_users) or cfg.aur_packages:
        pkgs.append("sudo")
    pkgs += {"btrfs": ["btrfs-progs"], "xfs": ["xfsprogs"], "f2fs": ["f2fs-tools"]}.get(d.filesystem, [])
    if d.encrypt:
        pkgs.append("cryptsetup")
    pkgs += {"grub": ["grub", "efibootmgr", "os-prober", "fuse3"], "limine": ["limine", "efibootmgr"], "efistub": ["efibootmgr"]}.get(cfg.bootloader, [])
    if d.swap == "zram":
        pkgs.append("zram-generator")
    pkgs += gpu_packages(cfg.gpu_driver, vendors, cfg.kernels)
    if cfg.amd_corectrl:
        pkgs.append("corectrl")
    if cfg.interface == "lume":
        pkgs += ["greetd", "python", "kwallet-pam"]
    if cfg.game_mode:
        pkgs.append("gamemode")
    if cfg.windows_compat:
        pkgs += ["wine", "wine-mono", "wine-gecko", "winetricks"]
    if cfg.snapshots:
        pkgs += ["snapper", "snap-pac"]
    if cfg.bluetooth:
        pkgs += ["bluez", "bluez-utils"]
    if cfg.printing:
        pkgs.append("cups")
    if cfg.power_profiles:
        pkgs.append("power-profiles-daemon")
    if cfg.firewall != "none":
        pkgs.append(cfg.firewall)
    if cfg.fonts:
        pkgs += FONT_PACKAGES
    if cfg.browser != "none":
        pkgs.append(cfg.browser)
    pkgs += [package for name, package in APP_PACKAGES.items() if getattr(cfg, name)]
    if cfg.aur_packages:
        pkgs += ["base-devel", "git", "jq"]
    pkgs += list(cfg.extra_packages)
    return list(dict.fromkeys(pkgs))


def kernel_options(cfg: InstallConfig, ctx: dict) -> str:
    if cfg.disk.encrypt:
        opts = f"cryptdevice=UUID={ctx['luks_uuid']}:{MAPPER} root={MAPPER_PATH} rw"
    else:
        opts = f"root=UUID={ctx['root_uuid']} rw"
    if cfg.disk.filesystem == "btrfs" and (cfg.disk.mode == "auto" or cfg.disk.format_root):
        opts += " rootflags=subvol=@"
    return opts


@dataclass(frozen=True)
class BootLayout:
    """Where the EFI partition is mounted and where this system's kernels are on it.

    Normally the EFI partition is /boot. When another Linux already keeps its
    kernels there, it is mounted at /efi and a folder of it is bound to /boot.
    """

    shared: bool = False

    @property
    def esp(self) -> str:
        return "/efi" if self.shared else "/boot"

    def name(self, ctx: dict) -> str:
        return ctx["root_uuid"][:8] if self.shared else ""

    def folder(self, ctx: dict) -> str:
        return f"/zzzyra/{self.name(ctx)}" if self.shared else ""

    def label(self, ctx: dict) -> str:
        return f"Zzzyra {self.name(ctx)}" if self.shared else "Zzzyra"

    @property
    def fallback(self) -> str:
        return f"{self.esp}/EFI/BOOT/BOOTX64.EFI"


def esp_space_needed(cfg: InstallConfig, vendors: frozenset[str]) -> int:
    """Room the kernels need on the EFI partition, with slack for updates."""
    # A kernel and its initramfs took 32 MiB in the VM; NVIDIA's firmware
    # makes the initramfs much larger. Kept tight: Windows partitions are small.
    per_kernel = 150 if "nvidia" in vendors else 50
    total = per_kernel * len(cfg.kernels) + 15
    if cfg.bootloader == "efistub":
        total += per_kernel
    return total * 1024**2


def _bind_boot(layout: BootLayout) -> Action:
    def action(ctx: dict) -> None:
        folder = _target(f"{layout.esp}{layout.folder(ctx)}")
        folder.mkdir(parents=True, exist_ok=True)
        _target("/boot").mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "--bind", str(folder), str(_target("/boot"))], check=True, capture_output=True)

    return action


def _bind_fstab(layout: BootLayout) -> Action:
    # genfstab describes the bound folder as the whole partition.
    def action(ctx: dict) -> None:
        path = _target("/etc/fstab")
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.split()[1:2] != ["/boot"]]
        lines.append(f"{layout.esp}{layout.folder(ctx)} /boot none bind 0 0")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return action


def _target(path: str) -> Path:
    return Path(MNT) / path.lstrip("/")


def _write(path: str, text: str, mode: int | None = None) -> None:
    target = _target(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if mode is not None:
        target.touch(mode=mode)
        target.chmod(mode)
    target.write_text(text, encoding="utf-8")


def _append(path: str, text: str) -> None:
    with _target(path).open("a", encoding="utf-8") as file:
        file.write(text)


def _set_line(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out, found = [], False
    for line in lines:
        if line.startswith(f"{key}=") or line.startswith(f"#{key}="):
            if not found:
                out.append(f"{key}={value}")
                found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def pacman_conf(text: str, parallel: int, color: bool, multilib: bool) -> str:
    out: list[str] = []
    in_multilib = False
    for line in text.splitlines():
        bare = line.lstrip("#").strip()
        if bare.startswith("ParallelDownloads"):
            line = f"ParallelDownloads = {parallel}"
        elif bare == "Color" and color:
            line = "Color"
        if multilib and bare == "[multilib]":
            line, in_multilib = "[multilib]", True
        elif in_multilib and bare.startswith("Include"):
            line, in_multilib = bare, False
        out.append(line)
    return "\n".join(out) + "\n"


def _set_pacman(cfg: InstallConfig, multilib: bool) -> Action:
    def action(ctx: dict) -> None:
        path = _target("/etc/pacman.conf")
        text = path.read_text(encoding="utf-8")
        path.write_text(pacman_conf(text, cfg.parallel_downloads, cfg.color, multilib), encoding="utf-8")

    return action


def _uncomment_locales(locales: tuple[str, ...]) -> Action:
    def action(ctx: dict) -> None:
        path = _target("/etc/locale.gen")
        wanted = {f"{loc} UTF-8" for loc in locales}
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            bare = line.lstrip("#").strip()
            out.append(bare if bare in wanted else line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")

    return action


def _set_hooks(encrypt: bool) -> Action:
    def action(ctx: dict) -> None:
        # The microcode goes inside the initramfs: other systems' os-prober
        # builds broken entries for a second initrd on a separate /boot.
        hooks = "base udev autodetect microcode modconf kms keyboard keymap consolefont block"
        if encrypt:
            hooks += " encrypt"
        hooks += " filesystems fsck"
        path = _target("/etc/mkinitcpio.conf")
        lines = path.read_text(encoding="utf-8").splitlines()
        out = [f"HOOKS=({hooks})" if line.startswith("HOOKS=") else line for line in lines]
        path.write_text("\n".join(out) + "\n", encoding="utf-8")

    return action


def _set_grub(cfg: InstallConfig) -> Action:
    def action(ctx: dict) -> None:
        path = _target("/etc/default/grub")
        _set_line(path, "GRUB_DISTRIBUTOR", '"Zzzyra"')
        _set_line(path, "GRUB_DISABLE_OS_PROBER", "false")
        _set_line(path, "GRUB_EARLY_INITRD_LINUX_STOCK", '""')
        _set_line(path, "GRUB_CMDLINE_LINUX", f'"{kernel_options(cfg, ctx)}"')

    return action


def _register(efi: str, label: str, loader: str, *extra: str) -> None:
    disk, number = split_partition(efi)
    subprocess.run(
        ["efibootmgr", "--create", "--disk", disk, "--part", number, "--label", label, "--loader", loader, *extra],
        check=True, capture_output=True,
    )


def _systemd_boot_entries(cfg: InstallConfig, layout: BootLayout) -> Action:
    def action(ctx: dict) -> None:
        folder, name = layout.folder(ctx), layout.name(ctx)
        prefix = f"zzzyra-{name}-" if layout.shared else "zzzyra-"
        default = f"default {prefix}{cfg.kernels[0]}.conf"
        conf = _target(f"{layout.esp}/loader/loader.conf")
        kept = []
        if layout.shared and conf.exists():
            kept = [line for line in conf.read_text(encoding="utf-8").splitlines() if not line.startswith("default ")]
        _write(f"{layout.esp}/loader/loader.conf", "\n".join([default, *(kept or ["timeout 3", "console-mode max"])]) + "\n")
        for kernel in cfg.kernels:
            pkg = KERNELS[kernel]
            title = f"Zzzyra ({kernel}) {name}".rstrip()
            _write(
                f"{layout.esp}/loader/entries/{prefix}{kernel}.conf",
                f"title   {title}\nlinux   {folder}/vmlinuz-{pkg}\n"
                f"initrd  {folder}/initramfs-{pkg}.img\noptions {kernel_options(cfg, ctx)}\n",
            )

    return action


def _limine(cfg: InstallConfig, layout: BootLayout, efi: str) -> Action:
    def action(ctx: dict) -> None:
        name, folder = layout.name(ctx), layout.folder(ctx)
        directory = f"limine-{name}" if layout.shared else "limine"
        target = _target(f"{layout.esp}/EFI/{directory}")
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy(_target("/usr/share/limine/BOOTX64.EFI"), target / "BOOTX64.EFI")
        entries = ["timeout: 3", ""]
        for kernel in cfg.kernels:
            pkg = KERNELS[kernel]
            entries += [
                f"/Zzzyra ({kernel})", "    protocol: linux", f"    path: boot():{folder}/vmlinuz-{pkg}",
                f"    cmdline: {kernel_options(cfg, ctx)}", f"    module_path: boot():{folder}/initramfs-{pkg}.img", "",
            ]
        # A shared partition may have another limine.conf at its root; one next
        # to the loader is read first.
        config = f"{layout.esp}/EFI/{directory}/limine.conf" if layout.shared else "/boot/limine.conf"
        _write(config, "\n".join(entries))
        _register(efi, layout.label(ctx), f"\\EFI\\{directory}\\BOOTX64.EFI")

    return action


def _efistub(cfg: InstallConfig, layout: BootLayout, efi: str) -> Action:
    def action(ctx: dict) -> None:
        folder = layout.folder(ctx).replace("/", "\\")
        for kernel in reversed(cfg.kernels):
            pkg = KERNELS[kernel]
            args = f"{kernel_options(cfg, ctx)} initrd={folder}\\initramfs-{pkg}.img"
            _register(efi, f"{layout.label(ctx)} ({kernel})", f"{folder}\\vmlinuz-{pkg}", "--unicode", args)

    return action


def _foreign_loader(layout: BootLayout) -> bytes | None:
    """Fallback file that must survive. A unified image of an earlier Zzzyra does not: it boots the old root.

    On a shared partition that earlier system is still installed, so it stays too.
    """
    loader = _target(layout.fallback)
    if not loader.exists():
        return None
    data = loader.read_bytes()
    return None if not layout.shared and b"\nID=zzzyra\n" in data else data


def _systemd_boot_install(efi: str, layout: BootLayout) -> Action:
    def action(ctx: dict) -> None:
        # bootctl has no option to skip the fallback file, so another system's is put back.
        kept = _foreign_loader(layout)
        where = (f"--esp-path={layout.esp}",) if layout.shared else ()
        try:
            # Inside a chroot bootctl cannot identify the partition, so the entry is created here.
            subprocess.run(chroot("bootctl", "--variables=no", *where, "install"), check=True, capture_output=True)
        finally:
            if kept is not None:
                _target(layout.fallback).write_bytes(kept)
        _register(efi, layout.label(ctx), "\\EFI\\systemd\\systemd-bootx64.efi")

    return action


def _grub_install(layout: BootLayout, *options: str) -> None:
    where = (f"--efi-directory={layout.esp}", *(("--boot-directory=/boot",) if layout.shared else ()))
    subprocess.run(chroot("grub-install", "--target=x86_64-efi", *where, *options), check=True, capture_output=True)


def _grub(layout: BootLayout) -> Action:
    def action(ctx: dict) -> None:
        _grub_install(layout, f"--bootloader-id={layout.label(ctx).replace(' ', '-')}")

    return action


def _fallback_boot(cfg: InstallConfig, layout: BootLayout) -> Action:
    """Boot file the firmware tries when it has lost the Zzzyra entry. Another system's is left alone."""

    def action(ctx: dict) -> None:
        loader = _target(layout.fallback)
        if _foreign_loader(layout) is not None:
            return
        loader.unlink(missing_ok=True)
        if cfg.bootloader == "grub":
            _grub_install(layout, "--removable")
            return
        loader.parent.mkdir(parents=True, exist_ok=True)
        if cfg.bootloader == "limine":
            shutil.copy(_target("/usr/share/limine/BOOTX64.EFI"), loader)
            return
        # The firmware passes no options to this file, so the kernel goes in a
        # unified image that carries them, rebuilt by mkinitcpio with each update.
        package = KERNELS[cfg.kernels[0]]
        _write("/etc/kernel/cmdline", f"{kernel_options(cfg, ctx)}\n")
        preset = _target(f"/etc/mkinitcpio.d/{package}.preset")
        _set_line(preset, "PRESETS", "('default' 'efiboot')")
        _set_line(preset, "efiboot_uki", f'"{layout.fallback}"')
        subprocess.run(chroot("mkinitcpio", "-p", package), check=True, capture_output=True)

    return action


def _keep_log(ctx: dict) -> None:
    # Bug reports need it, and the live system forgets it on shutdown.
    log = Path(LOG_PATH)
    if log.exists():
        _write(LOG_PATH, log.read_text(encoding="utf-8"), mode=0o600)


def _wired_network(ctx: dict) -> None:
    _write("/etc/systemd/network/20-wired.network", "[Match]\nType=ether\nKind=!*\n\n[Network]\nDHCP=yes\n\n[DHCPv4]\nRouteMetric=100\n\n[IPv6AcceptRA]\nRouteMetric=100\n")


def _resolved_stub(ctx: dict) -> None:
    path = _target("/etc/resolv.conf")
    path.unlink(missing_ok=True)
    path.symlink_to("../run/systemd/resolve/stub-resolv.conf")


def _wifi(cfg: InstallConfig, password: str) -> Action:
    def action(ctx: dict) -> None:
        if cfg.network == "networkmanager":
            _write(
                "/etc/NetworkManager/system-connections/zzzyra-wifi.nmconnection",
                f"[connection]\nid=zzzyra-wifi\ntype=wifi\n\n[wifi]\nssid={keyfile_value(cfg.wifi_ssid)}\n\n"
                + (f"[wifi-security]\nkey-mgmt=wpa-psk\npsk={keyfile_value(password)}\n\n" if password else "")
                + "[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n",
                mode=0o600,
            )
        else:
            suffix = "psk" if password else "open"
            body = f"[Security]\nPassphrase={keyfile_value(password)}\n" if password else ""
            _write(f"/var/lib/iwd/{iwd_network_name(cfg.wifi_ssid)}.{suffix}", body, mode=0o600)
            _write("/etc/systemd/network/20-wlan.network", "[Match]\nName=wl*\n\n[Network]\nDHCP=yes\n\n[DHCPv4]\nRouteMetric=600\n\n[IPv6AcceptRA]\nRouteMetric=600\n")

    return action


def swapfile(cfg: InstallConfig) -> str:
    # Btrfs refuses to snapshot a subvolume with an active swap file, so it gets its own.
    folder = "/swap" if cfg.disk.filesystem == "btrfs" else ""
    return f"{MNT}{folder}/swapfile"


def _swap_subvolume(ctx: dict) -> None:
    folder = _target("/swap")
    if not folder.is_dir():
        subprocess.run(["btrfs", "subvolume", "create", str(folder)], check=True, capture_output=True)


def _snapfile_steps(cfg: InstallConfig) -> list[Step]:
    size = f"{cfg.disk.swap_size}g"
    path = swapfile(cfg)
    if cfg.disk.filesystem == "btrfs":
        steps = [
            Step(tr("Create swap subvolume"), action=_swap_subvolume),
            Step(tr("Create swap file"), ("btrfs", "filesystem", "mkswapfile", "--size", size, path)),
        ]
    else:
        steps = [Step(tr("Create swap file"), ("mkswap", "-U", "clear", "--size", size, "--file", path))]
    return [*steps, Step(tr("Enable swap"), ("swapon", path))]


def _service_steps(cfg: InstallConfig) -> list[Step]:
    units = []
    if cfg.network == "networkmanager":
        units.append((tr("Enable NetworkManager"), ["NetworkManager.service"]))
    else:
        services = ["systemd-networkd.service", "systemd-resolved.service"]
        if cfg.wifi_ssid:
            services.append("iwd.service")
        units.append((tr("Enable systemd-networkd"), services))
    if cfg.ntp:
        units.append((tr("Enable time sync"), ["systemd-timesyncd.service"]))
    if cfg.bluetooth:
        units.append((tr("Enable Bluetooth"), ["bluetooth.service"]))
    if cfg.printing:
        units.append((tr("Enable printing"), ["cups.socket"]))
    if cfg.power_profiles:
        units.append((tr("Enable power profiles"), ["power-profiles-daemon.service"]))
    if cfg.firewall != "none":
        units.append((tr("Enable firewall"), [f"{cfg.firewall}.service"]))
    steps = [Step(label, chroot("systemctl", "enable", *names)) for label, names in units]
    if cfg.firewall == "ufw":
        steps.append(Step(tr("Turn on firewall rules"), action=lambda ctx: _set_line(_target("/etc/ufw/ufw.conf"), "ENABLED", "yes")))
    return steps


def _aur_steps(cfg: InstallConfig) -> list[Step]:
    if not cfg.aur_packages:
        return []
    user = cfg.username
    steps = [
        Step(
            tr("Temporarily allow pacman for the AUR"),
            action=lambda ctx: _write(AUR_SUDO_RULE, f"Defaults:{user} verifypw=any\n{user} ALL=(ALL:ALL) NOPASSWD: /usr/bin/pacman\n", mode=0o440),
        )
    ]
    steps += [
        Step(
            tr("Install from AUR: {}").format(name),
            chroot("runuser", "-u", user, "--", "env", "-u", "XDG_RUNTIME_DIR", f"HOME=/home/{user}", "sleep-aur", "install", "-y", name),
            optional=True,
        )
        for name in cfg.aur_packages
    ]
    steps.append(Step(tr("Remove temporary permission"), action=lambda ctx: _target(AUR_SUDO_RULE).unlink(missing_ok=True)))
    return steps


def build_plan(
    cfg: InstallConfig,
    secrets: Secrets,
    *,
    gpu_vendors: frozenset[str] = frozenset(),
    microcode: str | None = None,
    esp: Esp | None = None,
) -> list[Step]:
    cfg.validate()
    if not secrets.user_password:
        raise ConfigError(tr("set the user password"))
    if len(secrets.extra_passwords) != len(cfg.extra_users) or not all(secrets.extra_passwords):
        raise ConfigError(tr("set the extra users' passwords"))
    if cfg.disk.encrypt and not secrets.disk_password:
        raise ConfigError(tr("set the encryption password"))
    every_password = (secrets.user_password, secrets.root_password, *secrets.extra_passwords, secrets.wifi_password)
    if any("\n" in p for p in every_password):
        raise ConfigError(tr("password cannot contain line breaks"))
    d = cfg.disk
    layout = BootLayout()
    if d.mode == "manual" and esp is not None:
        layout = BootLayout(esp.shared)
        replaced = {f"vmlinuz-{KERNELS[k]}" for k in cfg.kernels} | {f"initramfs-{KERNELS[k]}.img" for k in cfg.kernels}
        room = esp.free + sum(size for name, size in esp.reusable if name in replaced)
        needed = esp_space_needed(cfg, gpu_vendors)
        if room < needed:
            raise ConfigError(tr("the EFI partition has {} MiB free and needs {} MiB").format(room // 1024**2, needed // 1024**2))
    steps: list[Step] = []
    btrfs_layout = d.filesystem == "btrfs" and (d.mode == "auto" or d.format_root)
    mkfs = {"ext4": ("mkfs.ext4", "-F"), "btrfs": ("mkfs.btrfs", "-f"), "xfs": ("mkfs.xfs", "-f"), "f2fs": ("mkfs.f2fs", "-f")}[d.filesystem]
    swap_part, home = "", ""

    if d.mode == "auto":
        steps += [
            Step(tr("Wipe disk signatures"), ("wipefs", "-af", d.device)),
            Step(tr("Create GPT table"), ("sgdisk", "-Z", d.device)),
            Step(tr("Create EFI partition"), ("sgdisk", f"-n1:0:+{d.efi_size}", "-t1:ef00", "-c1:EFI", d.device)),
        ]
        efi = partition(d.device, 1)
        number = 2
        if d.swap == "partition":
            swap_part = partition(d.device, number)
            steps.append(Step(tr("Create swap partition"), ("sgdisk", f"-n{number}:0:+{d.swap_size}G", f"-t{number}:8200", f"-c{number}:SWAP", d.device)))
            number += 1
        root = partition(d.device, number)
        end = f"+{d.root_size}G" if d.separate_home else "0"
        steps.append(Step(tr("Create root partition"), ("sgdisk", f"-n{number}:0:{end}", f"-t{number}:8300", f"-c{number}:ROOT", d.device)))
        if d.separate_home:
            number += 1
            home = partition(d.device, number)
            steps.append(Step(tr("Create /home partition"), ("sgdisk", f"-n{number}:0:0", f"-t{number}:8302", f"-c{number}:HOME", d.device)))
        steps += [
            Step(tr("Reload partition table"), ("partprobe", d.device)),
            Step(tr("Format EFI"), ("mkfs.fat", "-F32", efi)),
        ]
    else:
        efi, root = d.efi, d.root
        home = d.home if d.separate_home else ""
        swap_part = d.swap_partition if d.swap == "partition" else ""

    mapper = root
    if d.encrypt:
        steps += [
            Step(tr("Create encrypted volume (LUKS2)"), ("cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode", "--key-file=-", root), stdin=secrets.disk_password, secret=True),
            Step(tr("Open encrypted volume"), ("cryptsetup", "open", "--key-file=-", root, MAPPER), stdin=secrets.disk_password, secret=True),
            Step(tr("Read encrypted volume UUID"), ("blkid", "-s", "UUID", "-o", "value", root), capture="luks_uuid"),
        ]
        mapper = MAPPER_PATH

    if d.mode == "auto" or d.format_root:
        steps.append(Step(tr("Format root ({})").format(d.filesystem), (*mkfs, mapper)))
    if home and d.mode == "auto":
        steps.append(Step(tr("Format /home"), (*mkfs, home)))
    if swap_part:
        steps += [
            Step(tr("Format swap"), ("mkswap", swap_part)),
            Step(tr("Enable swap"), ("swapon", swap_part)),
        ]
    steps.append(Step(tr("Read root UUID"), ("blkid", "-s", "UUID", "-o", "value", mapper), capture="root_uuid"))

    if btrfs_layout:
        steps += [
            Step(tr("Mount root to create subvolumes"), ("mount", mapper, MNT)),
            Step(tr("Create subvolume @"), ("btrfs", "subvolume", "create", f"{MNT}/@")),
        ]
        if not home:
            steps.append(Step(tr("Create subvolume @home"), ("btrfs", "subvolume", "create", f"{MNT}/@home")))
        steps += [
            Step(tr("Unmount temporary root"), ("umount", MNT)),
            Step(tr("Mount subvolume @"), ("mount", "-o", "subvol=@,compress=zstd", mapper, MNT)),
        ]
        if not home:
            steps.append(Step(tr("Mount subvolume @home"), ("mount", "--mkdir", "-o", "subvol=@home,compress=zstd", mapper, f"{MNT}/home")))
    else:
        steps.append(Step(tr("Mount root"), ("mount", mapper, MNT)))
    steps.append(Step(tr("Mount EFI"), ("mount", "--mkdir", "-o", "umask=0077", efi, f"{MNT}{layout.esp}")))
    if layout.shared:
        steps.append(Step(tr("Mount this system's folder on the EFI partition"), action=_bind_boot(layout)))
    if home:
        steps.append(Step(tr("Mount /home"), ("mount", "--mkdir", home, f"{MNT}/home")))
    if d.swap == "file":
        steps += _snapfile_steps(cfg)

    if cfg.mirror_countries:
        countries = ",".join(cfg.mirror_countries)
        steps += [
            Step(tr("Install reflector"), ("pacman", "-Sy", "--noconfirm", "--needed", "reflector"), retries=2),
            Step(
                tr("Sort mirrors ({})").format(countries),
                ("reflector", "--country", countries, "--protocol", "https", "--latest", "20", "--sort", "rate", "--save", "/etc/pacman.d/mirrorlist"),
                retries=2,
            ),
        ]

    # A kept EFI partition may still hold the microcode of an earlier system, which pacman refuses to replace.
    overwrite = ("--overwrite", "boot/*-ucode.img") if d.mode == "manual" else ()
    steps.append(Step(tr("Install base system"), ("pacstrap", "-K", MNT, *packages(cfg, gpu_vendors, microcode), *overwrite), retries=2))
    lib32 = multilib_packages(cfg, gpu_vendors)
    multilib = cfg.multilib or bool(cfg.multilib_packages)
    steps.append(Step(tr("Configure pacman"), action=_set_pacman(cfg, multilib)))
    if multilib:
        steps.append(Step(tr("Refresh package databases"), chroot("pacman", "-Syu", "--noconfirm", "--needed", *lib32), retries=2))
    steps.append(Step(tr("Generate fstab"), ("genfstab", "-U", MNT), out_file=f"{MNT}/etc/fstab", append=True))
    if layout.shared:
        steps.append(Step(tr("Adjust fstab for the shared EFI partition"), action=_bind_fstab(layout)))

    if d.encrypt:
        steps.append(Step(tr("Configure crypttab"), action=lambda ctx: _write("/etc/crypttab", f"{MAPPER} UUID={ctx['luks_uuid']} none luks\n")))
    steps += [
        Step(tr("Adjust initramfs hooks"), action=_set_hooks(d.encrypt)),
        Step(tr("Set language and keyboard"), action=lambda ctx: (
            _write("/etc/locale.conf", f"LANG={cfg.locale}\n"),
            _write("/etc/vconsole.conf", f"KEYMAP={cfg.keymap}\nFONT=lat9w-16\n"),
        )),
        *([Step(tr("Unlock amdgpu tuning"), action=lambda ctx: _write("/etc/modprobe.d/zzzyra-amdgpu.conf", "options amdgpu ppfeaturemask=0xfff7ffff\n"))] if cfg.amd_corectrl else []),
        Step(tr("Build initramfs"), chroot("mkinitcpio", "-P")),
        Step(tr("Set timezone"), chroot("ln", "-sf", f"/usr/share/zoneinfo/{cfg.timezone}", "/etc/localtime")),
        Step(tr("Sync clock"), chroot("hwclock", "--systohc")),
        Step(tr("Write locales"), action=_uncomment_locales((cfg.locale,))),
        Step(tr("Generate locales"), chroot("locale-gen")),
        Step(tr("Set hostname"), action=lambda ctx: (
            _write("/etc/hostname", f"{cfg.hostname}\n"),
            _write("/etc/hosts", f"127.0.0.1 localhost\n::1 localhost\n127.0.1.1 {cfg.hostname}.localdomain {cfg.hostname}\n"),
        )),
    ]

    accounts = [(cfg.username, cfg.sudo, secrets.user_password)]
    accounts += [(u.name, u.sudo, p) for u, p in zip(cfg.extra_users, secrets.extra_passwords)]
    for name, sudo, password in accounts:
        # GameMode's polkit rule and nice limit only apply to its group.
        member_of = [g for g, wanted in (("wheel", sudo), ("gamemode", cfg.game_mode)) if wanted]
        groups = ["-G", ",".join(member_of)] if member_of else []
        steps += [
            Step(tr("Create user {}").format(name), chroot("useradd", "-m", *groups, name)),
            Step(tr("Set password for {}").format(name), chroot("chpasswd"), stdin=f"{name}:{password}\n", secret=True),
        ]
    if secrets.root_password:
        steps.append(Step(tr("Set root password"), chroot("chpasswd"), stdin=f"root:{secrets.root_password}\n", secret=True))
    if any(sudo for _, sudo, _ in accounts):
        steps.append(Step(tr("Allow sudo for the wheel group"), action=lambda ctx: _write("/etc/sudoers.d/10-wheel", "%wheel ALL=(ALL:ALL) ALL\n", mode=0o440)))

    if cfg.network == "systemd-networkd":
        steps.append(Step(tr("Configure wired network"), action=_wired_network))
    if cfg.wifi_ssid:
        steps.append(Step(tr("Save Wi-Fi network"), action=_wifi(cfg, secrets.wifi_password)))
    steps += _service_steps(cfg)
    if d.swap == "zram":
        steps.append(Step(tr("Configure zram swap"), action=lambda ctx: _write("/etc/systemd/zram-generator.conf", "[zram0]\nzram-size = min(ram / 2, 4096)\n")))
    if cfg.amd_corectrl:
        steps.append(Step(tr("Configure CoreCtrl (polkit and autostart)"), action=lambda ctx: (
            _write(
                "/etc/polkit-1/rules.d/50-corectrl.rules",
                "polkit.addRule(function(action, subject) {\n"
                '    if ((action.id == "org.corectrl.helper.init" || action.id == "org.corectrl.helperkiller.init")'
                ' && subject.local && subject.active && subject.isInGroup("wheel")) {\n'
                "        return polkit.Result.YES;\n    }\n});\n",
            ),
            _write(
                "/etc/xdg/autostart/corectrl.desktop",
                "[Desktop Entry]\nType=Application\nName=CoreCtrl\nExec=corectrl --minimize-systray\nX-GNOME-Autostart-enabled=true\n",
            ),
        )))
    if cfg.game_mode:
        steps.append(Step(tr("Apply game mode tweaks"), action=lambda ctx: _write("/etc/sysctl.d/99-zzzyra-game.conf", "vm.max_map_count = 2147483642\n")))
    if cfg.snapshots:
        snapper = ("snapper", "--no-dbus", "-c", "root")
        steps += [
            Step(tr("Create snapper configuration"), chroot(*snapper, "create-config", "/")),
            Step(tr("Limit kept snapshots"), chroot(*snapper, "set-config", "TIMELINE_CREATE=no", "NUMBER_LIMIT=10", "NUMBER_LIMIT_IMPORTANT=5")),
            Step(tr("Enable snapshot cleanup"), chroot("systemctl", "enable", "snapper-cleanup.timer")),
            Step(tr("Disable hourly snapshots"), chroot("systemctl", "disable", "snapper-timeline.timer")),
        ]

    steps += [
        Step(tr("Copy Zzzyra components"), ("install", "-Dm644", SYSTEM_PACKAGE, f"{MNT}{CACHED_PACKAGE}")),
        Step(tr("Install Zzzyra components"), ("arch-chroot", MNT, "pacman", "-U", "--noconfirm", CACHED_PACKAGE)),
    ]
    if cfg.interface == "lume":
        steps += [
            Step(tr("Copy Lume"), ("install", "-Dm644", LUME_PACKAGE, f"{MNT}{CACHED_LUME}")),
            Step(tr("Install Lume"), ("arch-chroot", MNT, "pacman", "-U", "--noconfirm", CACHED_LUME), retries=2),
            # Its unit conflicts with the console's, and at boot either one could win.
            Step(tr("Free the console for the login screen"), chroot("systemctl", "disable", "getty@tty1.service")),
            Step(tr("Enable the login screen"), chroot("systemctl", "enable", "greetd.service")),
        ]

    if cfg.bootloader == "systemd-boot":
        steps += [
            Step(tr("Install systemd-boot"), action=_systemd_boot_install(efi, layout)),
            Step(tr("Create boot entry"), action=_systemd_boot_entries(cfg, layout)),
        ]
    elif cfg.bootloader == "grub":
        steps += [
            Step(tr("Configure GRUB"), action=_set_grub(cfg)),
            Step(tr("Install GRUB"), action=_grub(layout)) if layout.shared else
            Step(tr("Install GRUB"), chroot("grub-install", "--target=x86_64-efi", "--efi-directory=/boot", "--bootloader-id=Zzzyra")),
            Step(tr("Generate GRUB configuration"), chroot("grub-mkconfig", "-o", "/boot/grub/grub.cfg")),
        ]
    else:
        split_partition(efi)
        builder = _limine if cfg.bootloader == "limine" else _efistub
        steps.append(Step(tr("Install bootloader"), action=builder(cfg, layout, efi)))
    # systemd-boot installs its own.
    if cfg.bootloader != "systemd-boot":
        steps.append(Step(tr("Write fallback boot entry"), action=_fallback_boot(cfg, layout)))

    steps += _aur_steps(cfg)
    if cfg.network == "systemd-networkd":
        steps.append(Step(tr("Configure DNS"), action=_resolved_stub))
    if d.swap == "file":
        steps.append(Step(tr("Disable swap"), ("swapoff", swapfile(cfg))))
    if swap_part:
        steps.append(Step(tr("Disable swap"), ("swapoff", swap_part)))
    steps.append(Step(tr("Keep the installation log"), action=_keep_log, optional=True))
    steps.append(Step(tr("Unmount partitions"), ("umount", "-R", MNT)))
    if d.encrypt:
        steps.append(Step(tr("Close encrypted volume"), ("cryptsetup", "close", MAPPER)))
    return steps
