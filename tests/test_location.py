from zzzyra_installer import location


def setup(monkeypatch, geo, locale="en_US.UTF-8", keymap="us", timezone="UTC"):
    monkeypatch.setattr(location, "_geoip", lambda: geo)
    monkeypatch.setattr(location, "_system_locale", lambda: locale)
    monkeypatch.setattr(location, "_system_keymap", lambda: keymap)
    monkeypatch.setattr(location, "detect_timezone", lambda: timezone)
    monkeypatch.setattr(location, "list_locales", lambda: ("en_US.UTF-8", "pt_BR.UTF-8"))
    monkeypatch.setattr(location, "list_keymaps", lambda: ("br-abnt2", "us"))
    monkeypatch.setattr(location, "list_timezones", lambda: ("America/Sao_Paulo", "UTC"))


BRAZIL = {"country_code": "BR", "timezone": "America/Sao_Paulo"}


def test_live_defaults_are_replaced_by_location(monkeypatch):
    setup(monkeypatch, BRAZIL)
    found = location.detect_location()
    assert found == ("pt", "pt_BR.UTF-8", "br-abnt2", "America/Sao_Paulo", ("Brazil",))


def test_configured_system_wins_over_location(monkeypatch):
    setup(monkeypatch, {"country_code": "US"}, locale="pt_BR.UTF-8", keymap="br-abnt2")
    found = location.detect_location()
    assert (found.locale, found.keymap) == ("pt_BR.UTF-8", "br-abnt2")


def test_offline_falls_back_to_system(monkeypatch):
    setup(monkeypatch, {})
    assert location.detect_location() == ("en", "en_US.UTF-8", "us", "UTC", ())
