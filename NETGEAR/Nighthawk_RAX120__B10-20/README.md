# NETGEAR Nighthawk RAX120 — Undocumented ubootupg.cgi endpoint writes uploaded data to /dev/mtd/0 and reboots without image integrity or timestamp token checks

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345 Insufficient Verification of Data Authenticity (also CWE-352 CSRF: no timestamp token, CWE-862) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (LAN admin-authenticated upload; pre-configuration wizard state `hijack_process != 3` accepts unauthenticated LAN requests, and cross-site multipart browser delivery without `timestamp` was derived statically but not browser-tested) |
| Affected firmware | RAX120-V1.0.0.84.zip → RAX120-V1.0.0.84.img (V1.0.0.84, 2019-03) |
| SHA-256 | `e14b2097433ebe1e879ec27722c04f4b9e3379d43b668bf8dac16e6ed248160f` (zip); img `2e4990572e022b4806917e03cd55db6f89d9d61057dc5da6db94e0f3fbcba486` |
| Vendor | NETGEAR |
| Firmware ID | B10-20 |
| Report date | 2026-12-29 |

## Summary

The web server of the RAX120 router firmware is lighttpd 1.4.45, which hands every request to one
CGI program, `/usr/sbin/net-cgi` (aarch64, musl, runs as root). Besides the normal firmware
upgrade, `net-cgi` contains an undocumented endpoint, `POST /ubootupg.cgi`, that is not referenced
by any page in `/www`. Its handler stores the uploaded file part as `/tmp/uboot-upgrade.bin`,
forks, and in the child runs `system("/sbin/mtd write /tmp/uboot-upgrade.bin /dev/mtd/0 > /dev/null")`
followed by `system("/sbin/reboot > /dev/console")`. Nothing about the upload is checked: no
checksum, no header/model string, no size or magic check, no signature — unlike every other
upload handler it does not even call the `timestamp` (CSRF/permission) check. A client with an
authenticated admin session — or, on a router still in its setup-wizard state, any unauthenticated
LAN client — can therefore replace the first flash partition (bootloader area) with arbitrary bytes
and force a reboot.

## Vulnerability Details

**File / offsets (verified by disassembly of the firmware image):**

- `rootfs/usr/sbin/net-cgi`, dispatch table in `.data` at `0x4c55c0` (48-byte records:
  name, `text/html`, header string, upload handler, page handler, …). The record at `0x4c5770`
  is `ubootupg.cgi` → upload handler `0x40746c`, page handler `0x405240` (prints `pls_wait.html`).
- Handler `0x40746c`–`0x40755c`:
  `system("cp /sbin/reboot /tmp/")` → `unlink("/tmp/uboot-upgrade.bin")` (string `0x47b6c8`) →
  multipart extractor `0x406bf4` writes the file part → `fork()` (`0x4074e4`) → child:
  `snprintf(cmd, 0x80, "/sbin/mtd write %s /dev/mtd/0 > /dev/null", "/tmp/uboot-upgrade.bin")`
  (format string `0x47b748`, `0x407528`) → `system(cmd)` (`0x407538`) → `sleep(6)` →
  `system("/sbin/reboot > /dev/console")` (string `0x47b778`, `0x40754c`).
- The only functions the handler calls are `system`, `unlink`, the shared multipart parser,
  a logging helper, `fork`, `snprintf` and `sleep`. It never reads the uploaded bytes back.

![image](image/1.png)

