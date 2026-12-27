import unicodedata
from functools import lru_cache
from typing import NamedTuple

from zzzyra_installer.i18n import tr

PAGE_SIZE = 40
SUGGESTED = {
    "locale": ("en_US.UTF-8", "pt_BR.UTF-8", "es_ES.UTF-8"),
    "keymap": ("us", "br-abnt2", "us-acentos", "es", "de", "fr", "uk"),
    "mirrors": ("Brazil", "United States", "Argentina", "Chile", "Germany"),
}


class Row(NamedTuple):
    kind: str
    value: object
    label: str


@lru_cache(maxsize=4096)
def normalize(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return plain.casefold().replace("_", " ").replace("-", " ")


def _matches(query: str, value: object, label: str) -> bool:
    haystack = normalize(f"{label} {value}")
    return all(word in haystack for word in normalize(query).split())


def _zone_rows(options: list, chosen: tuple, group: str | None) -> list[Row]:
    if group:
        return [
            Row("item", value, value.split("/", 1)[1].replace("_", " "))
            for value, _ in options
            if value.startswith(f"{group}/")
        ]
    counts: dict[str, int] = {}
    loose = []
    for value, label in options:
        if "/" in value:
            region = value.split("/", 1)[0]
            counts[region] = counts.get(region, 0) + 1
        else:
            loose.append(value)
    rows = [Row("header", None, tr("Current"))]
    rows += [Row("item", v, label) for v, label in options if v in chosen]
    rows.append(Row("header", None, tr("Regions")))
    rows += [Row("group", region, f"{region} ({total}) ›") for region, total in sorted(counts.items())]
    rows.append(Row("header", None, tr("Other")))
    rows += [Row("item", v, v) for v in loose if v not in chosen]
    return rows


def build_rows(key: str, title: str, options: list, chosen: tuple, query: str, group: str | None) -> list[Row]:
    rows = [Row("back", None, f"‹ {group or title}")]
    if query.strip():
        return rows + [Row("item", v, label) for v, label in options if _matches(query, v, label)]
    if key == "timezone":
        return rows + _zone_rows(options, chosen, group)
    labels = dict(options)
    top = [v for v in dict.fromkeys((*chosen, *SUGGESTED.get(key, ()))) if v in labels]
    if top:
        rows.append(Row("header", None, tr("Suggested")))
        rows += [Row("item", v, labels[v]) for v in top]
    rows.append(Row("header", None, tr("All")))
    rows += [Row("item", v, label) for v, label in options if v not in top]
    return rows


def package_rows(title: str, names: tuple[str, ...], chosen: tuple, query: str) -> list[Row]:
    rows = [Row("back", None, f"‹ {title}")]
    text = query.strip().lower()
    if text:
        exact = [n for n in names if n == text]
        prefix = [n for n in names if n != text and n.startswith(text)]
        inside = [n for n in names if text in n and not n.startswith(text)]
        return rows + [Row("item", n, n) for n in (*exact, *prefix, *inside)]
    picked = set(chosen)
    if chosen:
        rows.append(Row("header", None, f"{tr("Selected")} ({len(chosen)})"))
        rows += [Row("item", n, n) for n in sorted(picked)]
    rows.append(Row("header", None, f"{tr("All")} ({len(names)})"))
    rows += [Row("item", n, n) for n in names if n not in picked]
    return rows
