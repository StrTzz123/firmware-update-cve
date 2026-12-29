# Sumavision IPQAM3 QT242 — Unauthenticated, unsigned firmware update service (TCP 1023) and hard-coded FTP credentials

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-306 (Missing Authentication for Critical Function); CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (attacker able to reach the card's control-network IP) |
| Affected firmware | `QT242_V4.2.3.zip` (IPQAM3 QT242 card, V4.2.3, VxWorks 5.5.1) |
| SHA-256 | zip `2f174977c5420b4f2a7c5792f8976fc273e5f841c5d2155c0824a9b1e45c4835`; `vxWorks_romCompress.bin` `c8e8671482d968a8147bace5664c659a3eff75e5bd82d81515dd31de9cacb002` |
| Vendor | Sumavision |
| Firmware ID | B04-20 |
| Report date | 2026-12-29 |

## CVE Submission Summary
The Sumavision IPQAM3 QT242 VxWorks firmware exposes an unauthenticated firmware-update service on TCP 1023 whose sole check is a public fixed token and file size, then writes received bytes directly into kernel or bootloader flash without any checksum or cryptographic signature. The firmware also runs a VxWorks FTP server accepting the hard-coded default account `target`/`target`. Full-system emulation confirmed unauthenticated acceptance of a 64-byte marker and its verbatim write into the emulated NOR kernel region.
- **Affected Product & Firmware:** Sumavision IPQAM3 QT242 card, firmware `QT242_V4.2.3.zip` (V4.2.3, VxWorks 5.5.1).
- **Vulnerability Type & CWE:** CWE-347 (primary, Improper Verification of Cryptographic Signature), CWE-306 (Missing Authentication), CWE-798 (Hard-coded Credentials); CVSS 3.1: 9.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** Update handler at `0x2018f0f8` (task `tUpdata`, TCP 1023), `creatNetDrv` at `0x201977ec`, and VxWorks `ftpd` (hard-coded `target`/`target`).
- **Attack Vector & Preconditions:** Remote unauthenticated network access to the card's control-network IP on TCP 1023 (or FTP on TCP 21 with `target`/`target`); no user interaction or per-device secret required.
- **Confirmed Impact:** Arbitrary unverified kernel/bootloader flash overwrite and device reset (persistent compromise or bricking), plus default-credential FTP access; emulated NOR write and reboot sequence confirmed.

## Summary
The VxWorks kernel shipped in the QT242 V4.2.3 upgrade package runs a firmware-update server on TCP 1023 (task `tUpdata`) that accepts an image from any host able to reach the card's control-network IP. Its only validation is an `sscanf()` of the first line against a fixed format string containing the public token `IPQAM3.0` (typed on the command line of the vendor's own `onlineupdata.bat`) plus a size limit; the bytes that follow are erased into and written to the NOR flash kernel region at `0x10020000` (or the bootloader region `0x10000000` with the `IPQAM3.0_loader` token) and the card resets, with no checksum, digest or signature at any step. The same image runs the VxWorks FTP server with the hard-coded default account `target`/`target` (also printed in the vendor manual), which is the installation path for the application, FPGA bitstream and card-kernel files. The complete chain was reproduced in full-system QEMU: a 64-byte marker sent to the emulated card was found verbatim at flash `0x10020000` afterwards.

## Vulnerability Details

**Firmware layout.** The zip (stored, no encryption) contains `vxworks file/vxWorks_romCompress.bin` and `ftp file/QT242/vxWorks_romCompress.bin` (identical, 521,032 bytes), the card application `IPQAM_QT242.out.gz`, FPGA data, the PC tools `onlineupdate.exe` / `updata.exe` and the upgrade manual. The ROM is a zlib stream at file offset `0x3045` that inflates to a 1,104,104-byte VxWorks 5.5.1 image loaded at `0x20181000` (banner: `CPU: AT91SAM9G20 (ARM926EJS)`, `BSP version: 1.2/0`, built Jan 19 2016). It is the kernel of the QT242 card: at boot it mounts `/tffs0`, reads `/mHostRoot/boot.cfg` (`cardType=QT242`, `entryFunc=CardApp`, `mcuFileName=IPQAM_QT242.out.gz`, `kernelFile=/QT242/vxWorks_romCompress.bin`) and loads the application from it.

**1. TCP 1023 update service — no authentication, no integrity check.** Function at `0x2018f0f8`: `socket(2,1,6)`, `bind()` to `0.0.0.0:1023` (`sin_port = 0x03ff`), `listen(1)`, then an endless `accept()` loop. The first `recv()` (up to 0xE0000 bytes into `0x2029a6f0`) is NUL-terminated and parsed with `sscanf(buf, "Updata dm642 rom, device : IPQAM3.0, filesize = %d.", &size)` at `0x2018f1b8` (format string at `0x2025a1a7`, image offset `0xd91a7`). The image is accepted when `0 < size <= 0xE0000`; otherwise the same test is made with the token `IPQAM3.0_loader` and `0 < size <= 0x3000`. Anything else gets `File size error!:<size>` (e.g. `File size error!:0` when the token does not match) and the socket is closed; after a 1 s pause the service accepts the next connection.

