# NETGEAR Nighthawk RAX120 — Undocumented ubootupg.cgi endpoint writes uploaded data to /dev/mtd/0 and reboots without image integrity or timestamp token checks

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345 Insufficient Verification of Data Authenticity (also CWE-352 CSRF: no timestamp token, CWE-862) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (LAN admin-authenticated upload; pre-configuration wizard state `hijack_process != 3` accepts unauthenticated LAN requests) |
| Affected firmware | RAX120-V1.0.0.84.zip → RAX120-V1.0.0.84.img (V1.0.0.84, 2019-03) |
| SHA-256 | `e14b2097433ebe1e879ec27722c04f4b9e3379d43b668bf8dac16e6ed248160f` (zip); img `2e4990572e022b4806917e03cd55db6f89d9d61057dc5da6db94e0f3fbcba486` |
| Vendor | NETGEAR |
| Firmware ID | B10-20 |
| Report date | 2026-12-29 |

## CVE Submission Summary

NETGEAR Nighthawk RAX120 firmware exposes an undocumented `POST /ubootupg.cgi` endpoint in its web CGI binary that writes an uploaded file directly to the first flash partition (`/dev/mtd/0`, bootloader area) and reboots the device without any image integrity, signature, or CSRF `timestamp` validation. Dynamic execution of the unmodified vendor binary under `qemu-aarch64` confirmed arbitrary upload acceptance, invocation of `mtd write` and `reboot`, and unauthenticated reachability in setup-wizard state.

- **Affected Product & Firmware:** NETGEAR Nighthawk RAX120, firmware V1.0.0.84 (`RAX120-V1.0.0.84.zip` / `.img`, 2019-03)
- **Vulnerability Type & CWE:** CWE-345 (Insufficient Verification of Data Authenticity); secondary CWE-352 (CSRF due to missing `timestamp` token) and CWE-862 (Missing Authorization on handler-level token check)
- **Vulnerable Component / Function:** `/usr/sbin/net-cgi` upload handler for `/ubootupg.cgi` at `0x40746c`–`0x40755c` (dispatch record at `.data` `0x4c5770`)
- **Attack Vector & Preconditions:** Adjacent-network (LAN) HTTP multipart POST; requires an authenticated admin session when configured (`PR:H`), is unauthenticated when `hijack_process != 3` (setup wizard incomplete), and omits the `timestamp` CSRF check
- **Confirmed Impact:** Arbitrary unverified data written to `/dev/mtd/0` followed by forced reboot, enabling permanent boot failure (DoS) or persistent bootloader compromise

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
and force a reboot. Running the unmodified `net-cgi` binary under QEMU user-mode emulation confirmed
these exact write and reboot command executions as well as the authentication gate behavior.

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
admin visits would also be accepted (browsers attach the cached Basic credentials to cross-site
form submissions).

**Target of the write.** `/dev/mtd/0` is the first flash partition of the Qualcomm IPQ807x layout;
the firmware's own `/sbin/bit_flip_check` comments "Get uboot partition number (mtd0 - mtd18) from
uboot team", i.e. mtd0 belongs to the bootloader partition group. The partition name itself comes
from the SoC SMEM table and is not part of the published image. For comparison, the standard
`firmware_update` path checks only an 8-bit additive checksum (`mvn w0, w0` at `0x401074`,
`cmp w19, #0xff` at `0x414214`), whereas `ubootupg.cgi` performs no checksum check at all.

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
no `device:RAX120` string).

## Impact

An attacker who can reach `ubootupg.cgi` controls the raw content of the first flash partition
and triggers a reboot. With arbitrary unverified data the router no longer boots (permanent denial
of service, A:H); with a crafted bootloader image written to `mtd0` the attacker gains control of
the device before the kernel starts (persistent compromise at the highest privilege, C:H/I:H).
The base score `6.8 CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` reflects an adjacent-network
admin-authenticated upload; exposure is broader when cross-site requests omit the `timestamp`
token or while the router remains in its unauthenticated setup-wizard state.

## Suggested Remediation

1. Remove `ubootupg.cgi` from production firmware, or gate it behind a signed-image check
   (verify a vendor RSA/ECDSA signature over the bootloader image before any `mtd write`).
