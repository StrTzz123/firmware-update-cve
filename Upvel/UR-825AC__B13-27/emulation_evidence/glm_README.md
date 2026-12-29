# B13-27 emulation evidence — report-writing pass (GLM)

Added next to the Codex run (`README_run.md`, `commands.sh`, `boot.json`, `console.log`, `probes.txt`, …), which is
reused unchanged. All runs were made on this server (the `ssh Tsinghua` alias does not exist here), one VM at a time,
with `qemu-system-mips -M malta -cpu 24Kf -m 256`, kernel `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`
and the vendor 12.07.16 rootfs as initramfs (BusyBox init, vendor rcS, boa and image_upgrade unmodified).

| File | Content |
|---|---|
| `glm_cli_console.log` | serial console of the final CLI-updater run: forged image accepted and written, negative control rejected, genuine image accepted, `md5sum -c` with attacker list |
| `glm_cli_malta.log`, `glm_cli_malta-argv.txt`, `glm_cli_initramfs.log` | QEMU command line, timing, hashes of the files packed into the initramfs |
| `glm_cli_http-get-root.txt` | `GET /` answered by the vendor boa (HTTP 200) after the PoC stage |
| `glm_web_console.log`, `glm_web_malta.log`, `glm_web_malta-argv.txt` | web-path run: default auto-update setting, `/proc/bootbank` stand-in, five small POST probes that reach boa's `fmmgmt.c` code, two full-size POSTs answered with 400 |
| `glm_web_http_get_upload_noauth.txt`, `glm_web_http_get_upload_adminupvel.txt` | `/upload.htm` without credentials (487-byte redirect page) and with `admin:adminupvel` (real upload page) |
| `glm_web_http_post_formUpload_bad.txt`, `glm_web_http_post_formUpload_evil.txt` | the `400 Bad Request` responses (web upload not verified) |
| `glm_rtkfw_check.txt` | `rtkfw.py check` on the vendor image, the forged image and the negative control |
| `glm_forged_image_info.txt`, `glm_expected_md5.json`, `glm_mksquashfs.log` | host-side record of `poc_evil.bin` / `poc_bad.bin` and the expected partition hashes |

Scripts that produced them: `../poc/emu/` (`run_l1.sh`, `run_l1_web.sh`). Console noise marked in the screenshots
(`[... N console noise line(s) … removed ...]`) consists of `Illegal instruction` from the firmware's own busybox
`od` applet and `cat: can't open '/proc/rtl865x/port_status'` lines printed by vendor background daemons.

`glm_cli_malta_rerun.log`: second execution of the packaged `poc/emu/run_l1.sh` after the report was written; its
console output is identical to `glm_cli_console.log` except for the md5 of `/dev/mtdblock0`, whose low part holds the
default configuration that `firstload` regenerates on every boot.