![image](image/1.png)

After replying `Start receive data!` the service reads exactly `size` raw bytes (`0x2018f274`–`0x2018f2d8`, over the same buffer starting at offset 0), sends `Receive complete!`, `Start updata!`, `Start Erase flash!`, erases 7 sectors of 128 KiB at `0x10020000 + i<<17` (`0x2018f35c`–`0x2018f3e0`; one sector at `0x10000000` for the `_loader` variant) and writes the received buffer half-word by half-word to the same addresses (`0x2018f494`–`0x2018f548`). It then sends `Updata done!` / `Now Rebooting...`, waits 200 ticks and calls the non-returning reset routine at `0x2018caac` (flash write failures report `Write to Flash error at %d`). Because the receive loop starts at buffer offset 0, only the raw payload following `Start receive data!` is flashed, not the header line. No CRC, hash or signature is computed over the image, and the kernel image contains no string or symbol for RSA / X.509 / SHA / MD5 / signature verification. Despite the legacy `dm642` label in the protocol string, this handler is ARM code of the QT242 card kernel.

![image](image/2.png)

**2. The token is public.** The token is the 4th argument of `onlineupdate` in the shipped batch file and a plain format string in `onlineupdate.exe` (`Usage: romupdata [romfile] [dest_ip] [dest_port] [device_info]`), which itself sends the raw file without any checksum.

![image](image/3.png)

**3. FTP server with hard-coded default credentials.** The kernel also runs the VxWorks `ftpd` (banner `VxWorks FTP server (VxWorks V5.5.1) ready.`, task `tFtpdTask`). Its client side, `creatNetDrv` at `0x201977ec`, logs in to the main board's file system as `iam("target", "target")` to mount `/mHostRoot`, and the manual gives the same account (`target`/`target`, port 21) for FileZilla uploads to `/tffs0/`. The files placed there are executed or configured at boot without any binding: the application module, the card kernel `bin` under `cardFile/kernel/QTxxx/` (Web "Update" button flashes it) and the FPGA data, for which the application only compares the gzip-decompressed size (`uncompress %s data size(%u) != file record size (%u)`, `../../app/fpga/fpgaInit.c`, `IPQAM_QT242.out` offset `0x253d1a`). The `target`/`target` literals in `creatNetDrv` belong to the card's FTP client, while emulation confirms the card's FTP server accepts the same account. The RSA/AES code present in the application is used for channel licensing, not for firmware update verification.

**4. Second unauthenticated command service, TCP 6320 (static only).** Function at `0x2018f748` binds port 6320 (`sin_port = 0x18b0`) and takes the first 4 bytes of a `recv()` as the command word: 0 → `0x2018f5a4` opens a file whose name is built from two run-time buffers (`0x2025c628`, `0x2025c730`), erases `0x10020000` × 7, writes the file content and resets; 1 → writes 0x94-byte records. There is no authentication either.

## Proof of Concept
`poc/tcp1023_poc.py` (Python 3, standard library) speaks the vendor protocol; by default it only sends the header and stops before any payload, `--execute` really writes the 64 bytes:

```sh
python3 poc/tcp1023_poc.py <card-ip>            # probe only: 'File size error!:0' for a wrong token, 'Start receive data!' for IPQAM3.0
python3 poc/tcp1023_poc.py <card-ip> 1023 --execute
```

1. Send `Updata dm642 rom, device : IPQAM3.0, filesize = 64.` to TCP 1023 → `Start receive data!`.
2. Send 64 arbitrary bytes → `Receive complete!` … `Start Erase flash!` … `Updata done!` / `Now Rebooting...`; the bytes are now the content of the kernel flash region.

With the token `IPQAM3.0_loader` the same steps replace the bootloader (≤ 0x3000 bytes at `0x10000000`). No account, key or per-device secret is needed.

## Impact
An attacker who can reach the control-network address of a QT242 card needs no credential to replace its kernel or bootloader with arbitrary code: full and persistent control of the QAM modulator card (which itself runs FTP, telnet, Web and SNMP services and talks to the main board with the `target` account), and a foothold into the headend control network. Sending a short or invalid image instead erases the kernel region and bricks the card (loss of the broadcast channels it carries). With the FTP default account the application, FPGA and card-kernel files that the cards load at boot can be replaced as well. The manual describes the same online procedure for the main board (its package is not included).

