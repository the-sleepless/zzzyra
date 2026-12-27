# Architecture

## Layout

| Path | Content |
|---|---|
| `src/zzzyra_installer/` | Text installer (Python, Textual) |
| `tests/` | Installer tests |
| `iso/` | Files added to the archiso profile |
| `system/` | `zzzyra-system` package: `zzzyra-update`, `zzzyra-restore`, the login screen, the console log level and a pinned sleep-aur |
| `scripts/` | Package, ISO, test VM and release scripts |

## Installer

| Module | Responsibility |
|---|---|
| `__main__.py`, `app.py`, `screens.py`, `widgets.py`, `pickers.py` | Command line and interface |
| `menu.py` | Settings shown, their choices and visibility |
| `config.py` | The chosen configuration and its validation |
| `plan.py` | Turns a configuration into the ordered list of commands |
| `executor.py` | Runs that list, logs it and cleans up on failure |
| `hardware.py`, `diskmap.py` | Disk and GPU detection, read-only inspection of a kept EFI partition (it decides the boot layout), partition preview |
| `location.py`, `lists.py`, `packages.py` | Location defaults; locale, keyboard, mirror and package lists |
| `i18n.py`, `po/` | Translations |

## Flow

Interface → `config.py` validates → `plan.py` builds the steps → `executor.py` runs them on `/mnt`. Only the executor changes the machine, so `--dry-run` shows the same plan without writing. Passwords stay in memory, are passed to commands on standard input and are never saved or logged.

## Updates

`zzzyra-update` downloads `zzzyra-system` (and `lume`, if installed) from the latest GitHub release and installs only packages signed with the project key. `scripts/release.sh` builds those files.
