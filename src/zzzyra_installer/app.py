import json
import os
import subprocess
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.scrollbar import ScrollBarRender
from textual.widgets import Input, ListItem, ListView, OptionList, Static
from textual.widgets.option_list import Option

from zzzyra_installer import __version__
from zzzyra_installer.config import ConfigError, DiskConfig
from zzzyra_installer.diskmap import render as render_disk
from zzzyra_installer.hardware import connect_wifi, detect_disks, detect_gpu_vendors, detect_microcode, inspect_esp
from zzzyra_installer.i18n import set_language, tr
from zzzyra_installer.lists import list_keymaps, list_locales, list_mirror_countries, list_timezones, locale_label
from zzzyra_installer.location import detect_location
from zzzyra_installer.menu import PAGES, SEP, build_settings, display_value, export_state, import_state, initial_state, to_config
from zzzyra_installer.packages import aur_packages, pacman_packages
from zzzyra_installer.pickers import PAGE_SIZE, Row, build_rows, package_rows
from zzzyra_installer.plan import LOG_PATH, build_plan
from zzzyra_installer.screens import ConfirmScreen, InputScreen, InstallScreen, is_root
from zzzyra_installer.widgets import CSS, THEME, FilterInput

BACK = "back"
PICKERS = ("search", "multi", "packages")
TOGGLES = ("multi", "packages")
DEFAULT_LOG = Path(LOG_PATH)
DRY_LOG = Path("zzzyra-dry-run.log")
CONFIG_FILE = Path("zzzyra-config.json")
PACKAGE_SOURCES = {"pkg_pacman": pacman_packages, "pkg_aur": aur_packages}


def plain_scrollbars() -> None:
    # The console font has no eighth blocks for the ends of the thumb: they show as "#".
    ScrollBarRender.VERTICAL_BARS = [" "]
    ScrollBarRender.HORIZONTAL_BARS = [" "]


def erase_warning(disk: DiskConfig) -> str:
    if disk.mode == "auto":
        return tr("Everything on {} will be erased.").format(disk.device)
    formatted = [disk.root] if disk.format_root else []
    if disk.swap == "partition":
        formatted.append(disk.swap_partition)
    if not formatted:
        return tr("No partition will be formatted.")
    return tr("These partitions will be formatted: {}").format(", ".join(formatted))


