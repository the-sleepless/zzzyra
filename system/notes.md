Zzzyra 0.1.0 Beta 11

Installed systems get it from Settings > Updates, or with `zzzyra-update`; sign out and in again afterwards.

New:

- Frame generation has three quality modes (Performance, Balanced, Quality) instead of the scale and the performance mode, and an optional queue of up to 3 frames that hides late ones at the cost of delay. It also follows fast turns better and keeps a log to find out what makes a game stutter.
- Assistants have a new permission, Force input: an action keeps going even if you touch the mouse or keyboard. Ctrl+Alt+Escape still cuts it. It is off by default.
- Actions of assistants answer after 25 ms instead of up to 350 ms.

Fixed:

- Opening the menu with Super over a full-screen window now shows every panel of that monitor.
- The installer adds users to the `gamemode` group when game mode is chosen, which GameMode needs to change the CPU governor and process priority.
- The installer names Zzzyra's login screen instead of Ly.

The full list is in the [Lume changelog](https://github.com/the-sleepless/Lume/blob/main/CHANGELOG.md).


The ISO was installed and signed in to Lume in a virtual machine (UEFI, automatic disk, ext4, systemd-boot, Flatpak, game mode), with no failed unit. The update from Beta 9 was not tested, and neither was real hardware.
