# GPU and AMD support

## Detection

The installer detects the GPU and preselects the best driver (e.g. open-source AMD). The user can change it.

## Optional AMD support

Selected by the user in the installer:

- CoreCtrl unlock (clock and fan control) through `/etc/modprobe.d/zzzyra-amdgpu.conf`: `ppfeaturemask=0xfff7ffff` (kernel default plus overdrive). No patch needed.
- polkit rule so CoreCtrl does not ask users with sudo (group `wheel`) for a password.
- CoreCtrl autostart.

The value lives in the initramfs rather than the kernel command line, so it works with every supported bootloader.
