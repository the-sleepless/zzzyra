# Testing

The installer erases disks: run it for real only in a virtual machine.

## Installer tests

From the repository:

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
.venv/bin/zzzyra-installer --dry-run
```

One test: `.venv/bin/pytest tests/test_plan.py::test_partition_naming`.

## ISO and installation

`scripts/build-iso.sh` builds the ISO (needs `archiso`; asks for sudo). For testing, `scripts/build-iso.sh --fast` builds it quicker but larger; release ISOs are built without it. `scripts/build-iso-fast.sh` does the same, offering to install `archiso` first and clearing the leftovers of a failed build.

Installer-only changes do not need a new ISO:

1. `mkdir -p build/serve`, `tar -C src -czf build/serve/src.tgz zzzyra_installer` and `python -m http.server 8765 --bind 127.0.0.1` inside `build/serve`.
2. In the VM: quit the installer with `q`, `loadkeys us`, `curl -s 10.0.2.2:8765/src.tgz | tar xz -C /usr/local/lib/zzzyra` and open `zzzyra-installer` (with `--config` to start prefilled).

`scripts/test-vm.sh` boots the newest ISO with the disk `build/vm/disk.raw`, creating it if missing; `--installed` boots that disk.

Cautions:

- The installed system may use the br-abnt2 keyboard: run `sudo loadkeys us` before typing `/`, `:` or `;`.
- For GRUB, Limine and EFISTUB, do not reset `OVMF_VARS` between installing and booting.
