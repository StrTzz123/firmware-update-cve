# AirLive AC-1200R — Firmware update without signature verification: `fmupload.cgi` accepts any image carrying the `CSYS`/`RN77` header and a zero 16-bit additive checksum

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-353 (Missing Integrity Check) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (LAN attacker holding the web admin password); 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` where the factory default `admin`/`airlive` is still in use or the password was captured from the plaintext HTTP session (9.8 with remote management enabled) |
| Affected firmware | `1513568699044119230.zip` containing `Airlive_AC1200R_1.17_upg.bin` (FW 1.17, BUILD 20160721160031) |
| SHA-256 | zip `91f5e5a083c91cb87f182d9d89a5ae015aae278f44fd654578bcd31b56dc3576`; inner `.bin` `27e5c6445ca7d9d1ee4eccb6179cbf0bb311fc7b1b9838bb4789c8813724b590` |
| Vendor | AirLive |
| Firmware ID | B06-22 |
| Report date | 2026-12-29 |

## CVE Submission Summary
The AirLive AC-1200R firmware updater performs no cryptographic signature verification: `fmupload.cgi` accepts any upload containing the `CSYS` magic, product ID `RN77`, and a zero 16-bit additive checksum, then writes it to the `Uimage` flash partition and triggers a reboot. Testing with the unmodified vendor CGI confirmed that a modified image with a re-computed checksum is accepted identically to the genuine vendor image.
- **Affected Product & Firmware**: AirLive AC-1200R (MT7620N), FW 1.17 (`Airlive_AC1200R_1.17_upg.bin`, BUILD 20160721160031) in `1513568699044119230.zip`.
- **Vulnerability Type & CWE**: CWE-347 (Improper Verification of Cryptographic Signature), CWE-353 (Missing Integrity Check); aggravated by CWE-319 (HTTP Basic over plaintext HTTP) and CWE-1391 (factory default password `admin`/`airlive`).
- **Vulnerable Component / Function**: `web/cgi-bin/fmupload.cgi` (`main` @0x4025C8, `checksum16` @0x402530), aliased to `/goform/formUpload` and `/firmware.cgi`.
- **Attack Vector & Preconditions**: Adjacent-network (LAN) HTTP multipart upload to TCP 80 with web admin credentials (factory default `admin`/`airlive` or password sniffed over plaintext HTTP Basic); CVSS 3.1: 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`.
- **Confirmed Impact**: Installation of arbitrary, modified, or downgraded firmware into `Uimage`, yielding persistent full device compromise (or a brick) after the updater-triggered reboot.

## Summary
The only firmware upgrade path of the AirLive AC-1200R (MT7620N, MIPS32 LE, uClibc) is the CGI `web/cgi-bin/fmupload.cgi`,
reached through lighttpd on TCP 80 behind HTTP Basic authentication. The CGI never verifies a signature or MAC: it searches the
upload for the string `CSYS`, compares the product id `RN77`, and requires that the sum of the 16-bit little-endian halfwords of
the image be zero. Any image that satisfies these three key-less conditions is written verbatim to the MTD partition named
`Uimage` and init is signalled to reboot. An attacker who can reach the upgrade page (factory default `admin`/`airlive`,
credentials sent in clear text with every request) therefore installs arbitrary firmware, including downgrades and replays.
Emulation confirmed that a modified image with a re-computed checksum is accepted exactly like the vendor image.

## Vulnerability Details
**Image format.** `Airlive_AC1200R_1.17_upg.bin` = 20-byte `CSYS` header (`CSYS` @0x00, product `RN77` @0x0C, LE32 length
@0x10 = file size - 20 = 0x00525FEE) followed by the body: 64-byte uImage header + LZMA kernel (0x14), SquashFS 4.0 (0x110000),
2 pad bytes. The vendor image has `sum16(body) == 0`.

**Entry point.** `ro/etc/lighttpd/lighttpd.conf:26` and `:33` alias `/goform/formUpload` and `/firmware.cgi` to
`/web/cgi-bin/fmupload.cgi`; `web/html/tlupgrade.html:50-56,89-92` posts the multipart field `fileToUpload` there.
Every URL is protected by `mod_auth` (HTTP Basic, plain user file, `ro/etc/lighttpd/conf.d/auth.conf:10-11,18-28`) over
unencrypted HTTP (`lighttpd.conf:104`).

