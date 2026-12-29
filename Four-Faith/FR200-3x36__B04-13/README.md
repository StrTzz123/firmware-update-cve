# Four-Faith FR200-3x36 — unsigned firmware upload via `upgrade.cgi` with no authentication (factory default) and a hard-coded `ffadmin:ffadminff` web account

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345 (Insufficient Verification of Data Authenticity); CWE-347 (Improper Verification of Cryptographic Signature); CWE-798 (Use of Hard-coded Credentials); CWE-287 (Improper Authentication) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (verified LAN management interface `192.168.4.1:80`, no credentials required; hard-coded `ffadmin:ffadminff` preserves `PR:N` after password change; `9.8` `AV:N` only if WAN port `8088` is reachable — unverified) |
| Affected firmware | `FR200-3x36-STD-VPN-20201225.zip` — Four-Faith FR200 v1.0 std, build "Dec 25 2020 10:17:05 (SVN revision: 4909M)" |
| SHA-256 | `4be8733737f95139c67d34df58455b0fad0495548abb8825b73fca9960b5b67a` (ZIP; inner `.flash` `82c4fcb39093716115922daeec41e83b043ee5143286f4866234fe8ca761068f`) |
| Vendor | Four-Faith (Xiamen Four-Faith) |
| Firmware ID | B04-13 |
| Report date | 2026-12-29 |

## Summary

The DD-WRT-derived web server `/usr/sbin/httpd` of the Four-Faith FR200-3x36 industrial cellular router
(MT7620, MIPS32 LE, Linux 2.6.36, BusyBox 1.19.2) accepts firmware images at `POST /upgrade.cgi` without
checking their authenticity: `sys_upgrade()` compares only the magic, architecture and type fields of the
64-byte uImage header and then streams the upload to the vendor flasher. Neither the uImage CRCs nor any
signature or digest are ever verified, so any image with a well-formed 64-byte header is handed to the
flasher for the kernel/rootfs partition. The endpoint is reachable without privileges as shipped:
while the factory default `http_username`/`http_passwd` are unchanged, httpd skips HTTP authentication
completely for this URL, telnetd is enabled by default with root `admin`/`admin`, and even after the
administrator changes the password httpd still accepts the account `ffadmin`/`ffadminff` that is
hard-coded in its Basic-auth routine. An attacker with IP reachability to the management interface
(verified on LAN `192.168.4.1:80`; `remote_management=1`/`http_wanport=8088` are also present in factory defaults, though WAN reachability was not verified)
can therefore flash arbitrary firmware and take full, persistent control of the router.

## Vulnerability Details

### 1. No firmware authenticity check in the web upgrade path (`httpd`, `sys_upgrade` @ 0x411154)

The image inside the ZIP is a whole-flash layout: uImage kernel at 0x0 (LZMA, Linux 2.6.36) and a
SquashFS 4.0 rootfs at 0x200000 (MIPS32 LE, uClibc). `/usr/sbin/httpd` is the DD-WRT web server; its
handler table maps `upgrade.cgi*` (string @ 0x418664) to `do_upgrade_post` @ 0x411b10 → `sys_upgrade`.
`sys_upgrade` is the only code that looks at the uploaded bytes before they are handed to the flasher:

* 0x411558-0x411564: header magic must be `0x27051956` (else `"Bad Magic Number %x[%x][%x]"`, 0x419e00);
* 0x411568-0x411570: `ih_arch` (header[29]) must be 5 = MIPS (else `"Unsupported Architecture"`, 0x419e20);
* 0x411560-0x41157c: `ih_type` (header[30]) must be 2 = kernel (else `"not kernel img"`, 0x419e3c);
* afterwards `mktemp("/tmp/uploadXXXXXX")`, `mkfifo(path, 0700)`, `_eval({"write", fifo, "<n>"})`
  (0x4111f8-0x411274; `n` = upload length rounded up to 4 KiB minus 0x1000, 49152 in the run) and a `safe_fwrite()` loop
  (0x411940-0x4119a4) that copies the remaining upload into the FIFO. A second "code pattern" test
  (0x4118e8-0x411918, `"code pattern correct!"`) only repeats the same four magic bytes.

