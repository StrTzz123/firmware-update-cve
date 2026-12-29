# Full-system emulation of VigorAP 918R v1.4.9 (firmware ID B12-09)

QEMU has no IPQ40xx machine, so the vendor kernel is not used. The vendor SquashFS (`ubi_rootfs`
volume) is packed unchanged into an initramfs together with a small `/b12` segment and booted with
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512` and the harness kernel
`~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`. `/b12/init.sh` starts the observer on the serial
console and then `exec /init` (vendor init → procd → `/etc/rc.d/*` → `S99drayRC` → `goahead`).

## Files
| File | Purpose |
|---|---|
| `run_vm.py` | builds `firmware.cpio.gz`, starts exactly one VM (user-net with `restrict=on`, loopback `hostfwd` only), waits for the guest listener marker on the serial console and runs the HTTP PoC |
| `poc_final.py` | HTTP PoC driver of the final run (steps 1-9b of the transcript); `poc_manual.py` is the earlier minimal driver |
| `init.sh`, `observe.sh` | guest init + observer (MTD stand-ins, interface names, `/data`, status ticks) |
| `fake/reboot` | PATH stub that logs and blocks instead of rebooting |
| `flash-board.c` | `LD_PRELOAD` ioctl shim giving the RAM files the MTD geometry of the Config/Factory partitions (from `emulation_evidence/`) |
| `mk_emu_text.py` | extracts the verbatim console / HTTP excerpts used for the screenshots |
| `poc-vm-qemu-command.txt`, `poc-vm-result.json` | exact QEMU command line and result of the final run |
| `poc-http-transcript.txt`, `poc-http-result.json` | raw HTTP transcript of the PoC (final run) |
| `poc-guest-console-extract.txt`, `poc-guest-console-boot.log` | serial console excerpt (screenshot source) and the boot part of the console log |

`run_vm.py` resolves helper files directly from `poc/emu/` and expects the extracted vendor SquashFS
rootfs in `_work/rootfs/` (`7z x` → `dd bs=64 skip=1` → `ubireader_extract_images` → `unsquashfs -d`,
overridable via `WORK_DIR`). Run from the report root:

```sh
python3 -I poc/emu/run_vm.py      # ~3 min boot + PoC, logs in _work/emu/
```

## Guest-environment adaptations (no vendor binary or script is modified)
1. **MTD**: `Config`, `0:APPSBLENV`, `Factory` are RAM files with a bind-mounted `/proc/mtd`; rc scripts get
   `LD_PRELOAD=/b12/flash.so` through a bind-mounted `/etc/rc.common` wrapper.
2. **`/data`**: `mount -t tmpfs -o size=16m ubi0:data /data`. `/bin/goahead` starts with
   `df | grep ubi | grep data` (0x89f90) and exits with `Please upgrade uboot to v5 or later` /
   `goahead terminate!!!` when no UBI data volume is mounted — this is what stopped the earlier
   emulation record (`emulation_evidence/README_run.md`).
3. **`reboot`**: `/b12/fake/reboot` is first in PATH. In the emulated guest `bin/dray_fwup` reaches its
   error path and calls `system("reboot")` repeatedly; with `-no-reboot` the first call ended the VM.
   The stub logs the caller chain and blocks.
4. **Interface names**: the two extra virtio NICs are named `ath0` / `ath90`. `goahead` (single-threaded)
   polls `ifconfig -a | grep "^ath0"` / `"^ath90"` in 30 × `sleep(2)` loops before it serves requests.
5. **br0 address**: the guest's `udhcpc -i br0` accepts a lease from QEMU's built-in DHCP server, so `br0`
   changes from the firmware default `192.168.1.2` to `192.168.1.15`; port forwards are set up for both.

Not emulated: vendor kernel 3.14.43 and its drivers (wireless, switch, NAND), real flash writes, the
bootloader. `dray_fwup`'s reboot error path and the DHCP lease are consequences of this environment.
