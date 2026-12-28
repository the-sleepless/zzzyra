from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from zzzyra_installer.config import DiskConfig, ExtraUser, InstallConfig
from zzzyra_installer.hardware import Disk, format_size
from zzzyra_installer.i18n import LANGUAGES, language, tr
from zzzyra_installer.lists import list_keymaps, list_locales, list_mirror_countries, list_timezones, locale_label
from zzzyra_installer.plan import LUME_PACKAGE, Secrets

SEP = "---"

PAGES = {
    "main": ["language", "locale", "keymap", "timezone", "mirrors", SEP, "disk", "network", "user", "hostname", "system", "apps", "extra_packages", SEP, "save", "install", "cancel"],
    "disk": ["disk_mode", "disk_device", "disk_cfdisk", "disk_root", "disk_efi", "disk_format", "disk_efi_size", "disk_home", "disk_home_part", "disk_root_size", "disk_fs", "disk_encrypt", "disk_password", "swap", "swap_part", "swap_size"],
    "network": ["network_backend", "wifi_ssid", "wifi_password", "ntp"],
    "user": ["user_name", "user_password", "user_sudo", "root_password", SEP, "extra_add", "extra_clear"],
    "system": ["gpu", "kernel", "bootloader", "audio", "multilib", "game_mode", "windows_compat", "amd_corectrl", "snapshots", "parallel", "color", "interface"],
    "apps": ["browser", "text_editor", "image_viewer", "pdf_viewer", "archiver", "flatpak", SEP, "bluetooth", "printing", "power", "firewall", "fonts"],
    "extra_packages": ["pkg_pacman", "pkg_aur"],
}
SECRET_KEYS = ("user_password", "disk_password", "root_password", "wifi_password", "extra_users")


@dataclass
class Setting:
    label: str
    kind: str
    detail: str
    options: Callable[[dict], list[tuple[object, str]]] | None = None
    default: object = ""
    visible: Callable[[dict], bool] | None = None


def _manual(state: dict) -> bool:
    return state["disk_mode"] == "manual"


def _auto(state: dict) -> bool:
    return state["disk_mode"] == "auto"