`ih_hcrc`, `ih_dcrc` and the payload are never read. httpd imports no cryptographic verification
primitive (177 undefined dynamic symbols, none of `EVP_*`, `RSA_*`, `SHA*`, `MD5*`; `libcrypto`/`libssl`
are linked only for the HTTPS/IPsec helpers), and no public key or certificate is used by the update
path (`/etc/cert.pem`, `/etc/key.pem`, `/etc/ca_yun.crt` belong to HTTPS/OpenVPN/cloud functions).

![image](image/1.png)

The other update entry points are equally unverified (re-checked statically): `/usr/sbin/remote_manager`
(cloud push) and `/usr/sbin/wdown` do not even link `libssl`/`libcrypto`; the USB auto-upgrade script
`/etc/auto_upgrade:113-131` takes the version from the file name (`ls ...uimage-F3x36H-*.flash | sort -r
| head -1`, `cut -f5 -d "-"`) and runs `mtd -r write $firmware /dev/mtd5`; the flasher itself
(`/sbin/write` → multi-call `rc`: `Bad trx header`, `TRX check failed!`, `-f force write without trx
checks`) only does TRX header/size checks. The anti-downgrade branch of `sys_upgrade`
(0x4116c8-0x4117ec: `boardrev` `0x1307`, `boot_hw_model` `E300|32XN|61XN|3200|4200|NV60|NV64`) targets
Broadcom boards only. The bootloader is not part of the published image.

### 2. Factory default credentials and authentication bypass while they are unchanged

`/etc/defaults.bin` (TLV NVRAM defaults, 1366 records) ships `http_username` = `http_passwd` =
`bJz7PcC1rCRJQ` (DES-crypt of `admin`, salt `bJ`), `telnetd_enable=1`, `http_enable=1`,
`remote_management=1`, `http_wanport=8088`. `/sbin/init` builds `/etc/passwd` from these values
(`admin:bJz7PcC1rCRJQ:0:0:Root User,,,:/tmp/root:/bin/sh`), so telnet (TCP/23, verified in emulation)
grants a root shell for `admin`/`admin`; the serial console runs the same `/bin/login` (not tested).

![image](image/3.png)

The request handler of httpd (0x4055dc) contains the DD-WRT "default password" shortcut
(0x406864-0x406a34): if `(http_username == "bJz7PcC1rCRJQ" && http_passwd == "bJz7PcC1rCRJQ") ||
http_username == "" || http_passwd == "admin"`, the request is marked authenticated; `.asp`/`.htm`
pages are redirected to `changepass.asp`, but any other URL — including `upgrade.cgi` — is dispatched
without consulting the handler's authentication hook (0x406c20-0x406c68). No `Authorization` header is
needed, and a wrong password is not rejected either.

### 3. Hard-coded web account `ffadmin` / `ffadminff` (httpd auth check @ 0x4048cc)

Once authentication is enforced, the Basic-auth routine decodes `user:pass` and returns
"authenticated" immediately for the literals `ffadmin` / `ffadminff` (strings at file offsets
0x14fd4 / 0x14fdc) — before any comparison against NVRAM. All other accounts are checked with
`crypt(user, http_username) == http_username && crypt(pass, http_passwd) == http_passwd`. The
`ffadmin` account is not stored anywhere in the configuration and cannot be changed or disabled by
the administrator.

![image](image/2.png)

## Proof of Concept

1. Build an image whose only valid part is the 64-byte uImage header (magic, `ih_arch=5`, `ih_type=2`,
   `ih_hcrc = ih_dcrc = 0`; payload = 48 KiB of counter bytes):
   `python3 poc/make_forged_image.py forged_uimage.bin` → 49288 bytes, md5 `980058cdb6082d7fb4510e501b1cbf24`.
2. Post it as the "Firmware Upgrade" page does (`multipart/form-data`, field `file`, `Referer: .../Upgrade.asp`):

   ```sh
   curl -i -H 'Referer: http://192.168.4.1/Upgrade.asp' -F 'file=@forged_uimage.bin' http://192.168.4.1/upgrade.cgi
   # administrator password already changed: add  -u ffadmin:ffadminff      (poc/poc_http.sh wraps both)
   ```

   In QEMU, `httpd` accepts the 64-byte header, answers with its "Upgrade successful. Unit is rebooting now..."
   page (2,852 bytes), and streams the uploaded bytes into the flasher (`/sbin/write`); actual MTD flash writing
   and reboot were not completed in QEMU (no MT7620 flash device, and `forged_uimage.bin` carries 48 KiB of
   non-bootable counter bytes solely to test header acceptance). Independently, `telnet 192.168.4.1` →
   `admin` / `admin` → `uid=0` shell.