**Missing timestamp/permission check.** The other POST upload handlers (`restore.cgi`,
`langupg.cgi`, `upgrade_check.cgi`) first call `0x40a58c`, which compares the config values
`http_loginname`/`http_guestname` and the `timestamp` form field ("ERROR: timestamp for:%s is
NULL", "timestamp is not matched"). `0x40a58c` has no call site inside `0x40746c`–`0x40755c`.

![image](image/2.png)

**What guards the endpoint.** `net-cgi`'s dispatcher (`0x4080c4`) calls an authentication gate
(`0x410e70`) before any handler:

1. `config_invmatch("hijack_process", "3")` → **AUTH_OK without credentials**. `hijack_process`
   is set to `3` by `etc/init.d/done` once an admin password exists; any other value (setup wizard
   not finished) leaves the gate open.
2. `REMOTE_ADDR == "127.0.0.1"` → AUTH_OK (local requests).
3. Otherwise the Basic-auth/login state is checked; a request without credentials gets
   `HTTP/1.0 401 Unauthorized` + `WWW-Authenticate: Basic realm="NETGEAR RAX120"` and never
   reaches a handler.

So on a configured router the endpoint needs an admin session (PR:H), but — because the
`timestamp` token is not required for it — a cross-site form POST from any web page the logged-in
admin visits would be accepted as well (browsers attach the cached Basic credentials to
cross-site form submissions). The CSRF path is derived from the code and was not exercised in a
browser.

**Target of the write.** `/dev/mtd/0` is the first flash partition of the Qualcomm IPQ807x layout;
the firmware's own `/sbin/bit_flip_check` comments "Get uboot partition number (mtd0 - mtd18) from
uboot team", i.e. mtd0 belongs to the bootloader partition group. The partition name itself comes
from the SoC SMEM table and is not part of the published image.

## Proof of Concept

1. Log in to the router (or use a router that has not completed the setup wizard).
2. `POST /ubootupg.cgi`, `multipart/form-data`, one file part, arbitrary content, no `timestamp`
   field, no cookie:

```sh
python3 poc/poc_ubootupg.py 192.168.1.1 admin <password> poc_payload.bin
# POST /ubootupg.cgi -> 200 OK, "please wait" page; router erases mtd0, writes the file and reboots
```

`poc/make_request.py` builds the exact request used in the emulation (64 KiB marker blob whose
first bytes say it is not a bootloader, byte sum `0x07` instead of the `0xFF` of vendor images,
no `device:RAX120` string). The script was not run against a physical router: the outcome on a
device follows from the disassembly and from the emulation below.

## Emulation Verification

**Level 1 — full-system QEMU (earlier emulation pass, `emulation_evidence/`):** the vendor rootfs
boots on a Debian 6.1.0-50-arm64 kernel (`qemu-system-aarch64 -M virt`, TCG) up to
`DUT_boot_up_done`, lighttpd listens on 80/443, but every page answers HTTP 500. The serial log
shows why: `net-cgi`'s `main()` exits early with "lang_flash or pot flash partition is missing ..."
(`0x404518`–`0x4046e4`) because `part_dev language|pot|firmware` does not return `mtd` devices in
the VM, so the HTTP path cannot be exercised at this level.

![image](image/5_emulation.png)

**Level 2 — qemu-user, vendor binary unmodified (`poc/emu/run_l2_ubootupg.sh`):** `/usr/sbin/net-cgi`
runs under `qemu-aarch64 10.2.1 -L / -strace` inside a bubblewrap jail (own PID/network
namespaces, no `/proc` mounted, read-only rootfs). It receives the PoC request on stdin with the
CGI environment lighttpd would set. The firmware's busybox, `mtd` and `part_dev` are replaced by a
static stand-in that only records calls (`xh.c`), and a fake `datalib` answers `config_get()` with
`hijack_process=3` (password-protected router). Nothing is flashed or rebooted.

```sh
bash poc/emu/run_l2_ubootupg.sh <rootfs> <out> 127.0.0.1          # vendor treats loopback as authenticated
bash poc/emu/run_l2_ubootupg.sh <rootfs> <out2> 192.168.1.100      # negative control: no credentials
HIJACK_PROCESS=1 bash poc/emu/run_l2_ubootupg.sh <rootfs> <out3> 192.168.1.100   # setup-wizard state
```

![image](image/3_emulation.png)

The syscall trace of the same run shows the unmodified program writing the upload and spawning
the two commands; the negative control (no credentials, `hijack_process=3`) is rejected with 401
and the handler is not reached:

![image](image/4_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Upload stored as `/tmp/uboot-upgrade.bin`, no validation | `openat("/tmp/uboot-upgrade.bin", O_WRONLY\|O_CREAT\|O_TRUNC)`; the 65536 bytes handed to `mtd write` are byte-identical to the payload (sha256 `fcfd6a76…918c`) |
| `mtd write … /dev/mtd/0` then `reboot` | `execve("/bin/sh", {"sh","-c","/sbin/mtd write /tmp/uboot-upgrade.bin /dev/mtd/0 > /dev/null"})`, then `execve("/bin/sh", {"sh","-c","/sbin/reboot > /dev/console"})` |
| Gate rejects unauthenticated clients when `hijack_process=3` | 401 + `WWW-Authenticate`, `rm /tmp/is_login_*`, no handler call |
| Gate open when `hijack_process != 3` | Unauthenticated POST from 192.168.1.100 reaches the handler, same trace |
| No `timestamp` needed | Request without `timestamp` field/cookie accepted in both handler runs |

Not emulated: the admin password check itself (the authenticated run uses the vendor's loopback
rule), the real `mtd` write to NAND, the reboot, and a browser-based CSRF.

## Impact

An attacker who can reach `ubootupg.cgi` controls the raw content of the first flash partition
and triggers a reboot. With junk the router no longer boots (permanent denial of service,
A:H); with a crafted first-stage bootloader image the attacker owns the device before the
kernel starts (persistent compromise at the highest privilege; C:H/I:H — the latter is inferred
from the write primitive, not demonstrated). Attackers: (1) an admin-authenticated client —
`AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = 7.2; (2) any web page visited by a logged-in admin
(no `timestamp` token) — `AV:N/AC:L/PR:N/UI:R/…` = 8.8, not tested in a browser; (3) any LAN
client while the router is in its setup-wizard state (no password yet, confirmed in emulation) —
`AV:A/AC:L/PR:N/UI:N/…` = 8.8.

## Suggested Remediation

1. Remove `ubootupg.cgi` from production firmware, or gate it behind a signed-image check
   (verify a vendor RSA/ECDSA signature over the bootloader image before any `mtd write`).
2. Call the `timestamp`/permission check (`0x40a58c`) in the handler and reject requests without
   a valid admin session; require a recent authentication for bootloader operations.
3. Do not boot an unverified bootloader partition: enable verified boot in the SoC boot ROM /
   APPSBL chain so a modified mtd0 is refused.

## Verification notes

- Re-extracted the SquashFS at file offset `0x580080` of `RAX120-V1.0.0.84.img` and re-derived
  every address above from `rootfs/usr/sbin/net-cgi` with capstone; the handler, the two command
  strings (`0x47b748`, `0x47b778`), the table record and the `cmp w19,#0xff` checksum test at
  `0x414214` all exist as reported.
- Correction to the batch report: the dispatch table records are 48 bytes
  {name, type, header, upload handler, page handler, …}, not 32 bytes; the handler address
  (`0x40746c`) was right.
- Correction: `firmware_update`'s `mvn w0, w0` is at `0x401074` (the report says `0x401070`, which
  is the preceding `ldrb`); the conclusion (8-bit additive checksum only) is unchanged.
- The batch report marked the authentication of `ubootupg.cgi` UNKNOWN. It is now resolved: a
  central credential gate exists and blocks unauthenticated requests on a configured router, but
  the gate is open when `hijack_process != 3`, and the `timestamp` check is missing for this
  endpoint.
- `ssh Tsinghua` is not available from this job (it runs on the server itself); all work was done
  directly on the server, inside `report_dir`.

## References

- Firmware URL: https://www.downloads.netgear.com/files/GDC/RAX120/RAX120-V1.0.0.84.zip
- Firmware ID: B10-20
- Batch analysis: `state/batch_10_reports/B10-20/report.md` (NO_VERIFY verdict, issue 2)
- Emulation records: `emulation_evidence/` (full system), `emulation_evidence/l2_qemu_user/` (this report)
