import pytest

import zzzyra_installer.plan as plan_module
from zzzyra_installer.config import ConfigError, DiskConfig, InstallConfig
from zzzyra_installer.hardware import Esp, mounts_at_boot
from zzzyra_installer.i18n import tr
from zzzyra_installer.hardware import keyfile_value
from zzzyra_installer.plan import Secrets, build_plan, gpu_packages, packages, partition

SECRETS = Secrets(user_password="user-secret", disk_password="disk-secret")


def cfg(disk=None, **kw):
    base = dict(username="sleep")
    base.update(kw)
    return InstallConfig(disk=disk or DiskConfig(mode="auto", device="/dev/sda"), **base)


def argvs(plan):
    return [" ".join(s.argv) for s in plan if s.argv]


def test_partition_naming():
    assert partition("/dev/sda", 1) == "/dev/sda1"
    assert partition("/dev/nvme0n1", 2) == "/dev/nvme0n1p2"


def test_auto_plan_wipes_and_installs_base():
    commands = argvs(build_plan(cfg(), SECRETS))
    assert "wipefs -af /dev/sda" in commands
    assert any(c.startswith("pacstrap -K /mnt") and "linux-zen" in c for c in commands)
    assert "mkfs.fat -F32 /dev/sda1" in commands
    assert "mkfs.ext4 -F /dev/sda2" in commands
    assert commands[-1] == "umount -R /mnt"


def test_manual_plan_never_wipes_disk():
    disk = DiskConfig(mode="manual", root="/dev/sdb3", efi="/dev/sdb1", format_root=True)
    commands = argvs(build_plan(cfg(disk=disk), SECRETS))
    assert not any(c.startswith(("wipefs", "sgdisk")) for c in commands)
    assert "mkfs.ext4 -F /dev/sdb3" in commands
    assert "mount --mkdir -o umask=0077 /dev/sdb1 /mnt/boot" in commands


def test_manual_without_format_keeps_filesystem():
    disk = DiskConfig(mode="manual", root="/dev/sdb3", efi="/dev/sdb1", format_root=False)
    commands = argvs(build_plan(cfg(disk=disk), SECRETS))
    assert not any(c.startswith("mkfs.") and "/dev/sdb3" in c for c in commands)


def test_encryption_passes_password_only_by_stdin():
    disk = DiskConfig(mode="auto", device="/dev/sda", encrypt=True)
    plan = build_plan(cfg(disk=disk), SECRETS)
    assert any(s.argv and s.argv[:2] == ("cryptsetup", "luksFormat") for s in plan)
    for step in plan:
        if step.argv:
            assert "disk-secret" not in " ".join(step.argv)
            assert "user-secret" not in " ".join(step.argv)
    assert sorted(s.stdin for s in plan if s.stdin) == sorted(["disk-secret", "disk-secret", "sleep:user-secret\n"])


def test_user_password_goes_through_chpasswd_stdin():
    plan = build_plan(cfg(), SECRETS)
    chpasswd = [s for s in plan if s.argv and s.argv[-1] == "chpasswd"]
    assert chpasswd and chpasswd[0].stdin == "sleep:user-secret\n"
    assert chpasswd[0].secret


def test_btrfs_creates_subvolumes():
    disk = DiskConfig(mode="auto", device="/dev/sda", filesystem="btrfs")
    commands = argvs(build_plan(cfg(disk=disk), SECRETS))
    assert "btrfs subvolume create /mnt/@" in commands
    assert "btrfs subvolume create /mnt/@home" in commands


def test_grub_bootloader_installs_grub():
    commands = argvs(build_plan(cfg(bootloader="grub"), SECRETS))
    assert any(c.startswith("arch-chroot /mnt grub-install") for c in commands)
    assert any("os-prober" in c and "fuse3" in c for c in commands)


def test_lts_kernel_is_installed():
    commands = argvs(build_plan(cfg(kernels=("lts",)), SECRETS))
    assert any(c.startswith("pacstrap") and " linux-lts" in c for c in commands)


def test_nvidia_on_zen_uses_dkms_and_headers():
    pkgs = gpu_packages("auto", frozenset({"nvidia"}), ("zen",))
    assert "nvidia-open-dkms" in pkgs and "linux-zen-headers" in pkgs
    assert "mesa" not in pkgs