![image](image/3.png)

**Gate in `fmupload.cgi`** (ELF32 MIPS-II LE, stripped; `main` @0x4025C8):
1. `ParseHttpRequest` @0x402738 reads `atoi(getenv("HTTP_CONTENT_LENGTH"))`; `buf = malloc(len)` @0x402780,
   `n = fread(buf, 1, len, stdin)` @0x4027C4.
2. `/etc/version` @0x4027F4 supplies the expected magic (`FW_HEADER CSYS`) and product (`WEB_HEADER RN77`); the hard-coded
   defaults @0x40293C/0x402964 are the same two strings.
3. `found = strnstr(buf, "CSYS", n - 4)` @0x4029B4 (NULL -> error path 0x402E34); `len = *(u32 *)(found + 0x10)` @0x4029F0.
4. `memcmp(found, "CSYS", 4)` @0x402A14 and `memcmp(found + 0xC, "RN77", 4)` @0x402A54.
5. `checksum16(found + 0x14, len)` @0x402A94 must return 1, i.e. `(sum of LE16 halfwords) & 0xFFFF == 0` (@0x402530-0x4025C4).

![image](image/1.png)

There is no RSA/ECDSA/HMAC anywhere in the chain: the rootfs ships no shared crypto library, and `fmupload.cgi` is the only file
referencing `Uimage` or `prepare_upgrade`. The uImage CRCs are not checked either.

**Flash stage (forked child).** After a pass the CGI answers `document.location.replace("../upgrading.html")` (@0x402B38) and the
child runs `system("prepare_upgrade")` @0x402C0C (no such binary in the rootfs), `find_mtd_by_name("Uimage")` @0x402C34,
`open("/dev/<mtd>", O_RDWR)` @0x402CA0, `ioctl(MEMUNLOCK)` @0x402D40, `write(fd, found, len + 0x14)` @0x402DD0 and
`kill(1, SIGTERM)` @0x402E20. Failures of step 3-5 answer `../uploadError.html?Status=33` (@0x402EC0).

![image](image/2.png)

**Factory default login.** `ro/etc/lighttpd/conf.d/.lighttpdpwd` (`admin:admin`) is a template: at boot the vendor config daemon
(`lib/dll/L0230LANServices.so`, same code in `web/cgi-bin/index.cgi` `save_pass`) rewrites the file as
`<Device.System.Password.Name>:<Device.System.Password.Password>` from NVRAM, whose factory defaults in `ro/etc/def_nvram.bin`
(`EDMX` blob) are `admin` / `airlive`.

**Additional parser notes.** Inside `ParseHttpRequest` (@0x401BE4), `HTTP_CONTENT_LENGTH` is loaded via `getenv` (`lw t9` @0x401C58;
the `getenv` load at 0x40260C is for `REQUEST_URI`). Two further code-quality observations in the same binary do not change the
signature-bypass finding: `find_mtd_by_name` (@0x400FB4) passes an unchecked `fopen("/proc/mtd")` result to `fgets` (NULL dereference
at 0x48 when absent), and the CSYS length field `len` is not bounded by the number of bytes actually read from stdin (so an oversized
value causes `checksum16`/`write()` to read past the upload buffer, conferring no extra privilege on an attacker who can already upload).

## Proof of Concept
`poc/forge.py <Airlive_AC1200R_1.17_upg.bin> <dir>` builds three images and the multipart bodies (`poc/README.md`):

| file | change vs vendor image | `sum16(body)` |
|---|---|---|
| `vendor.bin` | none (sha256 `27e5c644...`) | 0x0000 |
| `tampered.bin` | byte 0x8001 (LZMA kernel stream) 0x24 -> 0xDB (sha256 `28d8efc2...`) | 0xB700 |
| `forged.bin` | same byte + pad byte 0x526001 0x29 -> 0x72 (sha256 `dacf963a...`) | 0x0000 |

