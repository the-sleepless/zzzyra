from textual import events
from textual.content import Content
from textual.message import Message
from textual.theme import Theme
from textual.widgets import Checkbox, Input

THEME = Theme(
    name="zzzyra",
    primary="#9db4ff",
    secondary="#8089a0",
    accent="#9db4ff",
    foreground="#e6e9f0",
    background="#000000",
    surface="#000000",
    panel="#1a1d25",
    warning="#e5c07b",
    error="#e06c75",
    success="#98c379",
    dark=True,
)

CSS = """
Screen { background: $background; }
#title { height: 3; padding: 1 3; color: $secondary; }
#body { height: 1fr; padding: 0 1; }
ListView, #picker { width: 44; background: $background; }
ListView:focus { background-tint: transparent; }
ListItem { padding: 0 2; background: transparent; }
ListView > ListItem { width: 100%; }
ListView > ListItem.-highlight, ListView:focus > ListItem.-highlight { background: #0000aa; color: #ffffff; text-style: bold; }
#picker Input { border: none; height: 1; margin: 0 1 1 1; padding: 0 1; background: $panel; }
#picker OptionList { height: 1fr; border: none; padding: 0 1; background: $background; }
#picker OptionList > .option-list--option-highlighted { background: #0000aa; color: #ffffff; text-style: bold; }
#details { width: 1fr; padding: 0 4; border-left: solid $panel; }
#hint { height: 1; margin: 1 0 0 0; padding: 0 3; color: $secondary; }
.dialog { padding: 1 3; width: 70%; height: auto; max-height: 90%; background: $background; border: round $primary; }
InputScreen, ConfirmScreen { align: center middle; }
.dialog .title { width: 100%; text-align: center; text-style: bold; color: #55ffff; margin-bottom: 1; border-bottom: solid #55ffff; }
#summary-box { height: auto; max-height: 20; scrollbar-color: #aaaaaa; scrollbar-background: #555555; }
.buttons { height: auto; margin-top: 1; }
#summary-columns { height: auto; }
#summary-columns Static { width: 1fr; padding-right: 2; }
.buttons Button { margin-right: 2; min-width: 12; }
.dialog Input, .dialog Input:focus { border: round $secondary; }
Button, Button:hover { border: none; height: 1; }
Button.-error { background: #aa0000; color: #ffffff; text-style: bold; }
Button:focus { border: none; background: #0000aa; color: #ffffff; text-style: bold; }
#warning, #accept { margin-top: 1; }
#accept, #accept:focus { border: none; padding: 0; background: $background; background-tint: transparent; }
#accept:focus > .toggle--label { background: #0000aa; color: #ffffff; text-style: bold; }
InstallScreen #status, InstallScreen #progress { margin: 1 3 0 3; }
InstallScreen RichLog { margin: 1 3; background: $background; scrollbar-color: #aaaaaa; scrollbar-background: #555555; }
InstallScreen .buttons { margin: 0 3 1 3; }
"""


class ConsoleCheckbox(Checkbox):
    # The console font lacks the half blocks of the default button, and its
    # colours hide the mark of an unticked one.
    @property
    def _button(self) -> Content:
        return Content("[X]" if self.value else "[ ]")


class FilterInput(Input):
    class Toggle(Message):
        pass

    toggles = False

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "space" and self.toggles:
            event.stop()
            event.prevent_default()
            self.post_message(self.Toggle())
            return
        await super()._on_key(event)
