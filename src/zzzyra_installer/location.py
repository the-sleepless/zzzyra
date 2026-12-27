import json
import os
import urllib.request
from typing import NamedTuple

from zzzyra_installer.hardware import _run, detect_timezone
from zzzyra_installer.i18n import language_for
from zzzyra_installer.lists import list_keymaps, list_locales, list_timezones

GEOIP_URL = "https://ipapi.co/json/"
COUNTRIES = {
    "BR": ("pt_BR.UTF-8", "br-abnt2", "Brazil"),
    "PT": ("pt_PT.UTF-8", "pt-latin1", "Portugal"),
    "US": ("en_US.UTF-8", "us", "United States"),
    "GB": ("en_GB.UTF-8", "uk", "United Kingdom"),
    "ES": ("es_ES.UTF-8", "es", "Spain"),
    "MX": ("es_MX.UTF-8", "la-latin1", "Mexico"),
    "AR": ("es_AR.UTF-8", "la-latin1", "Argentina"),
    "CL": ("es_CL.UTF-8", "la-latin1", "Chile"),
    "CO": ("es_CO.UTF-8", "la-latin1", "Colombia"),
    "FR": ("fr_FR.UTF-8", "fr-latin1", "France"),
    "DE": ("de_DE.UTF-8", "de-latin1", "Germany"),
    "IT": ("it_IT.UTF-8", "it", "Italy"),
}
LIVE_DEFAULTS = {"", "C", "C.UTF-8", "POSIX", "en_US.UTF-8", "us", "UTC", "(unset)"}


class Location(NamedTuple):
    language: str = "en"
    locale: str = "en_US.UTF-8"
    keymap: str = "us"
    timezone: str = "UTC"
    countries: tuple[str, ...] = ()


def _geoip() -> dict:
    request = urllib.request.Request(GEOIP_URL, headers={"User-Agent": "installer"})
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            data = json.load(response)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _system_locale() -> str:
    return os.environ.get("LC_ALL") or os.environ.get("LANG") or ""


def _system_keymap() -> str:
    for line in _run(["localectl", "--no-pager", "status"]).splitlines():
        if "VC Keymap:" in line:
            return line.split(":", 1)[1].strip()
    return ""


def _choose(system: str, located: str | None, available: tuple, fallback: str) -> str:
    preferred = [system] if system not in LIVE_DEFAULTS else []
    for value in (*preferred, located, system, fallback):
        if value in available:
            return value
    return fallback


def detect_location(online: bool = True) -> Location:
    geo = _geoip() if online else {}
    locale, keymap, country = COUNTRIES.get(geo.get("country_code", ""), (None, None, geo.get("country_name")))
    chosen_locale = _choose(_system_locale(), locale, list_locales(), "en_US.UTF-8")
    return Location(
        language=language_for(chosen_locale),
        locale=chosen_locale,
        keymap=_choose(_system_keymap(), keymap, list_keymaps(), "us"),
        timezone=_choose(detect_timezone(), geo.get("timezone"), list_timezones(), "UTC"),
        countries=(country,) if country else (),
    )
