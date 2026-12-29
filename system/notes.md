Zzzyra 0.1.0 Beta 12

This release updates only Lume, the desktop. Installed systems get it from Settings > Updates, or with `zzzyra-update`; sign out and in again afterwards. The ISO is the one of Beta 11: after installing from it, update once to get this version.

New, for assistants (MCP), all off by default:

- They do several things at the same time, and use windows that are covered or minimized while you keep your mouse and keyboard.
- After the first, a picture comes only when something really changed. Filters, made in the screenshot tool, ignore or wait for what you choose.
- Administrator and Code injection can be set to Allow. With Administrator allowed, an assistant can change anything on the system.
- Code goes into a game only if you list it as offline in Settings > Developer.
- They can turn the camera in games, hold keys down and wait up to an hour for a change.
- A program can be set to always connect, and menu items are found by name.

Fixed:

- Pasting in an X11 application could bring what was copied before.
- Lume in a window of another desktop took the connection of assistants from the main one.

The full list is in the [Lume changelog](https://github.com/the-sleepless/Lume/blob/main/CHANGELOG.md).

Lume was tested in a virtual machine. Injection into a real game and the camera in a real game were not tested.
