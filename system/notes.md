Zzzyra 0.1.0 Beta 9

Installed systems get it with `zzzyra-update`; sign out and in again afterwards. This update still runs in the terminal. From then on, Settings > Updates does it.

New:

- Settings > Updates installs new versions of Zzzyra and Lume and updates programs and the kernel, with a progress bar. By default it only looks when you ask.
- Frame generation for the applications you mark in Settings > Frame generation. It needs a graphics card with Vulkan 1.3, is off by default and adds some delay to the controls. Intel cards were not tested.
- Settings > Developer lets an assistant, such as Claude, see and use the desktop through MCP. It is off by default.
- The installer offers Flatpak, with Flathub set up.
- Dock icons react to the right click and breathe while their application opens. Super+D shows the desktop.
- Sharing the screen shows a live picture of each screen and window to choose from.
- Each option in Settings is now in a single page.

Fixed:

- Heavy applications slow the desktop down less.
- Maximizing or resizing the Settings window was choppy.
- With several monitors, a full-screen window hid the panels of all of them.
- X11 applications: overlays that opened small, menus that lost the keyboard and windows resized beyond their limits.
- The pointer was missing from the screen shared by browsers.

The full list is in the [Lume changelog](https://github.com/the-sleepless/Lume/blob/main/CHANGELOG.md).

The ISO was installed and signed in to Lume in a virtual machine (UEFI, automatic disk, ext4, systemd-boot, Flatpak). The update from Beta 6 was not tested, and neither was real hardware.
