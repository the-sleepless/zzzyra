# Zzzyra

Arch-based Linux system focused on gaming and performance, without bloat. This repository holds its installer, its system package and the ISO build; the desktop, [Lume](https://github.com/the-sleepless/lume), has its own repository.

## [⬇ Download the installer ISO](https://github.com/the-sleepless/zzzyra/releases/latest)

**Beta, for testing.** The current ISO has been installed in virtual machines only, and the installer can erase disks: use a computer with nothing important on it.

![Lume, the desktop of Zzzyra](https://raw.githubusercontent.com/the-sleepless/lume/main/docs/screenshots/desktop.png)

## Status

Phase 1: installer TUI and boot tests. The installer offers the [Lume](https://github.com/the-sleepless/lume) interface when the ISO carries its package (installation, login screen and first session tested in a virtual machine).

0.1.0 Beta 5 is published. Its ISO installed and booted in a virtual machine (UEFI), with automatic disks, ext4 and systemd-boot; btrfs, LUKS and the four bootloaders were tested with earlier ISOs; restoring a snapshot was tested with systemd-boot and with Limine on LUKS. The installation from the current ISO was not tested on real hardware.

## Installing

Requirements: a 64-bit PC with UEFI, Secure Boot turned off and an internet connection. Minimum memory and disk sizes have not been measured; the tests used 6 GiB and a 40 GiB disk.

1. Download the ISO and its `.sha256` file, then check it: `sha256sum -c zzzyra-*.iso.sha256`.
2. Write it to a USB stick with a tool such as Ventoy, or `dd` (this erases the stick).
3. Start the computer from the stick and follow the installer. Automatic mode erases the chosen disk: keep a backup.

Screenshots of the desktop are in the [Lume README](https://github.com/the-sleepless/lume#readme).

## Reporting a problem

Open an issue with the bug report form. Attach:

- The version: `pacman -Q zzzyra-system lume`, or the name of the ISO file.
- If the installation failed: `/var/log/zzzyra-install.log`. Copy it before turning the computer off; with a second USB stick at `/dev/sdX1`, run `mount /dev/sdX1 /media && cp /var/log/zzzyra-install.log /media/ && umount /media`.
- On the installed system: `sudo cat /var/log/zzzyra-install.log` and `journalctl -b -p warning`.
- If Lume crashed: `~/.local/state/lume/crash.log`.

Read the files before attaching them and remove personal data such as usernames and network names.

## Running

Simulate the installer without writing to disk:

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/zzzyra-installer --dry-run
```

Tests: `.venv/bin/pytest`

Build the ISO (needs `archiso`; asks for sudo) and boot it in a VM (needs `qemu-desktop`):

```bash
scripts/build-iso.sh
scripts/test-vm.sh
scripts/test-vm.sh --installed
```

For testing, `scripts/build-iso.sh --fast` builds the ISO quicker but larger. Release ISOs are built without it. `scripts/build-iso-fast.sh` does the same, offering to install `archiso` first and clearing the leftovers of a failed build.

## Documentation

| Document | Content |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Repository layout and how an installation runs |
| [docs/installer.md](docs/installer.md) | Installer specification |
| [docs/testing.md](docs/testing.md) | Running the tests and testing in a VM |
| [docs/gpu-amd.md](docs/gpu-amd.md) | GPU drivers and AMD options |
| [docs/game-mode.md](docs/game-mode.md) | Game mode and Windows compatibility |
| [docs/aur.md](docs/aur.md) | sleep-aur integration |

## Contributing

Bug reports, translations and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License and notices

Code under [GPL-3.0-or-later](LICENSE). No warranty: the installer can erase entire disks, so back up first.

Zzzyra is an independent project based on Arch Linux, with no affiliation or official support from Arch Linux. "Arch Linux" is a trademark of its owners. Installed packages have their own licenses.

[Terms](TERMS.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md)
