import json
import urllib.request
from functools import lru_cache
from pathlib import Path

from zzzyra_installer.hardware import _run

MIRROR_STATUS_URL = "https://archlinux.org/mirrors/status/json/"
SUPPORTED_LOCALES = Path("/usr/share/i18n/SUPPORTED")
ZONE_TABLE = Path("/usr/share/zoneinfo/zone1970.tab")
KEYMAP_DIR = Path("/usr/share/kbd/keymaps")
MIRRORLIST = Path("/etc/pacman.d/mirrorlist")
LOCALE_DIR = Path("/usr/share/i18n/locales")


@lru_cache(maxsize=None)
def locale_label(name: str) -> str:
    base = name.replace(".UTF-8", "")
    fields = {}
    try:
        with (LOCALE_DIR / base).open(encoding="utf-8", errors="ignore") as source:
            for line in source:
                parts = line.split(maxsplit=1)
                if len(parts) == 2 and parts[0] in ("language", "territory"):
                    fields[parts[0]] = parts[1].strip().strip('"')
                if len(fields) == 2:
                    break
    except OSError:
        pass
    if "language" not in fields:
        return name
    territory = f" ({fields['territory']})" if fields.get("territory") else ""
    return f"{fields['language']}{territory} · {base}"


@lru_cache
def list_timezones() -> tuple[str, ...]:
    zones = _run(["timedatectl", "--no-pager", "list-timezones"]).split()
    if not zones and ZONE_TABLE.exists():
        rows = ZONE_TABLE.read_text(encoding="utf-8").splitlines()
        zones = [r.split("\t")[2] for r in rows if r and not r.startswith("#")]
    return tuple(sorted({*zones, "UTC"}))


@lru_cache
def list_keymaps() -> tuple[str, ...]:
    keymaps = _run(["localectl", "--no-pager", "list-keymaps"]).split()
    if not keymaps:
        keymaps = [p.name.split(".map")[0] for p in KEYMAP_DIR.rglob("*.map.gz")]
    return tuple(sorted(set(keymaps))) or ("br-abnt2", "us")


@lru_cache
def list_locales() -> tuple[str, ...]:
    names = []
    if SUPPORTED_LOCALES.exists():
        for line in SUPPORTED_LOCALES.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == "UTF-8" and parts[0] != "C.UTF-8":
                names.append(parts[0])
    return tuple(sorted(names)) or ("en_US.UTF-8", "pt_BR.UTF-8")


def _remote_countries() -> set[str]:
    try:
        with urllib.request.urlopen(MIRROR_STATUS_URL, timeout=6) as response:
            data = json.load(response)
    except (OSError, ValueError):
        return set()
    return {m["country"] for m in data.get("urls", []) if m.get("country") and m.get("active")}


def _local_countries() -> set[str]:
    if not MIRRORLIST.exists():
        return set()
    names = set()
    for line in MIRRORLIST.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            if name and name != "Worldwide" and not name.startswith(("Arch Linux", "Generated")):
                names.add(name)
    return names


@lru_cache
def list_mirror_countries() -> tuple[str, ...]:
    names = _remote_countries() or _local_countries() or {"Brazil", "United States"}
    return tuple(sorted(names))
