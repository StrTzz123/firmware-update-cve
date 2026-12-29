# PoC emulation evidence (CVE report job, 2026-12-29 06:57-07:18 host time)

Produced on the Tsinghua server with the lab kernel and scripts of the boot-only pass (`../zImage-6.1.100-oabi`,
`../lab-init`, sha256 in `../evidence.sha256`) and the PoC scripts in `../../poc/` (see `../../poc/README.md`).
The vendor initramfs (`system_EBW_2.12.22` -> kernel image -> XZ newc archive at 0x3409BC) was used unmodified;
the lab overlay only prepares a volatile QEMU `mtd-ram` flash with the vendor system/data images and the
firmware's default `/etc`, stores a lab web password through the firmware's own `htpasswd_changed` mechanism
and starts a root shell on a second UART. QEMU and the fake update server ran inside a loopback-only
`unshare -Urn` network namespace; one VM at a time; no QEMU process left behind.

| file | content |
|---|---|
| `unpack.log` | `poc/unpack.py`: zip members with MD5, uImage header fields (CRC32 recomputed), initramfs location |
| `forge.log` | `poc/forge_image.py`: vendor vs forged system image (same uImage name, CRC32 recomputed, banner marker) |
| `static_strings.txt` | `poc/verify_static.py`: update-related strings with file offsets in `lib/libmoros.so`, symbol scan, boot/config files |
| `run1_web_upload/transcript.txt` | `poc/poc_run.py`: GET / -> 401; partition MD5 before; upload; staged file; write; partition MD5 after |
| `run1_web_upload/httpd.log` | lab log (fake server requests + HTTP probe results) |
| `run1_web_upload/http_0*.txt` | raw HTTP responses (401 page, upload page with the MD5, "Update läuft" page) |
| `run1_web_upload/ttyAMA1.log` | complete guest shell output of the run (commands may repeat: a slow command was retried) |
| `run1_web_upload/console.log`, `qemu.cmd`, `lab-init.txt` | serial console, exact QEMU command line, lab init script |
| `run2_autoupdate/transcript.txt` | `poc/poc_autoupdate.py`: control run (wrong .md5) and attack run (matching .md5), self-reboot |
| `run2_autoupdate/httpd.log` | fake update server: every request the device made (path, Host, User-Agent, Authorization header = empty) |
| `run2_autoupdate/ttyAMA1.log` | device `/var/log/auto_update` streamed with `tail -f` (lines appear 3-4 times: the start command was retried) |
| `run2_autoupdate/explore_run1_*` | first exploratory run: the lab server answered every probed tarball; the device stored `config.txt` as configuration ("Update succeeded, new configuration stored"), other members were not named as expected ("could not create MD5 checksum") |

Not shown / limitations: the forged image was not booted (the vendor kernel needs AT91 hardware); QEMU's
`mtd-ram` does not keep its contents across the guest reset that `auto_update` triggers, so the system
partition could not be read back after the reboot (run 1 therefore reads it back right after the web update,
before any reboot); the stock `emu_boot_probe.py` cannot start this firmware (`../boot.json`: NoWebDaemon).