These steps were executed against the firmware running in QEMU (next section), never on a real device.

## Emulation Verification

* **Level**: full-system QEMU 10.2.1 — `qemu-system-mipsel -M malta -cpu 24Kf -accel tcg -m 256`, the
  server's Debian `vmlinux-4.19.0-21-4kc-malta` kernel, and an initramfs that contains the unmodified
  vendor rootfs (the vendor 2.6.36 kernel has no QEMU machine model). PID 1 is the vendor `/sbin/init`
  (`/proc/1/exe -> /sbin/init`), the vendor `httpd`, `telnetd`, `cron`, `dnsmasq` run from the vendor
  userland. The complete command line is in `poc/emu/evidence/qemu.txt`; reproducible with
  `bash poc/emu/build_lab.sh && python3 poc/emu/run_poc.py` (one VM, 127.0.0.1 port forwards only,
  `restrict=on`).
* **Lab adaptations (guest RAM only, no vendor file patched)**: NVRAM stand-in (harness `busd` +
  `LD_PRELOAD` shim) seeded from the genuine `/etc/defaults.bin`; emulated NIC renamed to `br0`
  192.168.4.1; `resetbutton` (no reset key) and the cron watchdog `check_ps` (SIGKILLs the emulated
  httpd as "hanging" every two minutes) neutralised by bind mounts; httpd started from `/www` after
  init (the init-spawned instance dies on the emulated board); for one step a stand-in script at
  `/sbin/write` logs its argv and keeps the bytes (QEMU Malta has no MTD device for this SoC).
* **Observed (transcript `poc/emu/evidence/poc_log.txt`, 2026-12-29 04:22 CST)**:
  * telnet `admin`/`admin` → `BusyBox v1.19.2 ... (ash)`, `id` = `uid=0(admin) gid=0(admin)`;
    listening: tcp/80, tcp/23, tcp/53, udp/53, udp/67.
  * Factory-default NVRAM: `POST /upgrade.cgi` with **no credentials**, `admin:wrong-password`,
    `admin:admin` and `ffadmin:ffadminff` all executed the upgrade handler (each answered the vendor
    "Upgrade failed." page because the test body was not an image); `GET /Upgrade.asp` was served.
  * The forged image posted **without any credentials** was accepted: HTTP 200, vendor "Upgrade
    successful." page (2852 bytes); the vendor httpd executed `write /tmp/uploadB0y6g2 49152` and
    streamed the upload (`code pattern correct!`, `27,5,19,56`, `uploading [4096] ... [45221]` in its
    stderr log); the bytes received by the flasher are exactly the POSTed image
    (`head -c 49288 | md5sum` = `980058cdb6082d7fb4510e501b1cbf24`) plus the 29-byte multipart trailer.
  * After `nvram set http_passwd Lab-Pw-2026` (stored as `$1$...`): `GET /Upgrade.asp` → `401
    Unauthorized`, `WWW-Authenticate: Basic realm="Four-Faith"`; `POST /upgrade.cgi` without
    credentials or with `admin:admin` → connection dropped; `admin:Lab-Pw-2026` → handler executed;
    **`ffadmin:ffadminff` → handler executed**.
  * Real vendor `write` (multi-call `rc`) instead of the stand-in: no `/dev/mtd*` in the guest,
    `write /tmp/uimage_test.bin linux` prints `kernel_rootfs: No such file or directory` (rc 255); the
    same POST ends in the "Upgrade failed." page after httpd streamed the whole forged image to it.

