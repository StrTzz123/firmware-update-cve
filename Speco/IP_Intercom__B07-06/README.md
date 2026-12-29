# Speco IP Intercom — Unauthenticated firmware upload on the ONVIF `/FirmwareUpgrade` endpoint allows arbitrary firmware to be flashed as root (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | Speco_IP_Intercom_1.1.3_20251210_app.zip (IP Intercom 1.1.3, `apps` partition image) |
| SHA-256 | f085bdca803bffb589a82db150372a1a943e29dec974954186875588bc945bf4 |
| Vendor | Speco Technologies |
| Firmware ID | B07-06 |
| Report date | 2026-12-28 |

## Summary

The Speco IP Intercom 1.1.3 web/ONVIF service (`/app/bin/intercom`, ARM, listening on `http://0.0.0.0:80` and `https://0.0.0.0:443`) accepts firmware uploads on the URI prefix `/FirmwareUpgrade` **without any authentication**. The handler stores the request body as `/var/TMPFW.bin` and starts the regular upgrade chain, which runs `/fwup/upgrade.sh` as root and rewrites the `apps` partition (`/dev/mtdblock6`) before rebooting. The update chain has **no signature verification**: the only integrity check is an MD5 digest stored inside the same unauthenticated 60-byte container header, so an attacker simply computes it. A network attacker who can reach the device's HTTP port can therefore flash an arbitrary firmware image and obtain persistent root code execution on the device, or brick it.

## Vulnerability Details

### Attacker model and preconditions

- **Attacker:** unauthenticated network attacker able to reach TCP 80/443 of the device (the device is normally deployed on a LAN). No credentials and no user interaction are required.
- **Precondition:** the ONVIF handler must be enabled. `HttpServer` keeps an `onvifEnable` flag (byte 0 of the object; `HttpServer::setOnvifEnable` @0x1a148c) that is initialised to 0 in the constructor (@0x1b380c) and set from the device configuration by `Intercom::doReloadOnvif` (@0x20cdec, call @0x20ce48). That configuration lives on the `data` partition, which is not part of this firmware image, so the factory default could not be verified; ONVIF is a core feature of this product. If ONVIF is switched off, the same flaw is still reachable through the authenticated web upload (low-privileged user → CVSS 8.8).
- **Request constraints:** body of 1,024 – 8,388,608 bytes, starting with the 4 ASCII bytes `DVFW`, sent with `Content-Type: application/octet-stream`.

### 1. Unauthenticated dispatch (image 1, image 2)

`HttpServer::handleMsg()` (@0x1b9630) first asks `mg_onvif_match_connection()` (@0x275500, called at 0x1b966c) whether the URI starts (case-insensitively) with one of `/onvif`, `/FirmwareUpgrade`, `/SystemRestore`, `/snapshot`, `/SystemLog`, `/AccessLog`, `/SupportInfo`, `/SystemBackup`, `/event_service`. On a match it jumps straight to `mg_onvif_handle_message()` (@0x1b96ac) and returns. The session check (`isLoginMsg` @0x1b96cc → `isMsgNeedLogin` @0x1b96e4 → `checkLoginCookie`) is only reached for non-ONVIF URIs.

![image](image/1.png)

`mg_onvif_handle_message()` (@0x2764b0) routes the prefix `/FirmwareUpgrade` to `mg_onvif_firmware_upgrade()` (@0x275bb0). No authentication routine is called anywhere on this path. For comparison, SOAP requests are authenticated in `soap_process_request()` (@0x2ac488) through `soap_auth_process()` (@0x2ac044; its only call site is 0x2ac770).

![image](image/2.png)

### 2. Upload handler: Content-Type, size and a 4-byte magic are the only checks (image 3)

`mg_onvif_firmware_upgrade()` @0x275bb0 performs:

1. `FirmwareUtils::isUploading()` → `503 Service Unavailable` if another upload is running; otherwise `setUploading(true)` and `Intercom::prepareForUpgrade()`.
2. `mg_http_get_header(hm, "Content-Type")` compared with `application/octet-stream` (`mg_vcasecmp`) → `400 Bad Request` otherwise.
3. Size gate `(body.len - 1024) > 0x7ffc00` → `400 Bad Request` (i.e. 1,024 ≤ len ≤ 8,388,608).
4. `memcmp(body.ptr, "DVFW", 4)` (@0x275cf8) → `400 Bad Request` otherwise.
5. `FileManager::deleteFile("/var/TMPFW.bin")`, `FileStream::open(..., "w")`, `FileStream::writeAll(body.ptr, body.len)` (@0x275e24).
6. `Intercom::upgradeAfter(1.0)` (@0x275eb0) and `200 OK`.

![image](image/3.png)

### 3. The upload triggers the regular root upgrade chain (image 4)

`Intercom::upgradeAfter()` (@0x20bf6c) queues a delayed event (type 4) on `IntercomEventThread`; `Intercom::handleEvent()` (@0x212904) dispatches it to `Intercom::doUpgrade()` (@0x20e4f4, call @0x212ba0). `doUpgrade()` stops the HTTP server, creates `/data/upgrade_running_flag`, copies `fwupgrade` and `upgrade.sh` to `/fwup` and runs, via `SystemUtils::shell()`:

```
/fwup/upgrade.sh /var/TMPFW.bin /dev/mtdblock6 1 &
# upgrade.sh:  /fwup/fwupgrade $1 $2 $3 & > /dev/null
```

![image](image/4.png)

### 4. No signature verification — MD5 only (image 5)

`fwupgrade main` (@0x11a90) calls `firmware_file_md5_check(argv[1])` (@0x14870, call @0x11b9c). That function reads the 12-byte header (mark `DVFW` = 0x44564657 after byte swap, magic 0x55bb67bd, `node_count == 1`) and the 48-byte node, maps the node name to a partition (`apps` → `/dev/mtdblock6`, `kernel` → `/dev/mtdblock3`, `data` → `/dev/mtdblock4`), computes MD5 over the payload and compares it byte by byte with `node->md5` (@0x14d00–0x14d14). On mismatch it logs `MD5 error! (different) fw_md5:%s != tmp_md5:%s` and returns −1 (@0x14fc8); `main` then logs `error, firmware file MD5 check error!` and exits with −1 (@0x1204c/0x12058) before any erase. On success it kills `intercom`, unmounts `/app`, and calls `init_flash` (@0x134bc), `erase_flash` (@0x13794) and `write_to_flash` (@0x137d8), then `/sbin/reboot -f`. `fwupgrade` links only libstdc++/libdl/libpthread/libm/libgcc_s/libc — no OpenSSL, no public key, no signature routine; the container has no version field and nothing compares versions (no anti-rollback).

![image](image/5.png)

### 5. Container format (evidence)

The official image confirms that the digest is stored next to the data it protects:

```
$ xxd -l 60 app.bin
00000000: 4456 4657 55bb 67bd 0000 0001 0000 0001  DVFWU.g.........
00000010: 0000 003c 0040 0000 0079 9fbc 6170 7073  ...<.@...y..apps
00000020: 0000 0000 0000 0000 0000 0000 8df9 d2fd  ................
00000030: 1ee2 bd58 7e8b f406 b6a1 5c7a            ...X~.....\z
  mark "DVFW" | magic | node_count=1 | node: 1, offset 0x3c, 0x400000, length 0x799fbc, "apps", MD5
$ md5(app.bin[0x3c:]) = 8df9d2fd1ee2bd587e8bf406b6a15c7a   == node->md5 (bytes 0x2c..0x3c)
```

### 6. Related weaknesses (same dispatch table)

