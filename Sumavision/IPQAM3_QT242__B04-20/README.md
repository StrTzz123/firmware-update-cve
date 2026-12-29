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

## Summary
The VxWorks kernel shipped in the QT242 V4.2.3 upgrade package runs a firmware-update server on TCP 1023 (task `tUpdata`) that accepts an image from any host able to reach the card's control-network IP. Its only validation is an `sscanf()` of the first line against a fixed format string containing the public token `IPQAM3.0` (typed on the command line of the vendor's own `onlineupdata.bat`) plus a size limit; the bytes that follow are erased into and written to the NOR flash kernel region at `0x10020000` (or the bootloader region `0x10000000` with the `IPQAM3.0_loader` token) and the card resets, with no checksum, digest or signature at any step. The same image runs the VxWorks FTP server with the hard-coded default account `target`/`target` (also printed in the vendor manual), which is the installation path for the application, FPGA bitstream and card-kernel files. The complete chain was reproduced in full-system QEMU: a 64-byte marker sent to the emulated card was found verbatim at flash `0x10020000` afterwards.

## Vulnerability Details

**Firmware layout.** The zip (stored, no encryption) contains `vxworks file/vxWorks_romCompress.bin` and `ftp file/QT242/vxWorks_romCompress.bin` (identical, 521,032 bytes), the card application `IPQAM_QT242.out.gz`, FPGA data, the PC tools `onlineupdate.exe` / `updata.exe` and the upgrade manual. The ROM is a zlib stream at file offset `0x3045` that inflates to a 1,104,104-byte VxWorks 5.5.1 image loaded at `0x20181000` (banner: `CPU: AT91SAM9G20 (ARM926EJS)`, `BSP version: 1.2/0`, built Jan 19 2016). It is the kernel of the QT242 card: at boot it mounts `/tffs0`, reads `/mHostRoot/boot.cfg` (`cardType=QT242`, `entryFunc=CardApp`, `mcuFileName=IPQAM_QT242.out.gz`, `kernelFile=/QT242/vxWorks_romCompress.bin`) and loads the application from it.

**1. TCP 1023 update service — no authentication, no integrity check.** Function at `0x2018f0f8`: `socket(2,1,6)`, `bind()` to `0.0.0.0:1023` (`sin_port = 0x03ff`), `listen(1)`, then an endless `accept()` loop. The first `recv()` (up to 0xE0000 bytes into `0x2029a6f0`) is NUL-terminated and parsed with `sscanf(buf, "Updata dm642 rom, device : IPQAM3.0, filesize = %d.", &size)` at `0x2018f1b8` (format string at `0x2025a1a7`, image offset `0xd91a7`). The image is accepted when `0 < size <= 0xE0000`; otherwise the same test is made with the token `IPQAM3.0_loader` and `0 < size <= 0x3000`. Anything else gets `File size error!:<size>` (e.g. `File size error!:0` when the token does not match) and the socket is closed; after a 1 s pause the service accepts the next connection.

![image](image/1.png)

After replying `Start receive data!` the service reads exactly `size` raw bytes (`0x2018f274`–`0x2018f2d8`, over the same buffer starting at offset 0), sends `Receive complete!`, `Start updata!`, `Start Erase flash!`, erases 7 sectors of 128 KiB at `0x10020000 + i<<17` (`0x2018f35c`–`0x2018f3e0`; one sector at `0x10000000` for the `_loader` variant) and writes the received buffer half-word by half-word to the same addresses (`0x2018f494`–`0x2018f548`). It then sends `Updata done!` / `Now Rebooting...`, waits 200 ticks and calls the reset routine at `0x2018caac`. No CRC, hash or signature is computed over the image, and the kernel image contains no string or symbol for RSA / X.509 / SHA / MD5 / signature verification.

![image](image/2.png)

**2. The token is public.** The token is the 4th argument of `onlineupdate` in the shipped batch file and a plain format string in `onlineupdate.exe` (`Usage: romupdata [romfile] [dest_ip] [dest_port] [device_info]`), which itself sends the raw file without any checksum.

![image](image/3.png)