2. Call the `timestamp`/permission check (`0x40a58c`) in the handler and reject requests without
   a valid admin session; require a recent authentication for bootloader operations.
3. Do not boot an unverified bootloader partition: enable verified boot in the SoC boot ROM /
   APPSBL chain so a modified mtd0 is refused.

## Emulation Verification

**Full-system QEMU boot (`emulation_evidence/`):** the vendor rootfs boots on a Debian
6.1.0-50-arm64 kernel (`qemu-system-aarch64 -M virt`, TCG) up to `DUT_boot_up_done` with lighttpd
listening on ports 80/443. In that environment `net-cgi`'s `main()` exits early with
"lang_flash or pot flash partition is missing ..." (`0x404518`–`0x4046e4`) when `part_dev
language|pot|firmware` returns no `mtd` devices, so handler-level verification was executed
directly against the unmodified CGI binary under `qemu-user`.

![image](image/5_emulation.png)

**qemu-user execution, unmodified vendor binary (`poc/emu/run_l2_ubootupg.sh`):** `/usr/sbin/net-cgi`
runs under `qemu-aarch64 10.2.1 -L / -strace` inside a bubblewrap jail (own PID/network
namespaces, no `/proc` mounted, read-only rootfs). It receives the PoC multipart POST request on
stdin with the CGI environment lighttpd would set. The busybox `mtd` and `part_dev` applets are
replaced by a static stand-in that records every command invocation (`xh.c`), and a test
`datalib` answers `config_get("hijack_process")` with the configured test value (`3` for a
password-protected router, or `1` for setup-wizard state).

```sh
bash poc/emu/run_l2_ubootupg.sh <rootfs> <out> 127.0.0.1          # vendor treats loopback as authenticated
bash poc/emu/run_l2_ubootupg.sh <rootfs> <out2> 192.168.1.100      # negative control: no credentials
HIJACK_PROCESS=1 bash poc/emu/run_l2_ubootupg.sh <rootfs> <out3> 192.168.1.100   # setup-wizard state
```

![image](image/3_emulation.png)

The syscall trace of the run shows the unmodified binary storing the uploaded bytes and spawning
both `/sbin/mtd write` and `/sbin/reboot` via `/bin/sh`, returning HTTP `200 OK`; the negative
control (no credentials, `hijack_process=3`, client `192.168.1.100`) is rejected with HTTP
`401 Unauthorized` and `WWW-Authenticate` before reaching the handler:

![image](image/4_emulation.png)

| Static claim | Observed dynamic result |
|---|---|
| Upload stored as `/tmp/uboot-upgrade.bin`, no validation | `openat("/tmp/uboot-upgrade.bin", O_WRONLY\|O_CREAT\|O_TRUNC)`; the 65536 bytes passed to `mtd write` are byte-identical to the marker payload (sha256 `fcfd6a76b366a81190e3416cac16478f604ca2eee7a539f7824ed2c01d9b918c`) |
| `mtd write … /dev/mtd/0` then `reboot` | `execve("/bin/sh", {"sh","-c","/sbin/mtd write /tmp/uboot-upgrade.bin /dev/mtd/0 > /dev/null"})`, followed after `sleep 6` by `execve("/bin/sh", {"sh","-c","/sbin/reboot > /dev/console"})` |
| Gate rejects unauthenticated clients when `hijack_process=3` | HTTP 401 + `WWW-Authenticate`, `rm /tmp/is_login_*`, handler not reached |
| Gate open when `hijack_process != 3` | Unauthenticated POST from `192.168.1.100` with `hijack_process=1` reaches the handler and produces the same write/reboot trace |
| No `timestamp` needed | Request carrying no `timestamp` field or session cookie accepted in all handler runs |

## References

- Firmware URL: https://www.downloads.netgear.com/files/GDC/RAX120/RAX120-V1.0.0.84.zip
- Firmware ID: B10-20
- Emulation records: `emulation_evidence/` (full-system boot), `emulation_evidence/l2_qemu_user/` (unmodified `net-cgi` handler traces)