def build_settings(disks: list[Disk], timezone: str) -> dict[str, Setting]:
    def fixed(*pairs):
        return lambda state: [(value, tr(label)) for value, label in pairs]

    def yes_no(state):
        return [(True, tr("Yes")), (False, tr("No"))]

    def devices(state):
        return [(d.path, d.label()) for d in disks]

    def parts(state):
        return [(p.path, f"{p.path} {format_size(p.size)} {p.fstype or '?'} {p.label}".strip()) for d in disks for p in d.partitions]

    def names(source):
        return lambda state: [(name, name) for name in source()]

    def locales(state):
        return sorted(((name, locale_label(name)) for name in list_locales()), key=lambda o: o[1])

    def sizes(*values):
        return lambda state: [(v, f"{v} GiB") for v in values]

    interfaces = [("none", tr("None (console only)"))]
    if Path(LUME_PACKAGE).is_file():
        interfaces.insert(0, ("lume", "Lume"))

    def switch(label, detail, default=False, visible=None):
        return Setting(tr(label), "bool", tr(detail), yes_no, default, visible)

    def submenu(label, detail):
        return Setting(tr(label), "submenu", tr(detail))

    return {
        "language": Setting(tr("Installer language"), "choice", tr("Language of this interface."), lambda s: list(LANGUAGES), language()),
        "locale": Setting(tr("System language"), "search", tr("Locale of the installed system. Type to filter."), locales, "en_US.UTF-8"),
        "keymap": Setting(tr("Keyboard"), "search", tr("Keyboard layout. Type to filter."), names(list_keymaps), "us"),
        "timezone": Setting(tr("Timezone"), "search", tr("Pick a region then a city, or type to search all."), names(list_timezones), timezone),
        "mirrors": Setting(tr("Mirrors"), "multi", tr("Pacman mirror countries. Space toggles, Enter applies."), names(list_mirror_countries), ("Brazil",)),
        "disk": submenu("Disk", "Partitions, filesystem, encryption and swap."),
        "network": submenu("Network", "Backend, Wi-Fi and time sync."),
        "user": submenu("User", "Accounts, passwords and sudo."),
        "hostname": Setting(tr("Hostname"), "text", tr("Lowercase letters, digits and hyphen."), default="zzzyra"),
        "system": submenu("System", "GPU, kernel, bootloader and options."),
        "apps": submenu("Applications", "Optional. All off by default."),
        "extra_packages": submenu("Extra packages", "Pick packages from pacman and the AUR."),
        "disk_mode": Setting(tr("Mode"), "choice", tr("Automatic erases the whole disk. Manual uses existing partitions."), fixed(("auto", "Automatic (erases the disk)"), ("manual", "Manual")), "auto"),
        "disk_device": Setting(tr("Device"), "choice", tr("Disk used for the installation."), devices, ""),
        "disk_cfdisk": Setting(tr("Edit partitions (cfdisk)"), "action", tr("Opens cfdisk to create and delete partitions on the chosen disk."), visible=_manual),
        "disk_root": Setting(tr("Root partition"), "choice", tr("Partition used as /."), parts, "", _manual),
        "disk_efi": Setting(tr("EFI partition"), "choice", tr("Existing EFI partition."), parts, "", _manual),
        "disk_format": switch("Format root", "Erases the chosen root partition.", True, _manual),
        "disk_efi_size": Setting(tr("EFI size"), "choice", tr("Size of the boot partition."), lambda s: [(v, v) for v in ("512M", "1G", "2G")], "1G", _auto),
        "disk_home": switch("Separate /home", "Puts /home on its own partition."),
        "disk_home_part": Setting(tr("/home partition"), "choice", tr("Existing partition for /home. It is not formatted."), parts, "", lambda s: _manual(s) and s["disk_home"]),
        "disk_root_size": Setting(tr("Root size"), "choice", tr("The rest of the disk goes to /home."), sizes(30, 50, 80, 120, 200), 50, lambda s: _auto(s) and s["disk_home"]),
        "disk_fs": Setting(tr("Filesystem"), "choice", tr("ext4 is the default. btrfs creates @ and @home subvolumes."), lambda s: [("ext4", "ext4"), ("btrfs", "btrfs"), ("xfs", "XFS"), ("f2fs", "F2FS")], "ext4"),
        "disk_encrypt": switch("Encryption", "Encrypts root with LUKS2. Off by default."),
        "disk_password": Setting(tr("Encryption password"), "password", tr("Asked when the computer starts."), visible=lambda s: s["disk_encrypt"]),
        "swap": Setting("Swap", "choice", tr("zram compresses in memory and is the default."), fixed(("zram", "zram (memory)"), ("partition", "Partition"), ("file", "File"), ("none", "None")), "zram"),
        "swap_part": Setting(tr("Swap partition"), "choice", tr("Existing partition to be formatted as swap."), parts, "", lambda s: _manual(s) and s["swap"] == "partition"),
        "swap_size": Setting(tr("Swap size"), "choice", tr("Use at least your RAM size to hibernate."), sizes(2, 4, 8, 16, 32, 64), 8, lambda s: s["swap"] == "file" or (_auto(s) and s["swap"] == "partition")),
        "network_backend": Setting(tr("Network manager"), "choice", tr("Backend to install and enable."), lambda s: [("networkmanager", "NetworkManager"), ("systemd-networkd", "systemd-networkd")], "networkmanager"),
        "wifi_ssid": Setting(tr("Wi-Fi network"), "text", tr("Network name. Leave empty to use a cable.")),
        "wifi_password": Setting(tr("Wi-Fi password"), "password", tr("Connects now and saves to the installed system."), visible=lambda s: bool(s["wifi_ssid"])),
        "ntp": switch("Time sync (NTP)", "Sets the clock from the internet.", True),
        "user_name": Setting(tr("Username"), "text", tr("Lowercase letters, digits, _ and -."), default=""),
        "user_password": Setting(tr("Password"), "password", tr("User password, typed twice.")),
        "user_sudo": switch("Sudo access", "Adds the user to the wheel group.", True),
        "root_password": Setting(tr("Root password"), "password", tr("Optional. Without one, the root account stays locked.")),
        "extra_add": Setting(tr("Add user"), "action", tr("Creates another account.")),
        "extra_clear": Setting(tr("Remove extra users"), "action", tr("Discards the added accounts."), visible=lambda s: bool(s["extra_users"])),
        "gpu": Setting(tr("GPU driver"), "choice", tr("Automatic detects the GPU and picks the best driver."), fixed(("auto", "Automatic (detected)"), ("mesa", "Open source (detected)"), ("amd", "AMD / ATI (open source)"), ("intel", "Intel (open source)"), ("nvidia", "NVIDIA open kernel (Turing+)"), ("nouveau", "NVIDIA nouveau"), ("vm", "Virtual machine"), ("none", "No driver")), "auto"),
        "kernel": Setting("Kernel", "multi", tr("Zen is the gaming default. Space toggles, Enter applies."), lambda s: [("zen", "Zen"), ("lts", "LTS"), ("normal", "Normal"), ("hardened", "Hardened"), ("rt", "Real-time"), ("rt-lts", "Real-time LTS")], ("zen",)),
        "bootloader": Setting("Bootloader", "choice", tr("GRUB detects other systems (dual boot) with os-prober."), lambda s: [("systemd-boot", "systemd-boot"), ("grub", "GRUB"), ("limine", "Limine"), ("efistub", "EFISTUB")], "systemd-boot"),
        "audio": Setting(tr("Audio server"), "choice", tr("Both handle speakers and microphones. PipeWire is recommended."), lambda s: [("pipewire", "PipeWire"), ("pulseaudio", "PulseAudio")], "pipewire"),
        "multilib": switch("multilib repository", "32-bit libraries for Steam and games."),
        "game_mode": switch("Game mode", "Installs gamemode and tunes vm.max_map_count. No Proton or Wine."),
        "windows_compat": switch("Windows compatibility", "Installs Wine and winetricks to open .exe files."),
        "amd_corectrl": switch("CoreCtrl (AMD)", "Unlocks amdgpu clocks and fan control and installs CoreCtrl with autostart."),
        "snapshots": switch("Snapshots", "Taken before and after each update. Requires the btrfs filesystem.", False, lambda s: s["disk_fs"] == "btrfs"),
        "parallel": Setting(tr("Parallel downloads"), "choice", tr("How many packages pacman downloads at once."), lambda s: [(v, str(v)) for v in (1, 3, 5, 10)], 5),
        "color": switch("Colour in pacman", "Coloured terminal output.", True),
        "interface": Setting(tr("Graphical interface"), "choice", tr("Lume is the Zzzyra desktop, with the Zzzyra login screen."), fixed(*interfaces), interfaces[0][0]),
        "browser": Setting(tr("Web browser"), "choice", tr("Installed from the official repositories."), fixed(("none", "None"), ("firefox", "Firefox"), ("chromium", "Chromium")), "none"),
        "text_editor": switch("Text editor", "Kate and KWrite."),
        "image_viewer": switch("Image viewer", "Gwenview."),
        "pdf_viewer": switch("PDF reader", "Okular."),
        "archiver": switch("Archive manager", "Ark, for zip and other compressed files."),
        "flatpak": switch("Flatpak", "To install applications from Flathub, such as Sober."),
        "bluetooth": switch("Bluetooth", "bluez with its service enabled."),
        "printing": switch("Printing", "CUPS with socket activation."),
        "power": switch("Power profiles", "power-profiles-daemon."),
        "firewall": Setting("Firewall", "choice", tr("Blocks incoming connections. ufw is simple; firewalld uses network zones."), fixed(("none", "None"), ("ufw", "ufw"), ("firewalld", "firewalld")), "none"),
        "fonts": switch("Extra fonts", "Noto, emoji, DejaVu and Liberation."),
        "pkg_pacman": Setting(tr("Pacman packages"), "packages", tr("Official repositories. Space toggles, Enter applies."), default=()),
        "pkg_aur": Setting(tr("Sleep-AUR packages"), "packages", tr("Installed by sleep-aur. The AUR is community-maintained and unreviewed."), default=()),
        "save": Setting(tr("Save configuration"), "action", tr("Writes your choices to zzzyra-config.json, without passwords.")),
        "install": Setting(tr("Install"), "action", tr("Review the configuration and start installing.")),
        "cancel": Setting(tr("Cancel"), "action", tr("Quit without installing.")),
    }


