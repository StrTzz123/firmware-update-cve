# poc/emu — B05-13 Flyingvoice FTA5102E2 V3.32

Full-system emulation of the vendor rootfs and the PoC. Run `bash reproduce.sh <empty workdir>`
(about 5 minutes; boots one QEMU VM at a time and terminates it).

| File | Purpose |
|---|---|
| `reproduce.sh` | unpack -> build -> run4 -> run5 -> screenshots |
| `build.sh` | builds the lab helpers, the attacker images and the initramfs(es) inside `<workdir>` |
| `mkpoc.py` | splices the re-packed rootfs into image A and re-stamps CRC-16/XMODEM at header 0x0c (`poc_fw.bin`), keeps `poc_fw_nocrc.bin` as negative control |
| `mkinitrd.py` | stdlib newc cpio.gz packer (owner 0:0, adds `dev/console`) |
| `guest-boot.sh` | `rdinit`: mounts, NIC modules, `br0` 192.168.1.1/24, `LD_PRELOAD=/lab/nvram.so`, `exec /sbin/init` |
| `nvram.c` | volatile NVRAM stand-in (`nvram_get/set/bufget/bufset/init/close/commit`, file-backed in `/lab/state`) |
| `nic.S` | freestanding `finit_module` loader for the matching `mii.ko`/`pcnet32.ko` |
| `run_poc.py` | VM driver: serial shell on `ttyS1`, HTTP client, raw-socket upload; writes console/HTTP/serial logs |
| `adis.py` | capstone disassembly of `mtd_op` with GOT slot / lazy-stub / string annotations |
| `make_shots.py` | renders `image/*.png` from the real logs |
| `evidence/run4`, `evidence/run5` | raw logs of the runs quoted in README.md (`SHA256SUMS` next to them) |

Line numbers in `image/4_emulation.png` and `image/5_emulation.png` refer to `evidence/run4/console.log` and
`evidence/run5/console.log` after `tr -d '\r'` (the firmware prints bare CR line endings).

What the lab cannot do: no MTD device (the Debian 4.19 Malta kernel has no flash emulation and the
vendor `nvram_test.ko`/MTD drivers are for Linux 2.6.36), so `mtd_op` stops at
`Can not recongnition the flash size` and crashes in `strlen()`; the flash write is not shown.
The NVRAM stand-in is volatile, so nothing persists across boots.
