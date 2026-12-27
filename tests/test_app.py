import pytest

from zzzyra_installer.config import DiskConfig
from zzzyra_installer import app as installer
from zzzyra_installer.app import InstallerApp


def visible(app):
    return [lv.id for lv in app.query("ListView") if lv.display]


def select(app, page, key):
    app.query_one(f"#p-{page}").index = [i.name for i in app.query_one(f"#p-{page}").children].index(key)


@pytest.mark.asyncio
async def test_starts_on_main_page():
    app = InstallerApp(dry_run=True)
    async with app.run_test():
        assert visible(app) == ["p-main"]


@pytest.mark.asyncio
async def test_system_clears_screen_and_escape_returns():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "system")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert visible(app) == ["p-system"]
        assert app.query_one("#p-system").children[0].name == "back"
        await pilot.press("escape")
        await pilot.pause()
        assert visible(app) == ["p-main"]


@pytest.mark.asyncio
async def test_choosing_option_updates_state():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "network")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("down")
        await pilot.press("enter")
        await pilot.pause()
        assert app.state["network_backend"] == "systemd-networkd"
        assert visible(app) == ["p-network"]


@pytest.mark.asyncio
async def test_timezone_list_is_complete_and_filterable():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "timezone")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert any(r.kind == "group" and r.value == "America" for r in app.rows)
        await pilot.press(*"sao_paulo")
        await pilot.pause()
        assert [r.value for r in app.rows if r.kind == "item"] == ["America/Sao_Paulo"]
        await pilot.press("enter")
        await pilot.pause()
        assert app.state["timezone"] == "America/Sao_Paulo"
        assert visible(app) == ["p-main"]


@pytest.mark.asyncio
async def test_long_list_loads_in_pages():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        app._go("keymap")
        await pilot.pause()
        options = app.query_one("#picker-list")
        first = options.option_count
        assert first < len(app.rows)
        options.highlighted = first - 1
        await pilot.pause()
        assert options.option_count > first


@pytest.mark.asyncio
async def test_installer_language_is_separate_from_system_language():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        assert app.settings["locale"].label == "System language"
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("down", "enter")
        await pilot.pause()
        await pilot.pause()
        assert app.settings["locale"].label == "Idioma do sistema"
        assert app.state["locale"] == "en_US.UTF-8"
        assert visible(app) == ["p-main"]


@pytest.mark.asyncio
async def test_mirrors_allow_multiple_countries(monkeypatch):
    from zzzyra_installer import menu

    monkeypatch.setattr(menu, "list_mirror_countries", lambda: ("Brazil", "Chile", "Germany"))
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "mirrors")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("down", "space", "enter")
        await pilot.pause()
        assert app.state["mirrors"] == ("Brazil", "Chile")
        await pilot.press("escape")
        await pilot.pause()
        assert visible(app) == ["p-main"]


@pytest.mark.asyncio
async def test_text_setting_opens_input_and_saves():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "hostname")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press(*"mypc")
        await pilot.press("enter")
        await pilot.pause()
        assert app.state["hostname"] == "mypc"


@pytest.mark.asyncio
async def test_install_without_user_shows_error():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "install")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        text = str(app.query_one("#details").render())
        assert "Incomplete configuration" in text


@pytest.mark.asyncio
async def test_cancel_exits():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        select(app, "main", "cancel")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
    assert app.return_code in (None, 0)


@pytest.mark.asyncio
async def test_dry_run_install_completes(tmp_path):
    from zzzyra_installer.menu import to_config
    from zzzyra_installer.plan import build_plan
    from zzzyra_installer.screens import InstallScreen

    log = tmp_path / "log.txt"
    app = InstallerApp(dry_run=True, log_path=log)
    app.state.update(user_name="sleep", user_password="secret", disk_device="/dev/sda")
    async with app.run_test() as pilot:
        cfg, secrets = to_config(app.state)
        steps = build_plan(cfg, secrets)
        screen = InstallScreen(steps, log, True)
        app.push_screen(screen)
        for _ in range(100):
            await pilot.pause(0.05)
            if screen.finished:
                break
        assert screen.finished and not screen.failed
    text = log.read_text(encoding="utf-8")
    assert "[dry-run] wipefs -af /dev/sda" in text
    assert "secret" not in text


@pytest.mark.asyncio
async def test_package_picker_search_toggle_apply_and_discard(monkeypatch):
    from zzzyra_installer import app as module

    monkeypatch.setitem(module.PACKAGE_SOURCES, "pkg_pacman", lambda: {"firefox": "extra", "steam": "multilib", "vim": "extra"})
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        app._go("pkg_pacman")
        await app.workers.wait_for_complete()
        await pilot.pause()
        await pilot.press(*"ste")
        await pilot.pause()
        await pilot.press("space", "enter")
        await pilot.pause()
        assert app.state["pkg_pacman"] == ("steam",)
        assert visible(app) == ["p-extra_packages"]
        app._go("pkg_pacman")
        await pilot.pause()
        await pilot.press(*"vim")
        await pilot.pause()
        await pilot.press("space", "escape")
        await pilot.pause()
        assert app.state["pkg_pacman"] == ("steam",)