## Suggested Remediation
1. Verify a vendor signature (e.g. RSA/ECDSA over a SHA-256 of the image, with the public key in the bootloader) in the TCP 1023 handler *before* the first `send()` of `Start updata!`, and have the bootloader refuse unsigned kernel/loader images; drop the fixed `IPQAM3.0` token.
2. Require authentication for the update and the 6320 service (per-device credential or challenge-response), bind them to a dedicated maintenance interface or enable them only from a physical "upgrade" switch.
3. Remove the `target`/`target` default account from `ftpd` and `creatNetDrv` (unique per-device or installer-configured credentials), and authenticate the files taken from `/tffs0` before they are loaded or flashed.

## Emulation Verification
- **Level & setup:** Full-system QEMU 10.2.1 (`armel`, ARM926EJS) booting the unmodified `vxWorks_romCompress.bin` loaded at `0x20000000` via `qemu-system-arm -M none -cpu arm926 -m 4G -accel tcg,thread=single -plugin at91.so`, with an AT91 AIC/timer/USART0 model, a volatile 64 MiB NOR flash model, MACB DMA and `-netdev user,restrict=on` host port forwarding to `127.0.0.1`. The guest formatted `/tffs0` and populated the package files from the upgrade archive (`prep.sh`).
- **Commands** (documented in `poc/README.md`): `bash prep.sh` (≈3 min), followed by `bash out/qt242/poc.sh poc` (≈3.5 min), which boots the card and exercises HTTP `GET /`, FTP login, a TCP 6320 probe and the TCP 1023 PoC over loopback; a third independent boot ran `poc/tcp1023_poc.py` directly.
- **Observed across three independent boots:**
  - Guest `inetstatShow` on the serial console: TCP LISTEN on 21, 23, 80, 111, 554, 1023, 6069 and 6320 (`0.0.0.0`); tasks `tUpdata`, `tFtpdTask` and `WebServer` present. HTTP `GET /` answered `302` (`Server: Sumavision-Webs`).
  - FTP authentication: `USER root` / `PASS root` → `530 Login failed.`; `USER target` / `PASS target` → `230 User logged in` (3 of 3 boots).
  - TCP 1023 token check: header with token `IPQAM9.9` → `File size error!:0` and connection close; header `Updata dm642 rom, device : IPQAM3.0, filesize = 64.` → `Start receive data!`.
  - Unverified flash write and reboot sequence: sending 64 marker bytes (`QT242-PoC-2026 ...`) produced `Receive complete!` → `Start updata!` → `Start Erase flash!` → `Updata done!` → `Now Rebooting...`. Emulated NOR at `0x10020000` changed from all `ff` to exactly the 64 sent bytes, with 7 sector erases and 32 more half-word programs than the PoC-free baseline (`prog=6062` vs `6030`).
  - Direct PoC script run: probe-only mode elicited `File size error!:0` / `Start receive data!` and left the service answering 1.5 s later; `--execute` completed the same write chain with exit code 0 and the marker bytes present at `0x10020000`.
  - QEMU `in_asm` trace recorded the handler basic blocks `0x2018f0f8`, `0x2018f1d4`, `0x2018f270`, `0x2018f35c`, `0x2018f4a8` and `0x2018f57c` (absent in the PoC-free baseline), confirming execution of the exact handler code.

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Verified behavior | Static evidence | Emulation result |
|---|---|---|
| TCP 1023 service reachable without credentials | `0x2018f0f8` accept loop, no authentication code | Connection accepted and header parsed |
| Only check is public token + size bound | `sscanf()` at `0x2018f1b8` | Wrong token rejected (`File size error!:0`); `IPQAM3.0` accepted |
| Received bytes written to flash unverified | Erase / write loops `0x2018f35c`, `0x2018f494` | Marker bytes at `0x10020000`; 7 sectors erased |
| Device resets after the write | `0x2018f574`–`0x2018f57c`, reset routine `0x2018caac` | Reply `Now Rebooting...` observed after `Updata done!` |
| FTP default account `target`/`target` | Manual, `creatNetDrv` literals | Login confirmed (`230 User logged in` on 3 of 3 boots) |
| Card boots and loads application from `/tffs0` | `boot.cfg` keys | Guest booted and loaded the staged application from `/tffs0` |

## References
- Firmware URL: https://data.nag.wiki/Sumavision/Software/IPQAM3/v4.2.3/QT242_V4.2.3.zip
- Firmware ID: B04-20
- Vendor manual in the package: `IPQAM3.0_Upgrade_Manual.docx` (Chinese vendor manual in package) (V1.1, 2014-08-28), sections on sub-card VxWorks and filesystem upgrade (token / port 1023, FTP `target`/`target`, `/tffs0/`)