class InstallerApp(App):
    TITLE = "Zzzyra"
    CSS = CSS
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [("q", "quit", "Quit"), ("escape", "back", "Back")]

    def __init__(
        self,
        dry_run: bool = False,
        log_path: Path | None = None,
        lang: str | None = None,
        online: bool = True,
        config_file: Path | None = None,
    ) -> None:
        super().__init__()
        if os.environ.get("TERM") == "linux":
            plain_scrollbars()
        location = detect_location(online)
        set_language(lang or location.language)
        self.dry_run = dry_run
        self.log_path = log_path or (DRY_LOG if dry_run else DEFAULT_LOG)
        self.disks = detect_disks()
        self.gpu_vendors = frozenset(detect_gpu_vendors())
        self.microcode = detect_microcode()
        self.timezone = location.timezone
        self.settings = build_settings(self.disks, self.timezone)
        self.state = initial_state(self.timezone, self.settings)
        self.state["locale"] = location.locale
        self.state["keymap"] = location.keymap
        self.state["mirrors"] = location.countries
        if self.disks:
            self.state["disk_device"] = self.disks[0].path
        if config_file:
            import_state(self.state, json.loads(config_file.read_text(encoding="utf-8")))
        self.page = "main"
        self.rows: list[Row] = []
        self.group: str | None = None
        self.snapshot: tuple = ()
        self.cache: dict[str, list] = {}
        self.package_lists: dict[str, tuple[str, ...]] = {}
        self.repos: dict[str, str] = {}
        self.parent_of = {key: page for page, keys in PAGES.items() for key in keys if key != SEP}
        self.options = self._choice_options()

    def _choice_options(self) -> dict[str, list]:
        return {key: s.options(self.state) for key, s in self.settings.items() if s.kind in ("choice", "bool")}

    def _picker_options(self, key: str) -> list:
        if key not in self.cache:
            self.cache[key] = self.settings[key].options(self.state)
        return self.cache[key]

    def _row_text(self, key: str) -> str:
        label = self.settings[key].label
        return f"{label:<36}›" if self.settings[key].kind == "submenu" else label

    def _option_text(self, key: str, value: object, label: str) -> str:
        return ("● " if self.state.get(key) == value else "  ") + label

    def _rows(self, page: str) -> list[ListItem]:
        items: list[ListItem] = []
        if page != "main":
            items.append(ListItem(Static(f"‹ {self.settings[page].label}"), name=BACK))
        if page in self.options:
            for i, (value, label) in enumerate(self.options[page]):
                items.append(ListItem(Static(self._option_text(page, value, label)), name=f"o{i}"))
            return items
        for key in PAGES[page]:
            if key == SEP:
                items.append(ListItem(Static(""), disabled=True))
            else:
                items.append(ListItem(Static(self._row_text(key)), name=key))
        return items

    def compose(self) -> ComposeResult:
        mode = f"   [$warning]{tr("dry run")}[/]" if self.dry_run else ""
        yield Static(f"[b $primary]zzzyra[/]  [$secondary]{tr("installer")} {__version__}[/]{mode}", id="title")
        with Horizontal(id="body"):
            for page in (*PAGES, *self.options):
                view = ListView(*self._rows(page), id=f"p-{page}")
                view.display = page == "main"
                yield view
            with Vertical(id="picker"):
                yield FilterInput(placeholder=tr("Type to filter"), id="filter")
                yield OptionList(id="picker-list")
            yield Static(id="details")
        yield Static("", id="hint")

    def on_mount(self) -> None:
        self.register_theme(THEME)
        self.theme = "zzzyra"
        self._apply_keymap()
        self.query_one("#picker").display = False
        self._go("main", focus="language")
        self.run_worker(self._preload, thread=True)

    def _preload(self) -> None:
        for name in list_locales():
            locale_label(name)
        list_keymaps()
        list_timezones()
        list_mirror_countries()
        try:
            pacman_packages()
        except (OSError, ValueError):
            pass

    def _apply_keymap(self) -> None:
        if not self.dry_run and is_root():
            subprocess.run(["loadkeys", self.state["keymap"]], capture_output=True, check=False)

    async def _rebuild(self, page: str, focus: str) -> None:
        self.settings = build_settings(self.disks, self.timezone)
        self.options = self._choice_options()
        self.cache.clear()
        self.page = "main"
        await self.recompose()
        self.query_one("#picker").display = False
        self._go(page, focus=focus)

    def _current_list(self) -> ListView:
        return self.query_one(f"#p-{self.page}", ListView)

    def _refresh_page(self, page: str) -> None:
        view = self.query_one(f"#p-{page}", ListView)
        if page in self.options:
            for item, (value, label) in zip(view.children[1:], self.options[page]):
                item.query_one(Static).update(self._option_text(page, value, label))
            return
        for item in view.children:
            if item.name and item.name != BACK:
                visible = self.settings[item.name].visible
                shown = visible is None or bool(visible(self.state))
                item.display = shown
                item.disabled = not shown

    def _set_hint(self) -> None:
        kind = self.settings[self.page].kind if self.page in self.settings else ""
        if kind in TOGGLES:
            text = "[b]space[/] toggle   [b]enter[/] apply   [b]esc[/] discard"
        elif kind == "search":
            text = "[b]type[/] to search   [b]enter[/] choose   [b]esc[/] back"
        else:
            text = "[b]↑↓[/] move   [b]enter[/] open   [b]esc[/] back   [b]q[/] quit"
        self.query_one("#hint", Static).update(tr(text))

    def _go(self, page: str, focus: str | None = None) -> None:
        self.page = page
        self._set_hint()
        picker = page in self.settings and self.settings[page].kind in PICKERS
        self.query_one("#picker").display = picker
        if picker:
            self._open_picker(page)
            return
        self._refresh_page(page)
        for view in self.query(ListView):
            view.display = view.id == f"p-{page}"
        view = self._current_list()
        names = [item.name for item in view.children]
        if focus and focus in names:
            view.index = names.index(focus)
        else:
            usable = [i for i, item in enumerate(view.children) if not item.disabled and item.name != BACK]
            view.index = usable[0] if usable else 0
        view.focus()
        self._show_current()

    def _open_picker(self, key: str) -> None:
        for view in self.query(ListView):
            view.display = False
        self.group = None
        self.rows = []
        kind = self.settings[key].kind
        self.snapshot = tuple(self.state[key]) if kind in TOGGLES else ()
        field = self.query_one("#filter", FilterInput)
        field.toggles = kind in TOGGLES
        self._reset_filter()
        field.focus()
        self._show(key)
        if kind == "packages" and key not in self.package_lists:
            options = self.query_one("#picker-list", OptionList)
            options.clear_options()
            options.add_option(Option(tr("Loading..."), disabled=True))
            self.run_worker(lambda: self._load_packages(key), thread=True, group=key, exclusive=True)
            return
        self._fill_picker()

    def _load_packages(self, key: str) -> None:
        try:
            result = PACKAGE_SOURCES[key]()
        except (OSError, ValueError):
            self.call_from_thread(self._packages_failed, key)
            return
        self.call_from_thread(self._packages_loaded, key, result)

    def _packages_loaded(self, key: str, result) -> None:
        if isinstance(result, dict):
            self.repos = result
        self.package_lists[key] = tuple(result)
        if self.page == key:
            self._fill_picker()

    def _packages_failed(self, key: str) -> None:
        if self.page != key:
            return
        options = self.query_one("#picker-list", OptionList)
        options.clear_options()
        options.add_option(f"‹ {self.settings[key].label}")
        options.add_option(Option(tr("Could not load the list. Check the network."), disabled=True))
        self.rows = [Row("back", None, "")]
        options.highlighted = 0

    def _reset_filter(self) -> None:
        field = self.query_one("#filter", FilterInput)
        with field.prevent(Input.Changed):
            field.value = ""

    def _chosen(self) -> tuple:
        value = self.state.get(self.page)
        return tuple(value) if self.settings[self.page].kind in TOGGLES else (value,)

    def _prompt(self, row: Row, chosen: set) -> str | Option:
        if row.kind == "header":
            return Option(f"[dim]{row.label.upper()}[/dim]", disabled=True)
        if row.kind == "item":
            return ("● " if row.value in chosen else "  ") + row.label.replace("[", "\\[")
        return row.label if row.kind == "back" else f"  {row.label}"

    def _fill_picker(self) -> None:
        kind = self.settings[self.page].kind
        query = self.query_one("#filter", FilterInput).value
        title = self.settings[self.page].label
        chosen = self._chosen()
        if kind == "packages":
            if self.page not in self.package_lists:
                return
            self.rows = package_rows(title, self.package_lists[self.page], chosen, query)
        else:
            self.rows = build_rows(self.page, title, self._picker_options(self.page), chosen, query, self.group)
        options = self.query_one("#picker-list", OptionList)
        options.clear_options()
        self._load_more(PAGE_SIZE)
        usable = [i for i, row in enumerate(self.rows[:PAGE_SIZE]) if row.kind in ("item", "group")]
        marked = [i for i in usable if self.rows[i].value in chosen]
        options.highlighted = marked[0] if marked else (usable[0] if usable else 0)

    def _load_more(self, amount: int) -> None:
        options = self.query_one("#picker-list", OptionList)
        start = options.option_count
        chosen = set(self._chosen())
        options.add_options([self._prompt(row, chosen) for row in self.rows[start : start + amount]])

    def _leave_picker(self) -> None:
        key = self.page
        self._go(self.parent_of[key], focus=key)

    def _toggle(self, index: int | None) -> None:
        if index is None or index >= len(self.rows) or self.rows[index].kind != "item":
            return
        row = self.rows[index]
        key = self.page
        chosen = tuple(self.state[key])
        self.state[key] = tuple(c for c in chosen if c != row.value) if row.value in chosen else (*chosen, row.value)
        options = self.query_one("#picker-list", OptionList)
        options.replace_option_prompt_at_index(index, self._prompt(row, set(self.state[key])))
        self._show(key)

    def _pick(self, index: int | None) -> None:
        kind = self.settings[self.page].kind
        if index is None or index >= len(self.rows):
            if kind in TOGGLES:
                self._leave_picker()
            return
        row = self.rows[index]
        if row.kind == "back" and self.group:
            self.group = None
            self._fill_picker()
        elif row.kind == "back" or kind in TOGGLES:
            self._leave_picker()
        elif row.kind == "group":
            self.group = str(row.value)
            self._reset_filter()
            self._fill_picker()
        elif row.kind == "item":
            self.state[self.page] = row.value
            if self.page == "keymap":
                self._apply_keymap()
            self._leave_picker()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.settings[self.page].kind in TOGGLES and event.option_index < len(self.rows) and self.rows[event.option_index].kind == "item":
            self._toggle(event.option_index)
            self.query_one("#filter", FilterInput).focus()
            return
        self._pick(event.option_index)

    def on_filter_input_toggle(self) -> None:
        self._toggle(self.query_one("#picker-list", OptionList).highlighted)

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_index + 10 >= event.option_list.option_count < len(self.rows):
            self._load_more(PAGE_SIZE)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "filter":
            self._fill_picker()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "filter":
            self._pick(self.query_one("#picker-list", OptionList).highlighted)

    def on_key(self, event) -> None:
        if len(self.screen_stack) > 1 or not isinstance(self.focused, FilterInput):
            return
        options = self.query_one("#picker-list", OptionList)
        moves = {
            "up": options.action_cursor_up,
            "down": options.action_cursor_down,
            "pageup": options.action_page_up,
            "pagedown": options.action_page_down,
        }
        if event.key in moves:
            moves[event.key]()
            event.stop()

    def _show_current(self) -> None:
        if self.page in self.options:
            self._show(self.page)
            return
        item = self._current_list().highlighted_child
        if item is not None and item.name and item.name != BACK:
            self._show(item.name)

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == f"p-{self.page}":
            self._show_current()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        name = event.item.name
        if name is None:
            return
        if name == BACK:
            self._go(self.parent_of[self.page], focus=self.page)
        elif self.page in self.options:
            self._choose(self.page, self.options[self.page][int(name[1:])][0])
        else:
            self._open(name)

    def _choose(self, key: str, value: object) -> None:
        self.state[key] = value
        if key == "language":
            set_language(str(value))
            self.run_worker(self._rebuild("main", "language"))
            return
        self._go(self.parent_of[key], focus=key)

    def _open(self, name: str) -> None:
        setting = self.settings[name]
        if setting.kind in ("submenu", "choice", "bool", *PICKERS):
            self._go(name)
        elif setting.kind == "text":
            self.push_screen(
                InputScreen(setting.label, str(self.state.get(name) or setting.default or "")),
                lambda value: self._set_text(name, value),
            )
        elif setting.kind == "password":
            self._ask_password(setting.label, lambda password: self._set_password(name, password))
        else:
            {
                "disk_cfdisk": self._edit_partitions,
                "extra_add": self._add_user,
                "extra_clear": self._clear_users,
                "save": self._save,
                "install": self._install,
                "cancel": self.exit,
            }[name]()

    def _set_text(self, key: str, value: str | None) -> None:
        if value is not None:
            self.state[key] = value.strip()
            self._refresh_page(self.page)
            self._show(key)

    def _ask_password(self, title: str, done) -> None:
        def check(first: str, second: str | None) -> None:
            if second is None:
                return
            if first != second:
                self._error(tr("Passwords do not match."))
                return
            done(first)

        def again(first: str | None) -> None:
            if first is None:
                return
            if not first:
                done("")
                return
            self.push_screen(InputScreen(tr("Repeat the password"), password=True), lambda second: check(first, second))

        self.push_screen(InputScreen(title, password=True), again)

    def _set_password(self, key: str, password: str) -> None:
        self.state[key] = password
        self._show(key)
        if key == "wifi_password" and not self.dry_run and is_root():
            self.run_worker(lambda: self._connect(self.state["wifi_ssid"], password), thread=True)

    def _connect(self, ssid: str, password: str) -> None:
        ok = connect_wifi(ssid, password)
        message = tr("Wi-Fi connected.") if ok else tr("Could not connect to Wi-Fi.")
        self.call_from_thread(self.notify, message, severity="information" if ok else "error")

    def _add_user(self) -> None:
        def with_name(name: str | None) -> None:
            if not name:
                return
            self._ask_password(tr("Password for {}").format(name), lambda password: with_password(name, password))

        def with_password(name: str, password: str) -> None:
            if not password:
                self._error(tr("The password cannot be empty."))
                return
            self.push_screen(
                InputScreen(tr("Grant sudo? (y/n)"), "n"),
                lambda answer: store(name, password, answer),
            )

        def store(name: str, password: str, answer: str | None) -> None:
            if answer is None:
                return
            sudo = answer.strip().lower().startswith(("s", "y"))
            others = tuple(u for u in self.state["extra_users"] if u[0] != name.strip())
            self.state["extra_users"] = (*others, (name.strip(), password, sudo))
            self._refresh_page(self.page)
            self._show("extra_add")

        self.push_screen(InputScreen(tr("Username")), with_name)

    def _clear_users(self) -> None:
        self.state["extra_users"] = ()
        self._go("user", focus="extra_add")

    def _edit_partitions(self) -> None:
        device = self.state["disk_device"]
        if self.dry_run or not is_root() or not device:
            self._error(tr("cfdisk only opens as root, outside dry-run, with a disk selected."))
            return
        with self.suspend():
            subprocess.run(["cfdisk", device], check=False)
        self.disks = detect_disks()
        self.run_worker(self._rebuild("disk", "disk_cfdisk"))

    def _save(self) -> None:
        try:
            CONFIG_FILE.write_text(json.dumps(export_state(self.state), indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as error:
            self._error(str(error))
            return
        self.notify(tr("Configuration saved to {}").format(CONFIG_FILE.resolve()))

    def _install(self) -> None:
        if not self.dry_run and not is_root():
            self._error(tr("Run as root (or use --dry-run to simulate)."))
            return
        if not self.dry_run and not Path("/sys/firmware/efi").is_dir():
            self._error(tr("Booted in BIOS mode. Only UEFI is supported for now."))
            return
        try:
            if self.state["pkg_pacman"] and not self.repos:
                self.repos = pacman_packages()
            cfg, secrets = to_config(self.state, self.repos)
            if not self.dry_run:
                self._check_targets(cfg.disk)
            esp = None
            if cfg.disk.mode == "manual" and not self.dry_run:
                esp = inspect_esp(cfg.disk.efi, cfg.disk.root)
            steps = build_plan(cfg, secrets, gpu_vendors=self.gpu_vendors, microcode=self.microcode, esp=esp)
        except ConfigError as error:
            self._error(tr("Incomplete configuration: {}").format(error))
            return
        except OSError as error:
            self._error(str(error))
            return
        summary = self._summary()
        if esp is not None and esp.shared:
            summary += "\n" + tr("Another Linux uses this EFI partition: Zzzyra gets its own folder on it.")
        self.push_screen(ConfirmScreen(summary, erase_warning(cfg.disk)), lambda ok: self._confirmed(ok, steps))

    def _check_targets(self, disk) -> None:
        """A loaded configuration may name a disk that is not offered, such as the installation medium."""
        if disk.mode == "auto":
            wanted, offered = [disk.device], {d.path for d in self.disks}
        else:
            wanted = [disk.root, disk.efi, disk.home if disk.separate_home else "", disk.swap_partition if disk.swap == "partition" else ""]
            offered = {p.path for d in self.disks for p in d.partitions}
        for path in filter(None, wanted):
            if path not in offered:
                raise ConfigError(tr("{} cannot be used as an installation target").format(path))

    def _confirmed(self, ok: bool | None, steps) -> None:
        if ok:
            self.push_screen(InstallScreen(steps, self.log_path, self.dry_run))

    def _summary(self) -> str:
        lines = []
        for page in ("main", "disk", "network", "user", "system", "apps", "extra_packages"):
            for key in PAGES[page]:
                setting = self.settings.get(key)
                if setting is None or setting.kind in ("submenu", "action") or key == "language":
                    continue
                if setting.visible and not setting.visible(self.state):
                    continue
                if setting.kind == "bool" and not self.state[key]:
                    continue
                lines.append(f"{setting.label}: {display_value(self.state, key, self.settings)}")
        for name, _, sudo in self.state["extra_users"]:
            lines.append(f"{tr("Extra user")}: {name}" + (" (sudo)" if sudo else ""))
        return "\n".join(lines)

    def _details_text(self, text: str) -> None:
        self.query_one("#details", Static).update(text)

    def _error(self, text: str) -> None:
        self._details_text(f"[$error]{text.replace('[', chr(92) + '[')}[/]")

    def action_back(self) -> None:
        if self.page == "main":
            return
        if self.settings[self.page].kind in PICKERS:
            if self.group:
                self.group = None
                self._fill_picker()
                return
            if self.settings[self.page].kind in TOGGLES:
                self.state[self.page] = self.snapshot
        self._go(self.parent_of[self.page], focus=self.page)

    def _show(self, key: str) -> None:
        setting = self.settings.get(key)
        if setting is None:
            return
        blocks = [f"[b $primary]{setting.label}[/]", f"[$secondary]{setting.detail}[/]"]
        if key == "extra_add" and self.state["extra_users"]:
            blocks.append("[b]" + ", ".join(u[0] for u in self.state["extra_users"]) + "[/]")
        if setting.kind not in ("submenu", "action"):
            blocks.append(f"[b]{self._value(key)}[/]")
        elif key in PAGES:
            blocks.append("\n".join(
                f"[$secondary]{self.settings[child].label:<28}[/]{self._value(child, 34)}"
                for child in PAGES[key]
                if child in self.settings
                and self.settings[child].kind not in ("submenu", "action")
                and (self.settings[child].visible is None or self.settings[child].visible(self.state))
            ))
        if key == "install":
            blocks.append(self._readiness())
        disk = next((d for d in self.disks if d.path == self.state["disk_device"]), None)
        if disk and (key in ("disk", "install") or key in PAGES["disk"]):
            blocks.insert(2, render_disk(self.state, disk))
        self._details_text("\n\n".join(blocks))

    def _value(self, key: str, limit: int = 0) -> str:
        value = display_value(self.state, key, self.settings)
        if limit and len(value) > limit:
            value = value[: limit - 3] + "..."
        return value.replace("[", "\\[")

    def _readiness(self) -> str:
        try:
            to_config(self.state, self.repos)[0].validate()
        except ConfigError as error:
            return f"[$warning]{tr("Missing: {}").format(error)}[/]"
        except (AttributeError, KeyError):
            return ""
        return f"[$success]{tr("Ready to install.")}[/]"
