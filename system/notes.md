Zzzyra 0.1.0 Beta 6

Installed systems get it with `zzzyra-update`; sign out and in again afterwards.

**Security:** an unusual D-Bus message from another program could cut Lume off from notifications, the tray and the portals (RUSTSEC-2026-0724).

Fixed:

- The question to share the screen stayed after its application closed, and accepting it shared with nobody.
- A notification closed by its application stayed on the screen.
- A tray icon that refuses the left click now opens its menu.
- Settings did not show that a profile picture was set, so it could not be removed.
- A volume slider jumped back while it was dragged.
