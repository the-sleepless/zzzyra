# Privacy

Zzzyra has no telemetry, account, ads or server of its own. The project does not receive or store your data.

To work, the installer and the system talk to third-party services, which receive your IP address and follow their own policies.

## During installation

| Service | When | Purpose |
|---|---|---|
| ipapi.co | When the installer opens | Suggest language, keyboard, timezone and mirrors. Disable with `zzzyra-installer --no-geoip` |
| archlinux.org | When listing or ranking mirrors | Arch mirror list |
| geo.mirror.pkgbuild.com | When listing packages | Arch package names |
| aur.archlinux.org | When listing or installing from the AUR | Package names and sources |
| Arch mirrors | During installation | Download packages |
| github.com | When building the ISO (builders only) | Download sleep-aur |

The ISO is also an Arch system: it syncs the clock (NTP) and tests the connection as Arch does by default.

## On the installed system

- `pacman` and `sleep-aur` talk to the Arch mirrors and the AUR when you ask.
- `zzzyra-update` talks to GitHub when you run it or press the button in Settings, and once a day only if you choose to be reminded or to update automatically.
- NetworkManager checks connectivity at `ping.archlinux.org` (Arch default).
- Time synchronization (NTP) can be turned off in the installer.

## What stays on your computer

- Passwords are not written to the log or to the saved configuration file.
- The file written by "Save configuration" contains your choices, including the username and Wi-Fi network. Review it before sharing.
- The Wi-Fi password is stored on the installed system so the connection works.
- The installation log is at `/var/log/zzzyra-install.log`. A successful installation keeps a copy on the installed system, readable by root only; in the ISO session it disappears on shutdown.

## Contact

Questions: open an issue in the project repository, without personal data.