@pytest.mark.asyncio
async def test_manual_only_entries_are_hidden_in_auto_mode():
    app = InstallerApp(dry_run=True)
    async with app.run_test() as pilot:
        app._go("disk")
        await pilot.pause()
        items = {i.name: i for i in app.query_one("#p-disk").children if i.name}
        assert not items["disk_root"].display and items["disk_device"].display


@pytest.mark.asyncio
async def test_saved_configuration_has_no_passwords(tmp_path, monkeypatch):
    from zzzyra_installer import app as module

    monkeypatch.setattr(module, "CONFIG_FILE", tmp_path / "c.json")
    app = InstallerApp(dry_run=True)
    async with app.run_test():
        app.state["user_password"] = "segredo-unico"
        app._save()
    text = (tmp_path / "c.json").read_text(encoding="utf-8")
    assert "segredo-unico" not in text
    loaded = InstallerApp(dry_run=True, config_file=tmp_path / "c.json")
    assert loaded.state["kernel"] == ("zen",)


def test_console_scrollbar_uses_only_blank_cells(monkeypatch):
    from textual.scrollbar import ScrollBarRender

    from zzzyra_installer.app import plain_scrollbars

    monkeypatch.setattr(ScrollBarRender, "VERTICAL_BARS", ScrollBarRender.VERTICAL_BARS)
    monkeypatch.setattr(ScrollBarRender, "HORIZONTAL_BARS", ScrollBarRender.HORIZONTAL_BARS)
    plain_scrollbars()
    for vertical in (True, False):
        for position in range(0, 80, 7):
            bar = ScrollBarRender.render_bar(size=10, virtual_size=100, window_size=17, position=position, vertical=vertical)
            assert {segment.text for segment in bar.segments} <= {" ", "\n"}


@pytest.mark.asyncio
async def test_console_checkbox_and_focus_after_installing(tmp_path):
    from textual.widgets import Button

    from zzzyra_installer.screens import ConfirmScreen, InstallScreen

    app = InstallerApp(dry_run=True, log_path=tmp_path / "log")
    async with app.run_test() as pilot:
        app.push_screen(ConfirmScreen("summary", "warning"))
        await pilot.pause()
        box = app.screen.query_one("#accept")
        assert "[ ]" in box.render().plain
        box.value = True
        assert "[X]" in box.render().plain

        await app.push_screen(InstallScreen([], tmp_path / "log", dry_run=True))
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.screen.finished
        assert app.focused is app.screen.query_one("#close", Button)


@pytest.mark.asyncio
async def test_a_long_summary_is_shown_without_scrolling():
    from zzzyra_installer.screens import ConfirmScreen

    app = InstallerApp(dry_run=True)
    async with app.run_test(size=(160, 50)) as pilot:
        app.push_screen(ConfirmScreen("\n".join(f"choice {i}" for i in range(36)), "warning"))
        await pilot.pause()
        box = app.screen.query_one("#summary-box")
        assert box.max_scroll_y == 0
        shown = [str(column.render()) for column in box.query("Static")]
        assert "choice 0" in shown[0] and "choice 35" in shown[1]


def test_the_warning_names_what_gets_formatted():
    manual = DiskConfig(mode="manual", root="/dev/sda2", efi="/dev/sda1", home="/dev/sda4", separate_home=True, swap="partition", swap_partition="/dev/sda3")
    warning = installer.erase_warning(manual)
    assert "/dev/sda2, /dev/sda3" in warning and "/dev/sda1" not in warning and "/dev/sda4" not in warning
    assert "/dev/sdb" in installer.erase_warning(DiskConfig(mode="auto", device="/dev/sdb"))


@pytest.mark.asyncio
async def test_arrows_walk_the_confirmation_choices(tmp_path):
    from zzzyra_installer.screens import ConfirmScreen

    app = InstallerApp(dry_run=True, log_path=tmp_path / "log")
    async with app.run_test() as pilot:
        app.push_screen(ConfirmScreen("summary", "warning"))
        await pilot.pause()
        assert app.focused.id == "accept"
        await pilot.press("down")
        assert app.focused.id == "back"  # installing stays off until accepted
        await pilot.press("up", "space", "down")
        assert app.focused.id == "ok"
        await pilot.press("right")
        assert app.focused.id == "back"


@pytest.mark.asyncio
async def test_arrows_choose_between_rebooting_and_quitting(tmp_path):
    from zzzyra_installer.screens import InstallScreen

    app = InstallerApp(dry_run=True, log_path=tmp_path / "log")
    async with app.run_test() as pilot:
        await app.push_screen(InstallScreen([], tmp_path / "log", dry_run=False))
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.focused.id == "reboot"
        await pilot.press("right")
        assert app.focused.id == "close"
        await pilot.press("left")
        assert app.focused.id == "reboot"