def initial_state(timezone: str, settings: dict[str, Setting]) -> dict:
    state = {key: s.default for key, s in settings.items() if s.kind not in ("submenu", "action")}
    for key in SECRET_KEYS:
        state[key] = ""
    state["extra_users"] = ()
    state["timezone"] = timezone
    return state


def display_value(state: dict, key: str, settings: dict[str, Setting]) -> str:
    s = settings[key]
    if s.kind == "password":
        return tr("set") if state.get(key) else tr("not set")
    if s.kind == "bool":
        return tr("Yes") if state.get(key) else tr("No")
    if s.kind == "packages":
        chosen = state.get(key) or ()
        return tr("none") if not chosen else f"{len(chosen)}: " + ", ".join(sorted(chosen)[:30])
    if s.kind == "multi":
        labels = dict(s.options(state)) if key == "kernel" else {}
        return ", ".join(labels.get(v, v) for v in state.get(key) or ()) or tr("none (current list)")
    if key == "locale":
        return locale_label(state[key])
    if s.kind == "choice" and s.options:
        for value, label in s.options(state):
            if value == state.get(key):
                return label
        return tr("not defined")
    value = state.get(key)
    return str(value) if value not in (None, "") else tr("not defined")


def to_config(state: dict, repos: dict[str, str] | None = None) -> tuple[InstallConfig, Secrets]:
    repos = repos or {}
    pacman = tuple(sorted(state["pkg_pacman"]))
    disk = DiskConfig(
        mode=state["disk_mode"],
        device=state["disk_device"] or "",
        root=state["disk_root"] or "",
        efi=state["disk_efi"] or "",
        format_root=bool(state["disk_format"]),
        filesystem=state["disk_fs"],
        encrypt=bool(state["disk_encrypt"]),
        separate_home=bool(state["disk_home"]),
        home=state["disk_home_part"] or "",
        root_size=int(state["disk_root_size"]),
        efi_size=state["disk_efi_size"],
        swap=state["swap"],
        swap_partition=state["swap_part"] or "",
        swap_size=int(state["swap_size"]),
    )
    extra = state["extra_users"] or ()
    cfg = InstallConfig(
        locale=state["locale"],
        keymap=state["keymap"],
        mirror_countries=tuple(state["mirrors"]),
        timezone=state["timezone"],
        ntp=bool(state["ntp"]),
        hostname=state["hostname"],
        username=state["user_name"],
        sudo=bool(state["user_sudo"]),
        extra_users=tuple(ExtraUser(name, sudo) for name, _, sudo in extra),
        network=state["network_backend"],
        wifi_ssid=state["wifi_ssid"],
        kernels=tuple(state["kernel"]),
        bootloader=state["bootloader"],
        audio=state["audio"],
        gpu_driver=state["gpu"],
        multilib=bool(state["multilib"]),
        amd_corectrl=bool(state["amd_corectrl"]),
        game_mode=bool(state["game_mode"]),
        windows_compat=bool(state["windows_compat"]),
        snapshots=bool(state["snapshots"]) and state["disk_fs"] == "btrfs",
        bluetooth=bool(state["bluetooth"]),
        printing=bool(state["printing"]),
        power_profiles=bool(state["power"]),
        firewall=state["firewall"],
        fonts=bool(state["fonts"]),
        browser=state["browser"],
        text_editor=bool(state["text_editor"]),
        image_viewer=bool(state["image_viewer"]),
        pdf_viewer=bool(state["pdf_viewer"]),
        archiver=bool(state["archiver"]),
        flatpak=bool(state["flatpak"]),
        parallel_downloads=int(state["parallel"]),
        color=bool(state["color"]),
        interface=state["interface"],
        extra_packages=tuple(p for p in pacman if repos.get(p) != "multilib"),
        multilib_packages=tuple(p for p in pacman if repos.get(p) == "multilib"),
        aur_packages=tuple(sorted(state["pkg_aur"])),
        disk=disk,
    )
    secrets = Secrets(
        user_password=state["user_password"],
        disk_password=state["disk_password"],
        root_password=state["root_password"],
        wifi_password=state["wifi_password"],
        extra_passwords=tuple(password for _, password, _ in extra),
    )
    return cfg, secrets


def export_state(state: dict) -> dict:
    return {key: value for key, value in state.items() if key not in SECRET_KEYS and key != "language"}


def import_state(state: dict, saved: dict) -> None:
    for key, value in saved.items():
        if key == "firewall" and isinstance(value, bool):
            value = "ufw" if value else "none"
        if key in state and key not in SECRET_KEYS and key != "language":
            state[key] = tuple(value) if isinstance(value, list) else value
