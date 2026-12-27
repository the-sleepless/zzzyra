import os
import subprocess
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Checkbox, Input, ProgressBar, RichLog, Static

from zzzyra_installer.executor import run_plan
from zzzyra_installer.i18n import tr
from zzzyra_installer.plan import Step
from zzzyra_installer.widgets import ConsoleCheckbox


class InputScreen(ModalScreen[str | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, title: str, default: str = "", password: bool = False) -> None:
        super().__init__()
        self.title_text = title
        self.default = default
        self.password = password

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(f"[b]{self.title_text}[/b]")
            yield Input(value=self.default, password=self.password, id="field")
            yield Static(tr("Enter confirms · Esc cancels"))

    def on_mount(self) -> None:
        self.query_one("#field", Input).focus()

    @on(Input.Submitted)
    def submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    def action_cancel(self) -> None:
        self.dismiss(None)


# Every arrow walks the choices, so none has to be guessed.
ARROWS = [("up,left", "step(-1)", ""), ("down,right", "step(1)", "")]


def step_focus(screen: Screen, selector: str, by: int) -> None:
    """Moves the focus among the enabled widgets named by `selector`, around the ends."""
    choices = [widget for widget in screen.query(selector) if not widget.disabled]
    if not choices:
        return
    at = choices.index(screen.focused) if screen.focused in choices else -by
    choices[(at + by) % len(choices)].focus()


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("escape", "back", "Back"), *ARROWS]

    def __init__(self, summary: str, warning: str) -> None:
        super().__init__()
        self.summary = summary
        self.warning = warning

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(tr("Installation summary"), classes="title")
            lines = self.summary.split("\n")
            half = (len(lines) + 1) // 2
            # Two columns, so that every choice is in view before confirming.
            with VerticalScroll(id="summary-box", can_focus=False):
                with Horizontal(id="summary-columns"):
                    yield Static("\n".join(lines[:half]), markup=False)
                    yield Static("\n".join(lines[half:]), markup=False)
            yield Static(f"[red]{self.warning}[/red]", id="warning")
            yield Static(tr("Zzzyra is free software (GPL-3.0-or-later), provided without warranty, as far as the law allows. Back up your data first. You are responsible for following the laws and software licenses that apply to you. Your mandatory consumer rights are not affected."), id="notice")
            yield ConsoleCheckbox(tr("I read the notice: disk data can be erased and there is no warranty (TERMS.md)."), id="accept")
            with Horizontal(classes="buttons"):
                yield Button(tr("Confirm and install"), variant="error", id="ok", disabled=True)
                yield Button(tr("Back"), id="back")

    def on_mount(self) -> None:
        # The notice is the first thing to answer.
        self.query_one("#accept", Checkbox).focus()

    def action_step(self, by: int) -> None:
        step_focus(self, "#accept, .buttons Button", by)

    @on(Checkbox.Changed, "#accept")
    def accepted(self, event: Checkbox.Changed) -> None:
        self.query_one("#ok", Button).disabled = not event.value

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "ok")

    def action_back(self) -> None:
        self.dismiss(False)


class InstallScreen(Screen):
    BINDINGS = [("q", "close", "Quit"), *ARROWS]

    def __init__(self, steps: list[Step], log: Path, dry_run: bool) -> None:
        super().__init__()
        self.steps = steps
        self.log_path = log
        self.dry_run = dry_run
        self.finished = False
        self.failed = False
        self.current = tr("Preparing...").rstrip(".")
        self.dots = 3

    def compose(self) -> ComposeResult:
        yield Static(tr("Preparing..."), id="status")
        yield ProgressBar(total=len(self.steps), show_eta=False, id="progress")
        yield RichLog(wrap=True, markup=False, id="log")
        with Horizontal(classes="buttons"):
            yield Button(tr("Reboot"), variant="success", id="reboot", disabled=True)
            yield Button(tr("Quit"), id="close", disabled=True)

    def on_mount(self) -> None:
        self.timer = self.set_interval(0.4, self._tick)
        self.run_worker(self._work, thread=True, exclusive=True)

    def _tick(self) -> None:
        if not self.finished:
            self.dots = self.dots % 3 + 1
            self.query_one("#status", Static).update(self.current + "." * self.dots)

    def _work(self) -> None:
        def emit(kind: str, text: str) -> None:
            self.app.call_from_thread(self._event, kind, text)

        try:
            run_plan(self.steps, self.log_path, emit, dry_run=self.dry_run)
        except Exception:
            pass

    def _event(self, kind: str, text: str) -> None:
        log = self.query_one("#log", RichLog)
        progress = self.query_one("#progress", ProgressBar)
        status = self.query_one("#status", Static)
        if kind == "step":
            self.current = text
            status.update(text + "." * self.dots)
            log.write(text)
            progress.advance(1)
        elif kind == "warning":
            log.write(text)
        elif kind == "retry":
            log.write(tr("Retrying: {}").format(text))
        elif kind == "error":
            self.failed = True
            status.update(f"[red]{tr("Failed: {}").format(text)}[/red]")
            log.write(tr("ERROR: {}").format(text))
            log.write(tr("Full log: {}").format(self.log_path))
            self._finish()
        elif kind == "done":
            status.update(tr("Simulation finished.") if self.dry_run else tr("Installation finished."))
            log.write(text)
            self._finish()

    def _finish(self) -> None:
        self.finished = True
        self.timer.stop()
        self.query_one("#close", Button).disabled = False
        reboot = self.query_one("#reboot", Button)
        reboot.disabled = self.failed or self.dry_run
        (self.query_one("#close", Button) if reboot.disabled else reboot).focus()

    @on(Button.Pressed, "#close")
    def close_pressed(self) -> None:
        self.app.exit()

    @on(Button.Pressed, "#reboot")
    def reboot_pressed(self) -> None:
        subprocess.run(["systemctl", "reboot"], check=False)

    def action_step(self, by: int) -> None:
        step_focus(self, ".buttons Button", by)

    def action_close(self) -> None:
        if self.finished:
            self.app.exit()


def is_root() -> bool:
    return os.geteuid() == 0