1. Log in to the device (`http://<device>/`) as `admin` (factory password `airlive`).
2. Upload: `curl -u admin:<password> -H 'Content-Type: multipart/form-data; boundary=----PoCboundary' --data-binary @forged.bin.body http://<device>/goform/formUpload`
3. `tampered.bin.body` is answered with `document.location.replace("../uploadError.html?Status=33")`; `forged.bin.body` is
   answered with `document.location.replace("../upgrading.html")`, the image is written to the `Uimage` partition and the
   device reboots into it. A rebuilt, bootable image with the same header and a zero checksum behaves identically.

## Impact
An attacker on the LAN side (default credentials, a sniffed password, or any admin session) flashes arbitrary firmware and obtains
persistent, full control of the router after the reboot it triggers itself: traffic interception and tampering for all clients,
DNS hijacking, a launch pad into the network behind it, or a brick. Old vendor images are accepted as well (no anti-rollback), so
patched devices can be downgraded.

## Suggested Remediation
1. Sign firmware images (e.g. RSA-2048/ECDSA P-256 or Ed25519 over the SHA-256 of the body) with a vendor key that is stored in
   the bootloader, and verify the signature in `fmupload.cgi` before `write()` and again in the bootloader before booting.
2. Replace the 16-bit additive checksum by the signed digest and add a minimum-version / anti-rollback counter to the header.
3. Enforce HTTPS for the management interface, replace HTTP Basic by a session-based login, require a password change at first
   login and never ship a common factory password.

## Emulation Verification
Tools: QEMU 10.2.1, Debian `vmlinux-4.19.0-21-4kc-malta`, unmodified vendor binaries. Raw records: `emulation_evidence/`
and `emulation_evidence/report_run_2026-12-29/`.

**User-mode emulation (`qemu-mipsel`).** `bash poc/run_qemu_user.sh <rootfs> <out> <out>/forged.bin forged` runs the unmodified
`web/cgi-bin/fmupload.cgi` under `qemu-mipsel -L /` in a bubblewrap jail whose `/` is the vendor rootfs (CGI environment and
multipart body on stdin, `/etc/version` from `ro/etc/version`). Because the vendor uClibc `memcmp()` relies on MIPS unaligned-access
fix-ups, the qemu-user multipart bodies place the image at body offset 133 (one character longer filename) rather than 132.

![image](image/4_emulation.png)

**Full-system emulation (`qemu-system-mipsel`).** `cd <lab> && B06_RESULTS=<lab>/out/fs python3 poc/fs_run.py poc/build.py poc/fs/start poc/fs/observe <bodies> <out>`
builds the initramfs from the restored vendor tree, boots `qemu-system-mipsel -M malta -cpu 24Kf -m 256` and drives the
vendor stack through the forwarded port: vendor BusyBox init -> `rcS` (easyedx) -> `lighttpd -f /etc/lighttpd/lighttpd.conf`, ready after 16 s.
In-guest replay (`poc/fs/observe` delivering the CGI environment and body on stdin) runs the unmodified CGI on the MIPS kernel using the
standard image offset 132.

![image](image/5_emulation.png)

| Behavior verified | Static basis | Observed runtime result |
|---|---|---|
| Gate = `CSYS` + `RN77` + 16-bit sum == 0, no signature | disassembly, strings | `vendor.bin` and `forged.bin` (modified kernel byte + re-computed checksum, `sum16 == 0`) both return `document.location.replace("../upgrading.html")` with exit 0; `tampered.bin` (kernel byte modified, `sum16 == 0xB700`) returns `document.location.replace("../uploadError.html?Status=33")` with exit 0 — identical under qemu-user and in-guest |
| Accepted image enters the flash stage | 0x402B74-0x402E20 | qemu-user `-strace` traces the forked child closing fds 0/1/2, `nanosleep(5 s)`, `execve("/bin/sh", {"sh", "-c", "prepare_upgrade"})` and `open("/proc/mtd")` toward `find_mtd_by_name` |
| Authentication barrier in front of the CGI | `auth.conf` | `GET /` returns `401 Unauthorized` with `WWW-Authenticate: Basic realm="Airlive"`; unauthenticated `POST /goform/formUpload` (5,398,683-byte body) is rejected with `401` before reaching the CGI |

## References
- Firmware URL: https://www.airlive.com/data/download/file/1513568699044119230.zip
- Firmware ID: B06-22
- PoC and tooling: `poc/README.md`; emulation records: `emulation_evidence/README_run.md`, `emulation_evidence/report_run_2026-12-29/`
