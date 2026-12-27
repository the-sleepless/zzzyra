# Contributing to Zzzyra

## Reporting a bug

Open an issue with the ISO version or commit, the hardware or virtual machine, the chosen options and what happened. Attach the installer log after removing personal data. Vulnerabilities go through [SECURITY.md](SECURITY.md), never a public issue.

## Proposing a change

Open an issue before large changes. Zzzyra stays without bloat: anything heavy or running in the background is optional and off by default. The desktop is developed in the [Lume repository](https://github.com/the-sleepless/lume).

## Building and testing

Python 3.11 or newer. The commands are in [docs/testing.md](docs/testing.md).

The installer erases disks: test real runs only in a virtual machine.

## Code and translations

- Everything is in English; other languages exist only as translation files.
- Packages come from the official Arch repositories.
- Keep comments rare and about why, not what.
- Interface text goes through `tr()` and needs a line in every file of `src/zzzyra_installer/po/`. To add a language, copy `pt.po`, add the language to `LANGUAGES` in `i18n.py` and run the tests.

## Pull requests

One subject per pull request, with [Conventional Commits](https://www.conventionalcommits.org/) messages (`feat:`, `fix:`, `docs:`). Say what you tested and on what, and update the documentation when behavior changes.

Contributions are accepted under [GPL-3.0-or-later](LICENSE).
