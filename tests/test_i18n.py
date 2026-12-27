import ast
from pathlib import Path

import pytest

from zzzyra_installer.i18n import LANGUAGES, language_for, translations

SOURCE = Path(__file__).parent.parent / "src" / "zzzyra_installer"
OTHERS = [code for code, _ in LANGUAGES if code != "en"]


def used() -> set[str]:
    texts = set()
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                arg = node.args[0]
                if isinstance(arg, ast.Constant):
                    texts.add(arg.value)
    return texts


@pytest.mark.parametrize("code", OTHERS)
def test_every_text_is_translated_with_its_places(code):
    entries = translations(code)
    assert not used() - set(entries)
    assert set(entries) == set(translations("pt"))
    assert all(key.count("{}") == value.count("{}") for key, value in entries.items())


def test_language_follows_the_locale():
    assert [language_for(x) for x in ("pt_BR.UTF-8", "de_AT.UTF-8", "ja_JP.UTF-8")] == ["pt", "de", "en"]
