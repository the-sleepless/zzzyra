import pytest

from zzzyra_installer import app
from zzzyra_installer.location import Location


@pytest.fixture(autouse=True)
def fixed_location(monkeypatch):
    monkeypatch.setattr(app, "detect_location", lambda online=True: Location(countries=("Brazil",)))
