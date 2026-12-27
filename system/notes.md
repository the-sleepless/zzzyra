Zzzyra 0.1.0 Beta 5

Installed systems get it with `zzzyra-update`; sign out and in again afterwards.

**Desktop monitors start at 75% brightness.** Settings > Screen goes from 25% to 100%.

- Alt+Tab shows the contents of each window.
- Shortcuts no longer reach the focused application.
- Global shortcuts for applications, such as push-to-talk: turn on the portal option in the application, then choose the keys in Settings > Shortcuts.
- Marking of screenshots: pen, arrow, box, text and blur.
- A microphone icon mutes all microphones while one is in use; the clipboard icon shows only when it has something.
- A notification tells when a program crashes.
- `zzzyra-restore` puts a Btrfs system back as it was in a snapshot.
- Kernel messages are no longer written over the login screen.
- Panel items offer to move and remove only in edit mode.
- Fixed: screenshots and copied images were missing from the clipboard history.

Known issue, also in earlier versions: a program already running in your session can cut Lume off from D-Bus (RUSTSEC-2026-0724). The fix is planned for the next version.