def test_amd_auto_uses_mesa_and_radeon_vulkan():
    pkgs = gpu_packages("auto", frozenset({"amd"}), ("zen",))
    assert pkgs[:2] == ["mesa", "vulkan-radeon"]


def test_gpu_none_installs_nothing():
    assert gpu_packages("none", frozenset({"amd"}), ("zen",)) == []


def test_missing_passwords_are_rejected():
    with pytest.raises(ConfigError):
        build_plan(cfg(), Secrets(user_password=""))
    disk = DiskConfig(mode="auto", device="/dev/sda", encrypt=True)
    with pytest.raises(ConfigError):
        build_plan(cfg(disk=disk), Secrets(user_password="x", disk_password=""))


@pytest.mark.parametrize(
    "kw",
    [
        {"username": "Sleep!"},
        {"hostname": "-bad"},
        {"kernels": ("xanmod",)},
        {"network": "wicd"},
        {"gpu_driver": "x"},
        {"extra_packages": ("ok", "Bad Name")},
        {"snapshots": True},
    ],
)
def test_invalid_config_is_rejected(kw):
    with pytest.raises(ConfigError):
        build_plan(cfg(**kw), SECRETS)


def test_invalid_disk_is_rejected():
    with pytest.raises(ConfigError):
        build_plan(cfg(disk=DiskConfig(mode="auto", device="sda")), SECRETS)
    with pytest.raises(ConfigError):
        build_plan(cfg(disk=DiskConfig(mode="manual", root="/dev/sda1", efi="/dev/sda1")), SECRETS)
    with pytest.raises(ConfigError):
        build_plan(cfg(disk=DiskConfig(mode="manual", root="/dev/sda2", efi="/dev/sda1", format_root=False, encrypt=True)), SECRETS)


def test_multiple_kernels_and_extra_users():
    from zzzyra_installer.config import ExtraUser

    plan = build_plan(
        cfg(kernels=("zen", "lts"), extra_users=(ExtraUser("bia", True),)),
        Secrets(user_password="a", extra_passwords=("b",), root_password="c"),
    )
    commands = argvs(plan)
    assert any(" linux-zen linux-lts" in c for c in commands)
    assert "arch-chroot /mnt useradd -m -G wheel bia" in commands
    game = argvs(build_plan(cfg(game_mode=True), SECRETS))
    assert any("useradd -m -G wheel,gamemode " in c for c in game)
    stdins = [s.stdin for s in plan if s.stdin]
    assert "bia:b\n" in stdins and "root:c\n" in stdins


def test_multilib_enables_repo_and_lib32_drivers():
    plan = build_plan(cfg(multilib=True), SECRETS, gpu_vendors=frozenset({"amd"}))
    assert any("lib32-vulkan-radeon" in c for c in argvs(plan))


def test_pacman_conf_enables_multilib_only_section():
    from zzzyra_installer.plan import pacman_conf

    text = "#Color\n#ParallelDownloads = 5\n#[multilib-testing]\n#Include = /x\n#[multilib]\n#Include = /y\n"
    out = pacman_conf(text, 3, True, True)
    assert "\nParallelDownloads = 3\n" in out and out.startswith("Color\n")
    assert "[multilib]\nInclude = /y" in out
    assert "#[multilib-testing]\n#Include = /x" in out


def test_separate_home_and_swap_partition():
    disk = DiskConfig(device="/dev/nvme0n1", separate_home=True, swap="partition")
    commands = argvs(build_plan(cfg(disk=disk), SECRETS))
    assert "sgdisk -n2:0:+8G -t2:8200 -c2:SWAP /dev/nvme0n1" in commands
    assert "sgdisk -n3:0:+50G -t3:8300 -c3:ROOT /dev/nvme0n1" in commands
    assert "mount --mkdir /dev/nvme0n1p4 /mnt/home" in commands
    assert "swapoff /dev/nvme0n1p2" in commands


@pytest.mark.parametrize("loader", ["limine", "efistub"])
def test_other_bootloaders_add_a_step(loader):
    plan = build_plan(cfg(bootloader=loader), SECRETS)
    assert any(s.description == "Install bootloader" for s in plan)


def test_aur_packages_run_as_user_and_are_optional():
    plan = build_plan(cfg(aur_packages=("brave-bin",)), SECRETS)
    steps = [s for s in plan if s.argv and "sleep-aur" in s.argv]
    assert steps and steps[0].optional and "runuser" in steps[0].argv