- `POST /SystemRestore` → `mg_onvif_system_restore()` @0x275f98 → `Intercom::restoreAfter()` @0x20bed4: unauthenticated factory reset (denial of service).
- `POST /onvif/<…FirmwareUpgrade…>` → `http_msg_handler()` @0x277ca4 → `soap_FirmwareUpgrade()` @0x2a48a8: unauthenticated write of an arbitrary ≥1 KB body to `/user/gpttemp` (`onvif_FirmwareUpgrade` @0x283e74) and creation of `/user/upload.sh` (`onvif_FirmwareUpgradePost` @0x284004: `mv /user/gpttemp /user/gpt.tar.gz; rm -rf /user/gpt; cd /user; tar xf gpt.tar.gz`). The component that executes `upload.sh` is not in this partition.
- The authenticated web upload `POST /cgi-bin/upload` (`web/www/js/system.js:102` → `HttpServer::handleUploadFirmware` @0x1a19c8) applies the same 4-byte/8 MB checks (@0x1a1a6c, @0x1a1aa0) and has the same lack of signature verification, so any low-privileged web user can also flash arbitrary firmware.
- `etc/rc.local:45-59`: an SD card containing `d36_test/test_flag` or `d26_test/test_flag` makes the device overwrite `/etc/passwd` with a password-less root account and run `./test.sh` from the card as root (physical access required).

## Proof of Concept

Static PoC — no device was contacted and no firmware code was executed.

1. Build a container from an attacker-chosen payload (the script recomputes the MD5 that the updater will check):
   `python3 poc/build_dvfw.py payload.bin evil.bin`  (1,024 ≤ total size ≤ 8,388,608 bytes)
2. Upload it:
   ```
   curl -i -X POST http://<device>/FirmwareUpgrade \
        -H 'Content-Type: application/octet-stream' \
        --data-binary @evil.bin
   ```
3. Expected result, derived from the code: `HTTP/1.1 200 OK`; the device logs `Upgrade Stop Http Server`, writes `/var/TMPFW.bin`, executes `/fwup/upgrade.sh /var/TMPFW.bin /dev/mtdblock6 1`; `fwupgrade` accepts the attacker-supplied MD5 (`STEP, MD5 check success!`), erases and rewrites `/dev/mtdblock6`, then reboots into the attacker's image.

Container-builder check against the official image: `build_dvfw.py` applied to `app.bin[0x3c:]` reproduces `app.bin` byte for byte (7,970,808 bytes, SHA-256 `9132720457d5df908096324a2b14735a1020372e067d7457233b31f1883c9c5a`), which confirms the header layout the PoC relies on.

## Impact

- **Persistent root compromise:** the attacker replaces the `apps` partition, so `/app/bin/intercom` (started by `/app/etc/rc.local` at every boot) and every other file under `/app` are attacker-controlled with root privileges — full loss of confidentiality and integrity of the device (credentials, audio/video streams, SIP/ONVIF configuration) and a foothold for lateral movement.
- **Denial of service / bricking:** a well-formed container with a garbage payload is accepted and flashed, leaving the device unbootable.
- **Downgrade:** any older, known-vulnerable firmware can be installed because there is no version check.

## Suggested Remediation

1. Authenticate every firmware-related URI: move the ONVIF prefix dispatch behind the session check in `HttpServer::handleMsg()`, or require the same WS-UsernameToken digest authentication that `soap_process_request()` enforces before `mg_onvif_firmware_upgrade()` / `mg_onvif_system_restore()` can be reached.
2. Sign the firmware container (e.g. RSA-3072 or ECDSA-P256 over header and payload) and verify it in `fwupgrade` against a public key kept outside the writable partitions (bootloader/OTP) before any `erase_flash()` / `write_to_flash()`; fail closed. MD5 may remain as a corruption check only.
3. Add an anti-rollback version counter, validate the node name/length against the real MTD layout, and restrict the tar extraction of the `/user` flow to a fixed directory.

## Emulation Verification

Emulation was attempted on the server and is **not feasible** for this image (`level: not_feasible`, `status: not_verified`). The captured output is shown below.