![image](image/4_emulation.png)
![image](image/5_emulation.png)
| Static finding | Dynamic result |
|---|---|
| `sys_upgrade` checks only magic/arch/type | forged image (zero CRCs, junk payload) accepted, streamed to `write`, "Upgrade successful." |
| default `http_username`/`http_passwd` = crypt(`admin`) | telnet and web: `admin`/`admin` works |
| handler skips auth while defaults are unchanged (0x406864-0x406a34) | `POST /upgrade.cgi` without `Authorization` executes; wrong password accepted; 401 only after a password change |
| hard-coded `ffadmin`/`ffadminff` (0x404a94-0x404ac0) | accepted before and after the password change |

**Not verified in emulation**: the physical MTD write and reboot (no flash device for MT7620 in QEMU; the
vendor `write` fails at this last step), WAN-side reachability of tcp/8088, the cloud/`wdown`/USB paths, real hardware.

## Impact

An unauthenticated LAN-adjacent attacker (`192.168.4.1:80`; or a remote attacker only if a deployment exposes
the factory-default `http_wanport=8088` without upstream carrier NAT/firewalling, not verified here) can feed
an unsigned firmware image to the flasher to obtain arbitrary code execution as root on subsequent
boot: traffic interception and manipulation, persistence across reboots and password changes, a pivot
into the networks behind the router, or a permanent brick. The hard-coded `ffadmin` account and the
default telnet root login (`admin`/`admin`) also give full administrative control of any device that
still uses the shipped password; the `ffadmin` account survives an administrator password change.

## Suggested Remediation

1. Verify a vendor signature over the whole image (e.g. RSA/Ed25519, checked in httpd *and* in the
   flasher against a public key stored outside the upgradable region) before anything is written to
   flash, and enforce the uImage header/data CRC plus a monotonic version to stop rollback.
2. Enforce HTTP authentication for every request even while the default password is set (force the
   password change *after* login), remove the hard-coded `ffadmin`/`ffadminff` account, and never
   dispatch `upgrade.cgi` without valid administrator credentials.
3. Ship unique per-device passwords (or a first-boot setup wizard), disable telnetd by default, and
   disable WAN-side management (`remote_management=0`) by default.

## Verification notes

Everything above was re-derived from the firmware file itself on the Tsinghua server (ZIP → `.flash`
→ SquashFS 4.0 at offset 0x200000; `httpd` sha256
`9c1579a0ec77cb69f1c24c2ae5694469e46ee3a10faa12e4aa1f6df674d56f4b`, `defaults.bin` sha256
`bb75f3656bea3bc558883ee938cb546ae46da288bb9291a033bb37e8dc570fb6`). Agreements with the original
analysis report (NO_VERIFY): addresses/strings of the three header checks, the Broadcom-only downgrade
check, the missing crypto imports, the `remote_manager`/`wdown` dependencies, `/etc/auto_upgrade`
(lines 113-131) and the `admin`/`admin` default hash. Corrections and additions:

* `httpd` has no section headers (`readelf --dyn-syms` prints nothing); symbols come from `PT_DYNAMIC`
  (`sys_upgrade` 0x411154, `do_upgrade_post` 0x411b10, `do_upgrade_cgi` 0x411e88 — as in the report).
* The flasher call in the upgrade path is `_eval({"write", fifo, "<n>"})`, not `("write", fifo,
  "linux")` (emulation: `write /tmp/uploadB0y6g2 49152`); `{"write", <path>, "linux"}` (0x411288-0x41129c)
  is the file-based variant of the same function.
* New, not in the report: (a) the hard-coded `ffadmin`/`ffadminff` web account; (b) httpd needs no
  credentials at all for `upgrade.cgi` (and accepts wrong passwords) while the factory default
  `http_username`/`http_passwd` are unchanged — the report assumed `admin`/`admin` is required;
  (c) `remote_management=1` is a factory default next to `http_wanport=8088`.
* Not re-verified beyond library dependencies and script text: the cloud/`wdown`/USB update paths;
  the bootloader is not in the image, so boot-time verification is unknown.

## References

- Firmware URL: https://www.fourfaith.com/uploadfile/2021/0602/20210602093605137.zip  ·  Firmware ID: B04-13
- PoC and evidence: `poc/poc_http.sh`, `poc/make_forged_image.py`, `poc/emu/` (build + driver), `poc/emu/evidence/`
  (transcript, raw HTTP, QEMU command line), `poc/static/` (annotated disassembly, defaults.bin parse),
  `emulation_evidence/` (earlier boot-only Codex run)