@pytest.mark.parametrize("bootloader", ["systemd-boot", "grub", "limine", "efistub"])
def test_amd_tuning_is_written_before_initramfs_for_every_bootloader(bootloader):
    titles = [s.description for s in build_plan(cfg(bootloader=bootloader, amd_corectrl=True), SECRETS)]
    assert titles.index(tr("Unlock amdgpu tuning")) < titles.index(tr("Build initramfs"))
    assert tr("Unlock amdgpu tuning") not in [s.description for s in build_plan(cfg(bootloader=bootloader), SECRETS)]



def test_system_package_is_installed_before_aur_packages():
    commands = argvs(build_plan(cfg(aur_packages=("yay",)), SECRETS))
    package = next(i for i, c in enumerate(commands) if "pacman -U" in c and "zzzyra-system" in c)
    assert package < next(i for i, c in enumerate(commands) if "sleep-aur install" in c)


def test_networkd_configures_wired_dhcp_and_dns(tmp_path, monkeypatch):
    monkeypatch.setattr("zzzyra_installer.plan.MNT", str(tmp_path))
    plan = build_plan(cfg(network="systemd-networkd"), SECRETS)
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/resolv.conf").write_text("")
    for description in (tr("Configure wired network"), tr("Configure DNS")):
        next(s for s in plan if s.description == description).action({})
    wired = (tmp_path / "etc/systemd/network/20-wired.network").read_text()
    assert "Type=ether" in wired and "DHCP=yes" in wired
    assert str((tmp_path / "etc/resolv.conf").readlink()) == "../run/systemd/resolve/stub-resolv.conf"


def test_networkmanager_leaves_networkd_alone():
    descriptions = [s.description for s in build_plan(cfg(), SECRETS)]
    assert tr("Configure wired network") not in descriptions
    assert tr("Configure DNS") not in descriptions


def test_lume_installs_the_ly_login_screen():
    commands = argvs(build_plan(cfg(interface="lume"), SECRETS))
    assert any(c.startswith("pacstrap") and {"greetd", "kwallet-pam"} <= set(c.split()) for c in commands)
    assert "arch-chroot /mnt pacman -U --noconfirm /var/cache/pacman/pkg/lume.pkg.tar.zst" in commands
    assert "arch-chroot /mnt systemctl disable getty@tty1.service" in commands
    assert "arch-chroot /mnt systemctl enable greetd.service" in commands


def test_console_only_has_no_login_screen():
    assert not any("greetd.service" in c or "getty@tty1" in c for c in argvs(build_plan(cfg(), SECRETS)))


def test_unknown_interface_is_rejected():
    with pytest.raises(ConfigError):
        build_plan(cfg(interface="other"), SECRETS)


@pytest.mark.parametrize("audio, present, absent", [("pipewire", "wireplumber", "pulseaudio"), ("pulseaudio", "pulseaudio", "wireplumber")])
def test_only_the_chosen_audio_server_is_installed(audio, present, absent):
    pkgs = packages(cfg(audio=audio), frozenset(), None)
    assert present in pkgs and absent not in pkgs and "sof-firmware" in pkgs


def test_pulseaudio_gets_its_bluetooth_module():
    assert "pulseaudio-bluetooth" in packages(cfg(audio="pulseaudio", bluetooth=True), frozenset(), None)


def test_unknown_audio_server_is_refused():
    with pytest.raises(ConfigError):
        cfg(audio="jack").validate()


def test_each_firewall_installs_and_enables_itself():
    for name in ("ufw", "firewalld"):
        plan = str(argvs(build_plan(cfg(firewall=name), SECRETS)))
        assert f"{name}.service" in plan
    assert "firewalld" not in str(argvs(build_plan(cfg(), SECRETS)))


def test_snapshots_follow_updates_and_are_pruned():
    disk = DiskConfig(mode="auto", device="/dev/vda", filesystem="btrfs")
    steps = build_plan(cfg(disk=disk, snapshots=True), SECRETS)
    commands = [" ".join(s.argv) for s in steps if s.argv]
    assert any("snap-pac" in c for c in commands)
    assert any(c.endswith("systemctl enable snapper-cleanup.timer") for c in commands)
    assert any(c.endswith("systemctl disable snapper-timeline.timer") for c in commands)
    assert any("TIMELINE_CREATE=no" in c for c in commands)


