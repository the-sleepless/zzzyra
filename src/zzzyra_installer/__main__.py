import argparse
import json
from pathlib import Path

from zzzyra_installer.app import InstallerApp
from zzzyra_installer.i18n import LANGUAGES


def main() -> None:
    parser = argparse.ArgumentParser(prog="zzzyra-installer")
    parser.add_argument("--dry-run", action="store_true", help="simulate the installation without touching the disk")
    parser.add_argument("--lang", choices=[code for code, _ in LANGUAGES], help="installer language")
    parser.add_argument("--no-geoip", action="store_true", help="do not look up the location online")
    parser.add_argument("--config", type=Path, help="load a saved configuration")
    args = parser.parse_args()
    if args.config:
        try:
            if not isinstance(json.loads(args.config.read_text(encoding="utf-8")), dict):
                raise ValueError("not a saved configuration")
        except (OSError, ValueError) as error:
            parser.error(f"cannot load {args.config}: {error}")
    InstallerApp(dry_run=args.dry_run, lang=args.lang, online=not args.no_geoip, config_file=args.config).run()


if __name__ == "__main__":
    main()
