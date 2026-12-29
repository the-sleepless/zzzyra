# Game mode and Windows compatibility

## Game mode

An installer option that installs GameMode and raises `vm.max_map_count`. Every user is added to the `gamemode` group, without which GameMode cannot change the CPU governor or process priority. It does not install Proton or Wine.

## Windows compatibility

- Installer option that installs Wine, Wine Mono, Wine Gecko and Winetricks.
- Planned: Proton and opening .exe files with a double click.
- Windows itself is not included.