def test_everyday_applications_are_off_until_chosen():
    plain = " ".join(argvs(build_plan(cfg(), SECRETS)))
    apps = ("firefox", "kate", "gwenview", "okular", "ark", "flatpak")
    assert not any(f" {name} " in f" {plain} " for name in apps)
    chosen = cfg(browser="firefox", text_editor=True, image_viewer=True, pdf_viewer=True, archiver=True, flatpak=True)
    words = set(" ".join(argvs(build_plan(chosen, SECRETS))).split())
    assert set(apps) <= words
    assert any("mount --mkdir -o umask=0077" in c for c in argvs(build_plan(cfg(), SECRETS)))


@pytest.mark.parametrize("bootloader", ["systemd-boot", "grub", "limine", "efistub"])
def test_fallback_entry_only_where_the_bootloader_writes_none(bootloader):
    titles = [s.description for s in build_plan(cfg(bootloader=bootloader), SECRETS)]
    assert (tr("Write fallback boot entry") in titles) == (bootloader != "systemd-boot")


@pytest.mark.parametrize("bootloader", ["grub", "limine", "efistub"])
def test_fallback_entry_keeps_the_file_of_another_system(bootloader, tmp_path, monkeypatch):
    monkeypatch.setattr("zzzyra_installer.plan.MNT", str(tmp_path))
    monkeypatch.setattr("zzzyra_installer.plan.subprocess.run", lambda *a, **k: pytest.fail("ran a command"))
    loader = tmp_path / "boot/EFI/BOOT/BOOTX64.EFI"
    loader.parent.mkdir(parents=True)
    loader.write_bytes(b"other")
    plan = build_plan(cfg(bootloader=bootloader), SECRETS)
    next(s for s in plan if s.description == tr("Write fallback boot entry")).action({})
    assert loader.read_bytes() == b"other"


def test_efistub_fallback_is_a_unified_image(tmp_path, monkeypatch):
    monkeypatch.setattr("zzzyra_installer.plan.MNT", str(tmp_path))
    ran = []
    monkeypatch.setattr("zzzyra_installer.plan.subprocess.run", lambda argv, **k: ran.append(argv))
    preset = tmp_path / "etc/mkinitcpio.d/linux-zen.preset"
    preset.parent.mkdir(parents=True)
    preset.write_text("PRESETS=('default')\n#PRESETS=('default' 'fallback')\n")
    plan = build_plan(cfg(bootloader="efistub", kernels=("zen",)), SECRETS)
    next(s for s in plan if s.description == tr("Write fallback boot entry")).action({"root_uuid": "abc"})
    assert "root=UUID=abc" in (tmp_path / "etc/kernel/cmdline").read_text()
    assert 'efiboot_uki="/boot/EFI/BOOT/BOOTX64.EFI"' in preset.read_text()
    assert ran and ran[0][-3:] == ("mkinitcpio", "-p", "linux-zen")


@pytest.mark.parametrize("before, after", [
    (b"other", b"other"),
    (b"MZ\nID=zzzyra\n", b"systemd-boot"),
    (None, b"systemd-boot"),
])
def test_systemd_boot_keeps_the_fallback_of_another_system(before, after, tmp_path, monkeypatch):
    monkeypatch.setattr("zzzyra_installer.plan.MNT", str(tmp_path))
    loader = tmp_path / "boot/EFI/BOOT/BOOTX64.EFI"
    loader.parent.mkdir(parents=True)
    if before is not None:
        loader.write_bytes(before)
    ran = []
    monkeypatch.setattr("zzzyra_installer.plan.subprocess.run",
                        lambda argv, **k: (ran.append(argv), "bootctl" in argv and loader.write_bytes(b"systemd-boot")))
    plan = build_plan(cfg(bootloader="systemd-boot"), SECRETS)
    next(s for s in plan if s.description == tr("Install systemd-boot")).action({})
    assert loader.read_bytes() == after
    assert ran[-1][0] == "efibootmgr" and ran[-1][-1] == r"\EFI\systemd\systemd-bootx64.efi"


