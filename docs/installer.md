# Installer (TUI)

archinstall style.

## Layout

- Installer name and version at the top; key hints in the footer.
- Menu on the left. Items with a submenu (marked `›`) open their own screen, with back.
- Right panel with the explanation and current value. On submenus it shows the values of all items.
- On Disk and Install, a map shows how the disk will look and what will be erased.
- Install says what is missing, shows the summary to confirm and then the progress.
- The summary title is centered and highlighted; during installation three animated dots show it is running.
- Must work on the Linux console (16 colors), with the Terminus font.

## Menu

Installer language, system language, keyboard, timezone and mirrors; Disk, Network, User, Hostname, System, Applications and Extra packages; Save configuration, Install and Cancel.

## Options

- Language, keyboard, timezone and mirrors are prefilled from the user's location. The installer is in English, Portuguese, Spanish, French or German, following the locale. Translating: see [CONTRIBUTING.md](../CONTRIBUTING.md).
- Disk: automatic (erases the disk) or manual (existing partitions, with cfdisk). Floppies, zram, disks under 4 GiB and the installation medium are hidden.
- Filesystem: ext4 (default), Btrfs, XFS or F2FS.
- LUKS2 encryption: optional, off by default.
- Separate `/home`: optional, off by default; not together with encryption. In automatic mode the root and EFI sizes are chosen.
- Swap: zram (default), partition, file or none. On Btrfs the file has its own subvolume, so snapshots keep working.
- Network: NetworkManager (default) or systemd-networkd, Wi-Fi and NTP. With systemd-networkd, wired network uses DHCP and DNS goes through systemd-resolved.
- User and password created by the user, with options for sudo, root password and extra users.
- Audio: PipeWire (default) or PulseAudio, both with microphone support; `sof-firmware` is always installed.
- Kernel (one or more): Zen (default), LTS, normal, Hardened, Real-time or Real-time LTS.
- Bootloader: systemd-boot (default), GRUB (dual boot via os-prober), Limine or EFISTUB.
- In manual mode, an EFI partition that already holds another Linux's kernels is shared: it is mounted at `/efi` and a folder of it, `zzzyra/<id>`, at `/boot`, so nothing of the other system is overwritten. Too little free space stops the installation before anything is written.
- Every bootloader also gets the file the firmware tries when it has lost the boot entry (`EFI/BOOT/BOOTX64.EFI`). Another system's file there is never overwritten; a unified image left by an earlier Zzzyra is replaced, except on a shared EFI partition, where that system is still installed.
- GPU driver: detected and preselected (see [gpu-amd.md](gpu-amd.md)).
- pacman: multilib repository (off by default), parallel downloads (5) and colored output (on).
- Graphical interface: Lume, selected by default when the ISO carries its package, or none (console only).
- Login screen, installed and enabled with Lume: `greetd` running `system/zzzyra-greeter` (configuration in `system/greetd.toml`, applied by a drop-in of `greetd.service`). It asks for a password; Left and Right pick among the accounts of people; F1 powers off and F2 restarts. Kernel messages below "critical" are not written over it or the consoles (`system/zzzyra-console.conf`); `journalctl -k` has them. It starts Lume; `session=<command>` in `/etc/zzzyra/greeter.conf` starts something else.
- A system installed with Ly moves to it at the next boot after the update (`system/zzzyra-login`). Ly stays installed: `sudo systemctl disable greetd && sudo systemctl enable ly@tty1` goes back.
- Optional AMD support, game mode and Windows compatibility (see their pages).
- Applications, all off by default: Bluetooth, printing, power profiles, firewall (ufw or firewalld), fonts, web browser (Firefox or Chromium), Kate (with KWrite), Gwenview, Okular, Ark and Flatpak (Arch's package comes with Flathub set up).
- Extra packages: pacman and AUR lists with search; Space toggles and Enter applies.
- AUR helper: sleep-aur, always installed (see [aur.md](aur.md)).
- Snapshots (Snapper, Btrfs only): optional. `snap-pac` takes one before and after each pacman transaction and the cleanup timer keeps 10; no hourly snapshots. `zzzyra-restore` (in `zzzyra-system`) lists them and puts the system back in one: `/home` is not touched, the kernels and initramfs on the EFI partition are rebuilt to match, and the system as it was is kept in an `@.before-<date>` subvolume (delete it once satisfied).

## Behavior

- Installing requires ticking the notice in the summary (see [TERMS.md](../TERMS.md)).
- UEFI only.
- Installs the `zzzyra-system` package (see [architecture.md](architecture.md)).
- The installed system console uses the `lat9w-16` font, which has accented characters.
- No recovery mode.
- Basic errors are handled automatically: steps are retried and optional ones become warnings.
- The configuration can be saved (without passwords) and reopened with `--config`.
