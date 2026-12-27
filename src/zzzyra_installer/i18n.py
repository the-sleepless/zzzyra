"""Interface text. English is the source; each other language is a file in po/."""

import ast
from functools import cache
from pathlib import Path

PO = Path(__file__).parent / "po"
LANGUAGES = (
    ("en", "English"),
    ("pt", "Português (Brasil)"),
    ("es", "Español"),
    ("fr", "Français"),
    ("de", "Deutsch"),
)

_language = "en"


def set_language(code: str) -> None:
    global _language
    _language = code


def language() -> str:
    return _language


def language_for(locale: str) -> str:
    code = locale.split("_")[0]
    return code if code in dict(LANGUAGES) else "en"


def parse(text: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    key = value = ""
    in_value = False
    for line in [*text.splitlines(), 'msgid ""']:
        keyword, _, rest = line.partition(" ")
        if keyword == "msgid":
            if key and value:
                entries[key] = value
            key, value, in_value = ast.literal_eval(rest), "", False
        elif keyword == "msgstr":
            value, in_value = ast.literal_eval(rest), True
        elif line.startswith('"'):
            if in_value:
                value += ast.literal_eval(line)
            else:
                key += ast.literal_eval(line)
    return entries


@cache
def translations(code: str) -> dict[str, str]:
    return parse((PO / f"{code}.po").read_text(encoding="utf-8"))


def tr(text: str) -> str:
    return text if _language == "en" else translations(_language).get(text, text)
