# poc/emu — emulation harness and captured evidence (B13-19, LevelOne WAB-8011)

Full-system QEMU (`qemu-system-mips -M malta`, big-endian MIPS32) with the unmodified vendor squashfs tree as
initramfs; the vendor init (`/etc/preinit`, `/sbin/init`, `rcS S boot`) and its daemons run as shipped.

| file | purpose |
|---|---|
| `run_vm.sh`, `vmd.py`, `vmc.py` | start one VM in a private network namespace, drive it (wait/serial/sh/stop requests over a unix socket) |
| `build_initrd.sh`, `guest-init.sh`, `guest-observe.sh`, `guest-last.sh`, `make_board_bin.py` | initramfs extras: lab `/init`, console observer on ttyS1, S99 marker, throw-away board-data stand-in |
| `mon2.sh` | watchers (process table, stored upload) started through a copy of busybox named `ash` so they survive `kill_remaining` |
| `check.sh`, `write_test.sh` | run the vendor's own `platform_check_image` / `default_do_upgrade` on given files |
| `make_poc_image.py` (in `poc/`), `poc_web_upload.py` (in `poc/`) | unsigned PoC image generator and the web-upload PoC that was executed |
| `http_transcript.txt`, `http_raw/` | commands and verbatim HTTP responses (login, upload) |
| `final_transcript.txt`, `serial_ttyS1_final_run.log`, `console_ttyS0_final_run.log` | guest console of the final run |
| `guest_check.txt`, `guest_write_test.txt` | vendor image check (rc per file) and flash routine output inside the guest |
| `parentcgi_handler_disasm.py`, `.txt` | annotated disassembly of the web upload handler (PLT names from `.rel.plt`) |

Emulator adaptations (all disclosed in the report): `/tmp/sysinfo/board_name=ap152`, `/etc/fw_env.config`,
`/dev/mtdblock5` as a regular file, and for the final run `/tmp/upgrade.log` symlinked to the lab console.
