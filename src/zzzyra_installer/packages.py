import gzip
import io
import tarfile
import urllib.request
from functools import lru_cache
from pathlib import Path

SYNC_DIR = Path("/var/lib/pacman/sync")
REPOS = ("core", "extra", "multilib")
REPO_URL = "https://geo.mirror.pkgbuild.com/{repo}/os/x86_64/{repo}.db"
AUR_URL = "https://aur.archlinux.org/packages.gz"


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "installer"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _names_in_db(data: bytes) -> set[str]:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        return {name.split("/", 1)[0].rsplit("-", 2)[0] for name in archive.getnames()}


@lru_cache
def pacman_packages() -> dict[str, str]:
    found: dict[str, str] = {}
    for repo in REPOS:
        local = SYNC_DIR / f"{repo}.db"
        try:
            data = local.read_bytes() if local.exists() else _download(REPO_URL.format(repo=repo))
            names = _names_in_db(data)
        except (OSError, tarfile.TarError):
            continue
        for name in names:
            found.setdefault(name, repo)
    if not found:
        raise OSError("sem lista de pacotes")
    return dict(sorted(found.items()))


@lru_cache
def aur_packages() -> tuple[str, ...]:
    data = _download(AUR_URL)
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    lines = data.decode("utf-8", errors="ignore").splitlines()
    return tuple(sorted(line.strip() for line in lines if line.strip() and not line.startswith("#")))
