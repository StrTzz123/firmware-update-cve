# B14-10 — PoC emulation run (full-system QEMU), 2026-12-28

Recorded on the Tsinghua server (hostname `manakaao`) from
`~/FirmwareUpdateAudit/cve_reports/DrayTek/VigorAP_912C__B14-10/`, with the scripts now stored in
`../../poc/` (`poc/emu/poc_emu.py <report_dir> poc`). The earlier Codex run in the parent directory
is unchanged; this subdirectory only adds the `setFwbyApm` PoC run.

## Setup

* Same machine configuration as the Codex `ui` stage: `qemu-system-mips -M malta -cpu 24Kf -m 256`,
  Debian `vmlinux-4.19.0-21-4kc-malta`, PCnet NIC renamed to `br0` (192.168.1.2/24), the complete
  vendor squashfs tree as the initramfs, vendor boot chain `/etc/preinit -> /sbin/init -> rcS`.
  Exact command line: `qemu.txt`. Only guest ports 80/443 are forwarded to 127.0.0.1 (`restrict=on`).
* Guest-only aids (no vendor binary is modified): `LD_PRELOAD` MTD shim `b14-mtd.so`
  (`poc/emu/mtd_poc.c`) providing a volatile 1 MiB "Config" partition (`/dev/mtd0`, loaded with the
  factory defaults by the vendor `ralink_init renew`) and a **16 MiB "firmware" partition that is a
  RAM file** (`/dev/mtd1`, all `0xFF`); `/sbin/reboot` replaced by a script that logs the request.
* PoC: `poc/setFwbyApm_poc.py` (`poc_upload.txt` = its stdout; `http/` = raw request/response dumps).

## Result

`run.json` / `events.json`: goahead answered `GET /login.asp` 52.7 s after start; all probes
returned; the run ended after 73.3 s (QEMU exit 0, terminated by the driver).

| probe (`http/upload_probe_*`) | Authorization | fwsnum | response |
|---|---|---|---|
| 1 | none | 1 | `401 Unauthorized`, `WWW-Authenticate: Basic realm="VigorAP912C"`, body "APM Unauthorized" |
| 2 | admin:wrongpw | 1 | 401 |
| 3 | admin:wrongpw (password in the user field) | 1 | 401 |
| 4 | admin:admin | 1 | `500 Internal Server Error` + console `setFwbyApm():5943: serial number error` |
| 5 | admin:admin | 0 | `200 OK` (65507 staged bytes = 64 KiB text image + multipart wrapper) |

Serial console (`console.log`), after probe 5: `goahead SIGNAL(36) -> tr069_sig_handler()`,
`Unlocking firmware ...`, `Erasing firmware ...`, `Unlocking firmware ...`,
`Writing from <stdin> to firmware ...`, `65568+0 records in`, `128+1 records out`.
Second UART (`guest.log`): syslog `[APM] Do APM Firmware Upgrade.`, processes
`/bin/sh -c sleep 3 && reboot &` and `sleep 3` next to `goahead`, and the emulated firmware
partition afterwards: `fw_bytes_not_ff=65568`, the PoC text at offset 0, the multipart trailer at
0x10000. `after_login.asp.txt`: goahead still serves the login page afterwards.

The run was repeated with the delivered scripts (ports 54249 and 50111, the latter after the last script change;
`rerun/`) with the same results.
`qemu.err` only contains slirp send warnings for guest broadcasts (restrict=on).

## Extra run `altcheck/` — which credentials pass the gate

`poc/emu/poc_emu.py <report_dir> altcheck` boots the same machine; after the web listener is up the
guest runs `nvram_set 2860 Password Zz9qWm2x` (console excerpt in `altcheck/console_excerpt.txt`),
then only `--check-only` probes are sent (nothing staged or written). The probe-4 title printed by the
script is hard-coded ("default credentials (admin:admin)"); the real credentials of each file are on
its first command line:

| file | Basic credentials of probe 4 | response |
|---|---|---|
| `poc_admin_admin_after_change.txt` | admin:admin | 401 |
| `poc_admin_newpw.txt` | admin:Zz9qWm2x | 500 (handler reached: "serial number error") |
| `poc_newpw_newpw.txt` | Zz9qWm2x:Zz9qWm2x | 401 |
| `poc_root_newpw.txt` | root:Zz9qWm2x | 401 |

i.e. the gate is the administrator login (name = nvram `Login`, password = nvram `Password`), not a
separate APM secret.

Not emulated: real NOR flash, the vendor 3.3.8 kernel, wireless hardware, and a boot into the
written image. `dray_fwup` (PID 563) issues its own periodic reboot requests in this environment;
they are unrelated to the PoC (the request caused by the PoC is the one at uptime 57.53 s, i.e. 3 s
after the write).