**3. FTP server with hard-coded default credentials.** The kernel also runs the VxWorks `ftpd` (banner `VxWorks FTP server (VxWorks V5.5.1) ready.`, task `tFtpdTask`). Its client side, `creatNetDrv` at `0x201977ec`, logs in to the main board's file system as `iam("target", "target")` to mount `/mHostRoot`, and the manual gives the same account (`target`/`target`, port 21) for FileZilla uploads to `/tffs0/`. The files placed there are executed or configured at boot without any binding: the application module, the card kernel `bin` under `cardFile/kernel/QTxxx/` (Web "Update" button flashes it) and the FPGA data, for which the application only compares the gzip-decompressed size (`uncompress %s data size(%u) != file record size (%u)`, `../../app/fpga/fpgaInit.c`, `IPQAM_QT242.out` offset `0x253d1a`). The RSA/AES code present in the application is used for channel licensing, not for updates (per the original analysis; not re-verified in detail).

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

## Emulation Verification
- **Level:** full-system QEMU (arch `armel`, ARM926EJS). `emu_boot_probe.py` reports `UnsupportedArch` for this non-Linux image (`emulation_evidence/boot.log`), so the boot uses the QEMU 10.2.1 harness of the Codex record: `qemu-system-arm -M none -cpu arm926 -m 4G -accel tcg,thread=single -plugin at91.so` (partial AT91 AIC / timer / USART0, a volatile 64 MiB NOR, MACB DMA and FPGA configuration pins) with `-netdev user,restrict=on` and hostfwd to `127.0.0.1`. The unmodified ROM is loaded at `0x20000000`; the guest itself formats `/tffs0` and stores the package files (`prep.sh`). The Web front end files and the main board do not exist in the model, so `GET /` answers `302` (`Server: Sumavision-Webs`) and `/home.asp` is 404.
- **Commands** (`poc/README.md`): `bash prep.sh` (≈3 min), then `bash out/qt242/poc.sh poc` (≈3.5 min), which boots the card and runs `GET /`, the FTP login, a TCP 6320 probe and the TCP 1023 PoC over loopback. Raw outputs: `emulation_evidence/glm_poc/run1`, `run2`, `run3`.
- **Observed (two independent boots, plus a third boot running `poc/tcp1023_poc.py`):**
  - guest `inetstatShow` on the serial console: TCP LISTEN on 21, 23, 80, 111, 554, 1023, 6069, 6320 (`0.0.0.0`); tasks `tUpdata`, `tFtpdTask`, `WebServer` present;
  - FTP: `USER root` / `PASS root` → `530 Login failed.`; `USER target` / `PASS target` → `230 User logged in`;
  - TCP 1023: token `IPQAM9.9` → `File size error!:0` and close; token `IPQAM3.0` → `Start receive data!`; 64 bytes `QT242-PoC-2026 ...` → `Receive complete!\nStart updata!\nStart Erase flash!\n...\nUpdata done!\nNow Rebooting...\r\n`;
  - emulated NOR at `0x10020000`: all `ff` before, exactly the 64 sent bytes after; NOR model counters `sector erase=7` and 32 more half-word programs than the PoC-free baseline (`prog=6062` vs `6030`);
  - third boot, running `poc/tcp1023_poc.py` itself: probe-only mode → `File size error!:0` / `Start receive data!`, closed without payload, service still answering 1.5 s later; `--execute` → the same full chain, exit code 0, marker bytes at `0x10020000` (`emulation_evidence/glm_poc/run3`);
  - QEMU `in_asm` trace contains the handler's basic blocks `0x2018f0f8`, `0x2018f1d4`, `0x2018f270`, `0x2018f35c`, `0x2018f4a8`, `0x2018f57c` (none in the PoC-free baseline), confirming the image base.

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Finding | Static evidence | Emulation |
|---|---|---|
| TCP 1023 service reachable without credentials | `0x2018f0f8` accept loop, no authentication code | confirmed: connection accepted, header parsed |
| Only check = public token + size bound | `sscanf()` at `0x2018f1b8` | confirmed: wrong token rejected, `IPQAM3.0` accepted |
| Received bytes written to flash unverified | erase / write loops `0x2018f35c`, `0x2018f494` | confirmed: marker bytes at `0x10020000`, 7 sectors erased |
| Device resets after the write | `0x2018f574`–`0x2018f57c` | reply `Now Rebooting...` observed; the model has no reset device, the reset routine itself not observed |
| FTP default account `target`/`target` | manual, `creatNetDrv` literals | login confirmed (`230`); file upload (`STOR`) **not** demonstrated |
| FTP files loaded without verification | `boot.cfg` keys, `fpgaInit.c` size check | partly: the card boots and loads the application from files placed in `/tffs0` by the lab (not via FTP) |
| TCP 6320 command service | `0x2018f748`, `0x2018f5a4` | listening and ACKs data; no reply / console output to a command word 0 — **not confirmed** |

