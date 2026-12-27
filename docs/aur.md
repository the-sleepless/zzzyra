# sleep-aur integration

Repository: https://github.com/the-sleepless/sleep-aur (own AUR helper written in Bash).

## Rules

- sleep-aur is mandatory: it ships on every Zzzyra system.
- Delivery: the ISO carries the `zzzyra-system` package, with a pinned sleep-aur release verified by SHA-256 (in `system/PKGBUILD`). Nothing is downloaded from GitHub during installation.
- Updates: the system update command also updates sleep-aur.
- AUR packages chosen in the installer are installed as the created user, with a temporary `sudo` rule (`pacman` only), removed at the end. If one fails, installation continues and warns.
- AUR packages are an exception to the official repository rule (D1). They are only installed by sleep-aur, when the user asks.