def test_fallback_entry_replaces_an_old_zzzyra_image(tmp_path, monkeypatch):
    monkeypatch.setattr("zzzyra_installer.plan.MNT", str(tmp_path))
    source = tmp_path / "usr/share/limine/BOOTX64.EFI"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"limine")
    loader = tmp_path / "boot/EFI/BOOT/BOOTX64.EFI"
    loader.parent.mkdir(parents=True)
    loader.write_bytes(b"MZ\nID=zzzyra\n")
    plan = build_plan(cfg(bootloader="limine"), SECRETS)
    next(s for s in plan if s.description == tr("Write fallback boot entry")).action({})
    assert loader.read_bytes() == b"limine"


def test_kept_efi_partition_may_hold_old_microcode():
    manual = DiskConfig(mode="manual", efi="/dev/sda1", root="/dev/sda2")
    for disk, expected in ((manual, True), (None, False)):
        plan = build_plan(cfg(disk=disk), SECRETS, microcode="intel-ucode")
        argv = next(s.argv for s in plan if s.description == tr("Install base system"))
        assert ("boot/*-ucode.img" in argv) is expected



def test_microcode_goes_inside_the_initramfs(tmp_path, monkeypatch):
    monkeypatch.setattr(plan_module, "MNT", str(tmp_path))
    conf = tmp_path / "etc/mkinitcpio.conf"
    conf.parent.mkdir(parents=True)
    conf.write_text("HOOKS=(base)\n")
    plan_module._set_hooks(False)({})
    assert "autodetect microcode " in conf.read_text()


def shared_plan(**kw):
    disk = DiskConfig(mode="manual", root="/dev/sdb3", efi="/dev/sdb1", format_root=True)
    kw.setdefault("esp", Esp(shared=True, free=10**9))
    esp = kw.pop("esp")
    return build_plan(cfg(disk=disk, **kw), SECRETS, esp=esp)


def test_shared_efi_partition_is_not_mounted_over_boot():
    plan = shared_plan()
    commands = argvs(plan)
    assert "mount --mkdir -o umask=0077 /dev/sdb1 /mnt/efi" in commands
    assert not any(c.endswith("/dev/sdb1 /mnt/boot") for c in commands)


def test_own_efi_partition_stays_at_boot():
    commands = argvs(shared_plan(esp=Esp(shared=False, free=10**9)))
    assert "mount --mkdir -o umask=0077 /dev/sdb1 /mnt/boot" in commands


def test_full_efi_partition_stops_before_anything_is_written():
    with pytest.raises(ConfigError):
        shared_plan(esp=Esp(free=10 * 1024**2))


def test_reinstall_counts_the_files_it_replaces():
    kept = (("vmlinuz-linux-zen", 50 * 1024**2), ("initramfs-linux-zen.img", 60 * 1024**2))
    assert shared_plan(esp=Esp(free=10 * 1024**2, reusable=kept))


def test_fstab_binds_the_system_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(plan_module, "MNT", str(tmp_path))
    fstab = tmp_path / "etc/fstab"
    fstab.parent.mkdir(parents=True)
    fstab.write_text("UUID=a / ext4 rw 0 1\nUUID=b /efi vfat rw 0 2\nUUID=b /boot vfat rw 0 2\n")
    plan_module._bind_fstab(plan_module.BootLayout(True))({"root_uuid": "12345678-aaaa"})
    assert fstab.read_text().splitlines()[-1] == "/efi/zzzyra/12345678 /boot none bind 0 0"
    assert "UUID=b /boot" not in fstab.read_text()


def test_fstab_tells_a_reinstall_from_another_system():
    assert mounts_at_boot("UUID=A /boot vfat rw 0 2\n", {"UUID=A"})
    assert not mounts_at_boot("UUID=B /boot vfat rw 0 2\n# UUID=A /boot\n", {"UUID=A"})


def test_btrfs_swap_file_has_its_own_subvolume():
    disk = DiskConfig(device="/dev/sda", filesystem="btrfs", swap="file")
    steps = build_plan(cfg(disk=disk, snapshots=True), SECRETS)
    commands = argvs(steps)
    assert "swapon /mnt/swap/swapfile" in commands
    assert "swapoff /mnt/swap/swapfile" in commands
    assert [s.description for s in steps].index("Create swap subvolume") < [s.description for s in steps].index("Create swap file")


def test_wifi_values_are_escaped_for_key_files():
    assert keyfile_value(" a\\b\tc") == "\\sa\\\\b\\tc"
    assert keyfile_value("plain pass") == "plain pass"
