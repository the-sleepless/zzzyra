Zzzyra 0.1.0 Beta 4

Installed systems get it with `zzzyra-update`. It installs `greetd` and `python`.

**The login screen changes at the next boot.** It asks for the password of the user shown; Left and Right pick another one. Ly stays installed: `sudo systemctl disable greetd && sudo systemctl enable ly@tty1` goes back to it.

- A new login screen, without a session list: it starts Lume. `session=<command>` in `/etc/zzzyra/greeter.conf` starts something else.
- A welcome screen in the first session.
- Less processor use in Settings; a dodging dock opens only where it is.
- System Monitor lists the applications that are open.
- Fixed: the bell stayed lit, the screen could keep the console after switching back, and some text stayed in English.
- ISO: named Zzzyra throughout, quieter boot, and the installer's choices follow the arrow keys. It installs Lume 0.1.0-12; run `zzzyra-update` after installing.
