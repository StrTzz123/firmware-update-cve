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
are `admin` / `airlive`.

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

## Emulation Verification
Tools: QEMU 10.2.1, Debian `vmlinux-4.19.0-21-4kc-malta`, unmodified vendor binaries. Raw records: `emulation_evidence/`
(Codex base record) and `emulation_evidence/report_run_2026-12-29/`.

**Level 2 — qemu-user.** `bash poc/run_qemu_user.sh <rootfs> <out> <out>/forged.bin forged` runs the unmodified
`web/cgi-bin/fmupload.cgi` under `qemu-mipsel -L /` in a bubblewrap jail whose `/` is the vendor rootfs (CGI environment and
multipart body on stdin, `/etc/version` from `ro/etc/version`).

![image](image/4_emulation.png)

**Level 1 — full system.** `cd <lab> && B06_RESULTS=<lab>/out/fs python3 poc/fs_run.py poc/build.py poc/fs/start poc/fs/observe <bodies> <out>`
builds the initramfs from the restored vendor tree (Codex recipe), boots `qemu-system-mipsel -M malta -cpu 24Kf -m 256` and drives the
vendor stack through the forwarded port: vendor BusyBox init -> `rcS` (easyedx) -> `lighttpd -f /etc/lighttpd/lighttpd.conf`, ready after 16 s.

![image](image/5_emulation.png)

| Claim | Static | Dynamic |
|---|---|---|
| Gate = `CSYS` + `RN77` + 16-bit sum == 0, no signature | confirmed (disassembly, strings) | confirmed: tampered -> `Status=33`, forged -> `upgrading.html` (qemu-user and in-guest on the 4.19 MIPS kernel) |
| Accepted image enters the flash stage | 0x402B74-0x402E20 | confirmed up to `find_mtd_by_name`: traced `sleep(5)`, `execve("/bin/sh","-c","prepare_upgrade")`, `open("/proc/mtd")` (qemu-user `-strace`); child SIGSEGV at `ra=0x40103c` in `find_mtd_by_name` in the guest (`dmesg`) |
| Unauthenticated request does not reach the CGI | `auth.conf` | confirmed: `GET /` -> 401 `Basic realm="Airlive"`; unauthenticated `POST /goform/formUpload` (5.4 MB) -> 401 |
| Factory default `admin`/`airlive` logs in | `def_nvram.bin`, `L0230LANServices.so` | **not verified**: the emulated device has no flash/NVRAM, the runtime user file is recreated empty at boot (1 byte) and lighttpd logs `get_password failed` for both default pairs |

**Not exercised.** The HTTP upload with valid credentials, the MTD write, the reboot and the boot of the forged image (no flash in
emulation; the bootloader is not part of the image and may or may not check the uImage CRCs, which are key-less anyway).

## Verification notes
- Re-verified from the firmware itself: zip hash, inner image hash, `CSYS` header fields, `sum16 == 0` for the vendor image, the
  rootfs files quoted above (line numbers as cited), and the full `main`/`checksum16`/`find_mtd_by_name`/`ParseHttpRequest`
  disassembly (`emulation_evidence/report_run_2026-12-29/static/fmupload_main.asm.txt`). All call addresses of the analysis report
  (0x4029AC, 0x402A0C, 0x402A4C, 0x402A70-0x402A94, 0x402C04, 0x402C2C, 0x402DC8, 0x402E18) hold.
- **Correction 1 (default password).** The analysis report and the queue entry state `admin:admin`. That is only the shipped
  template `ro/etc/lighttpd/conf.d/.lighttpdpwd`; the file is regenerated at boot from `Device.System.Password.{Name,Password}`,
  whose factory defaults (`ro/etc/def_nvram.bin`, `EDMX` blob) are `admin` / `airlive`. The default login was not
  confirmable in emulation (see table).
- **Correction 2.** `0x40260C` loads `getenv` for `REQUEST_URI`, not for `HTTP_CONTENT_LENGTH`; the latter is read inside
  `ParseHttpRequest` @0x401C58.
- Side observations, not part of this finding: `find_mtd_by_name` passes the unchecked `fopen("/proc/mtd")` result to `fgets`
  (NULL dereference at 0x48 when the file is absent); the CSYS length field is not bounded by the number of bytes read, so an
  oversized value makes `checksum16`/`write()` read past the upload buffer (no extra privilege for an attacker who already
  uploads).
- qemu-user does not emulate the MIPS unaligned-access fix-up that the vendor uClibc `memcmp()` relies on; the qemu-user bodies
  therefore place the image at offset 133 instead of 132 (one character longer file name). The in-guest replay uses the plain body.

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

## References
- Firmware URL: https://www.airlive.com/data/download/file/1513568699044119230.zip
- Firmware ID: B06-22
- PoC and tooling: `poc/README.md`; emulation records: `emulation_evidence/README_run.md`, `emulation_evidence/report_run_2026-12-29/`
