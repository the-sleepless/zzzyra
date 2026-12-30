This release updates only Lume, the desktop.

## New

- Settings > Opening apps: arguments for every application or for one, and a switch that lets assistants read Electron and Chromium ones.
- Right click on an application shows its own actions. The application menu has its own settings window, where sections can be turned off.
- Clipboard: copied files show with an icon, what is selected has its own section, and an entry can be dragged into a text box.
- Do not disturb can turn off after a while, turn on later or follow set times. Shadows can be turned off.
- Tray icons have no plate behind them and can be dragged into another order. The microphone icon glows while there is voice; to do that, Lume listens while an application records, and keeps nothing.
- Windows fade when they close, and Alt+Tab is animated.
- Programs with a window in front get more of the processor when it is busy. Leftovers in `/tmp` that nothing uses are removed.
- Assistants (MCP) can watch a window or one element and are told only what changed, get a picture of what each action changed, and click buttons without moving your pointer.
- On Arch Linux without Zzzyra, Lume now updates itself in Settings > Updates.

## Fixed

- Applications inherited a capability from the login, so Mousepad crashed and portals could not tell who was calling.
- A window screenshot had panels in it, the menu opened before its panel, clearing the clipboard left it pasting, a dodging panel lost its round corners, and drop-downs in Settings opened in the middle of the window.
- Settings fits the screen at 150% on a 1280×800 monitor.

Full list: [Lume changelog](https://github.com/the-sleepless/lume/blob/main/CHANGELOG.md).

## Install or update

Use Settings > Updates or `zzzyra-update`, then sign out and in again. The ISO is the one of Beta 11: after installing from it, update once to get this version.

## Tested

In a virtual machine: the tests of Lume and the update from Beta 12 with `zzzyra-update`. Real hardware was not tested with this package.
