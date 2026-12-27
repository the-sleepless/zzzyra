from zzzyra_installer.hardware import Disk, format_size
from zzzyra_installer.i18n import tr

GIB = 1024**3
COLORS = {"efi": "#4fd0e0", "swap": "#c77ddb", "root": "#4a6cf0", "home": "#7ccf8a", "wipe": "#e5636f", "keep": "#8089a0"}


def segments(state: dict, disk: Disk) -> list[tuple[str, str, int]]:
    return _manual(state, disk) if state["disk_mode"] == "manual" else _auto(state, disk)


def _auto(state: dict, disk: Disk) -> list[tuple[str, str, int]]:
    size = state["disk_efi_size"]
    parts = [("efi", "EFI", int(size[:-1]) * (GIB if size.endswith("G") else 1024**2))]
    if state["swap"] == "partition":
        parts.append(("swap", "swap", int(state["swap_size"]) * GIB))
    free = max(disk.size - sum(p[2] for p in parts), 0)
    root = f"{tr("root")} {state["disk_fs"]}"
    if not state["disk_home"]:
        return [*parts, ("root", root, free)]
    used = min(int(state["disk_root_size"]) * GIB, free)
    return [*parts, ("root", root, used), ("home", "/home", free - used)]


def _manual(state: dict, disk: Disk) -> list[tuple[str, str, int]]:
    parts = []
    for part in disk.partitions:
        name = part.path.rsplit("/", 1)[-1]
        if part.path == state["disk_root"]:
            role = ("wipe" if state["disk_format"] else "root", tr("root"))
        elif part.path == state["disk_efi"]:
            role = ("efi", "EFI")
        elif state["disk_home"] and part.path == state["disk_home_part"]:
            role = ("home", "/home")
        elif state["swap"] == "partition" and part.path == state["swap_part"]:
            role = ("wipe", "swap")
        else:
            role = ("keep", tr("kept"))
        parts.append((role[0], f"{name} {role[1]}", part.size))
    return parts


def render(state: dict, disk: Disk, width: int = 48) -> str:
    parts = segments(state, disk)
    title = f"{disk.path}  [$secondary]{format_size(disk.size)}[/]"
    if not parts:
        return f"{title}\n[$secondary]{tr("No partitions.")}[/]"
    total = sum(p[2] for p in parts) or 1
    cells = [max(2, round(p[2] / total * width)) for p in parts]
    cells[cells.index(max(cells))] += width - sum(cells)
    bar = "".join(f"[{COLORS[kind]}]{'█' * max(n, 1)}[/]" for (kind, _, _), n in zip(parts, cells))
    legend = [f"[{COLORS[kind]}]██[/] {name:<20} {format_size(size)}" for kind, name, size in parts]
    if state["disk_mode"] == "auto":
        legend.append(f"[#e5636f]{tr("Everything on this disk will be erased.")}[/]")
    return "\n".join([title, bar, "", *legend])