- **Level 1 (full-system QEMU, armel kernel `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`):** `emu_boot_probe.py --rootfs <report_dir>/_work/rootfs --probe "GET /"` returns `arch: armel`, `libc: unknown`, `web_daemon: ""`, `outcome: NoWebDaemon`. The image is only the `apps` partition (mounted at `/app`); it contains no kernel, no init, no shell and no shared library, so there is nothing to boot.
- **Level 2 (qemu-user 10.2.1):** `qemu-arm -L rootfs rootfs/bin/fwupgrade …` and `… rootfs/bin/intercom` both exit with status 1 and no output. `strace` shows QEMU reading the ELF header and `vm.mmap_min_addr`, then calling `exit_group(1)` without ever opening the interpreter; the same happens with a stand-in loader placed at `sysroot/lib/ld-uClibc.so.0`, while a minimal static ARM ELF built with clang/lld runs fine. Both binaries request `/lib/ld-uClibc.so.0` and the partition ships 0 `*.so` files; the only other uClibc runtimes on the server are MIPS. What is missing is the device's root filesystem (uClibc runtime) and kernel, which are not part of the published firmware.

![image](image/6_emulation.png)

## Verification notes

All evidence was re-verified against the firmware file (SHA-256 confirmed) by unpacking `app.bin` with a purpose-written JFFS2 parser (276 files; every zlib node validated by its Adler-32) and disassembling with `llvm-objdump`. Addresses are virtual addresses; file offset = vaddr − 0x10000.

Re-verified and consistent with the earlier analysis report (`analysis_batch_07/runs/B07-06/report.md`, verdict `OTHER_AUTH`):

- `fwupgrade main` @0x11a90 calls `firmware_file_md5_check` @0x14870 (0x11b9c) and aborts with −1 (0x1204c/0x12058) on mismatch before any erase/write; the MD5 covers the payload from offset 0x3c and equals `node->md5`; `erase_flash` @0x13794 and `write_to_flash` @0x137d8 write `/dev/mtdblock6`.
- `HttpServer::handleUploadFirmware` @0x1a19c8: 8 MB check @0x1a1a6c, `memcmp(body, "DVFW", 4)` @0x1a1aa0, `/var/TMPFW.bin`, `upgradeAfter` @0x1a1db0.
- `soap_auth_process` has exactly one call site (0x2ac770 in `soap_process_request`); the ONVIF prefix dispatch precedes the login check.

Differences / corrections relative to the earlier report:

1. **New, stronger finding.** The earlier report described the unauthenticated ONVIF upload as `soap_FirmwareUpgrade` → `/user/gpttemp` + `/user/upload.sh` and marked the end-to-end "unauthenticated → flash" as UNKNOWN. In fact a URI starting with `/FirmwareUpgrade` never reaches `http_msg_handler()`: `mg_onvif_handle_message()` @0x2764b0 dispatches it to `mg_onvif_firmware_upgrade()` @0x275bb0, which writes the body to `/var/TMPFW.bin` and calls `Intercom::upgradeAfter(1.0)` — the same chain as the authenticated web upload. Unauthenticated firmware flashing is therefore confirmed by direct code evidence.
2. `onvif_FirmwareUpgradePost` @0x284004 creates `/user/upload.sh` only when it does not already exist (`access()` == 0 → return); the earlier report said it rewrites the script each time.
3. The command built by `Intercom::doUpgrade()` is `/fwup/upgrade.sh /var/TMPFW.bin /dev/mtdblock6 1 &` (firmware path first), so `fwupgrade` receives the firmware as `argv[1]`.
4. Unpacking: `jefferson`/`binwalk` are not available to this run. The image's JFFS2 dirent records use a non-Linux field order (`ino` before `mctime`) and a non-standard header CRC, so Linux-layout parsers mis-read file names; the custom parser handles this.
5. The ONVIF enable flag defaults to 0 in the `HttpServer` constructor and is set from the `data` partition configuration — the factory default could not be verified from this image.

Not verified: runtime behaviour (no device, no emulation); whether `busybox tar` in the root filesystem is vulnerable to path traversal; the component that executes `/user/upload.sh`; the SD-card (`DSFW.bin`) update logic in the bootloader; the `data` partition defaults (web/ONVIF credentials).

## References

- Firmware URL: https://specotech.com/wp-content/uploads/2026/02/Speco_IP_Intercom_1.1.3_20251210_app.zip
- Firmware ID: B07-06