- **Not verified:** FTP `STOR` (the control channel stopped answering after a successful login in every run; cause not investigated), any effect of TCP 6320, the `IPQAM3.0_loader` variant, real hardware, and the main-board Web upgrade path.
- **Deviations from a real device:** partial board model (no FPGA fabric, EEPROM, backplane or main board; the application prints its usual start-up errors), a 163-byte test `boot.cfg` written by the lab, guest IP `192.168.1.101`, and QEMU user networking instead of a real NIC.

## Impact
An attacker who can reach the control-network address of a QT242 card needs no credential to replace its kernel or bootloader with arbitrary code: full and persistent control of the QAM modulator card (which itself runs FTP, telnet, Web and SNMP services and talks to the main board with the `target` account), and a foothold into the headend control network. Sending a short or invalid image instead erases the kernel region and bricks the card (loss of the broadcast channels it carries). With the FTP default account the application, FPGA and card-kernel files that the cards load at boot can be replaced as well. The manual describes the same online procedure for the main board (its package is not included), so its kernel is most likely affected the same way; it was not analysed.

## Suggested Remediation
1. Verify a vendor signature (e.g. RSA/ECDSA over a SHA-256 of the image, with the public key in the bootloader) in the TCP 1023 handler *before* the first `send()` of `Start updata!`, and have the bootloader refuse unsigned kernel/loader images; drop the fixed `IPQAM3.0` token.
2. Require authentication for the update and the 6320 service (per-device credential or challenge-response), bind them to a dedicated maintenance interface or enable them only from a physical "upgrade" switch.
3. Remove the `target`/`target` default account from `ftpd` and `creatNetDrv` (unique per-device or installer-configured credentials), and authenticate the files taken from `/tffs0` before they are loaded or flashed.

## Verification notes
- Re-verified against the real firmware (read-only): the ROM was inflated again from the zlib stream at `0x3045` and the handler at `0x2018f0f8` re-disassembled with capstone. All addresses and strings of the original analysis (`analysis_batch_04/runs/B04-20/report.md`) match: port literal `0xff03`, `sscanf()` at `0x2018f1b8`, format string at image offset `0xd91a7`, caps `0xE0000` / `0x3000`, receive loop, erase loop, write loop `0x2018f494`–`0x2018f548`, reset call at `0x2018f57c`; TCP 6320 at `0x2018f748` / `0x2018f5a4`; `creatNetDrv` / `FTP_USER %s FTP_PASSWD %s` strings.
- Corrections / additions to the original report: (1) the write error string of the 1023 handler is `Write to Flash error at %d` (`%lu` belongs to the 6320 path); (2) the `_loader` variant erases a single 128 KiB sector at `0x10000000`; (3) the payload receive loop starts at buffer offset 0, i.e. the payload must follow `Start receive data!` and the header line is not what gets flashed; (4) the reset routine at `0x2018caac` never returns; (5) the platform line "TI DM642 (subcard DSP)" is misleading: `dm642` is only a legacy label in the protocol string, the handler is ARM code of the QT242 card kernel; (6) the `target`/`target` literals are referenced by the device's own FTP *client* (`creatNetDrv` → `iam()`), the fact that its FTP *server* accepts the same account is shown by the emulation, not by those literals.
- The Codex record (`emulation_evidence/`) booted the system but sent nothing to the update service; the PoC runs were added in `emulation_evidence/glm_poc/`. The verdict `NO_VERIFY` of the original analysis is unchanged.

## References
- Firmware URL: https://data.nag.wiki/Sumavision/Software/IPQAM3/v4.2.3/QT242_V4.2.3.zip
- Firmware ID: B04-20
- Vendor manual in the package: `IPQAM3.0_Upgrade_Manual.docx` (Chinese vendor manual in package) (V1.1, 2014-08-28), sections on sub-card VxWorks and filesystem upgrade (token / port 1023, FTP `target`/`target`, `/tffs0/`)
