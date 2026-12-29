# Enfortech Router AX3000 — firmware signature verification is switched off by an unsigned package-header byte, and the vendor's own update image is unsigned

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (attacker holding an administrator session on the update interface) |
| Affected firmware | c2e10c28c89ffa15a44d16f14b917aee_2676254963492749384_m.bin (HiHANLinuxV100R003C01SPC010, board `luofu`, HiSilicon HSAN SDK) |
| SHA-256 | 437f5adf450b113fdf9a0b56991de01cec48a9b7a726d47f8c6d9e58fc8efc7e |
| Vendor | Enfortech |
| Firmware ID | B13-25 |
| Report date | 2026-12-28 |

## Summary

The update engine of the Enfortech Router AX3000 (`usr/lib/libhi_upgrade.so`) contains a real RSA-3072 / SHA-256 package signature check, but whether that check runs is decided by one byte of the package header, `hdr[0xE4]`, which is not itself protected by any signature. When the byte is 0 the updater skips the RSA check entirely and only compares an unkeyed CRC-32. The vendor's own release image ships with `hdr[0xE4] = 0x00` and no signature bytes at all, so on the product's real update channel no authenticity check is ever performed. An attacker who can submit an update package — an authenticated web/CLI/TR-069 operator, or a network man-in-the-middle on the URL-download path — can therefore flash an arbitrary kernel and rootfs and obtain persistent code execution on the router. The bypass was confirmed by running the vendor's own updater under `qemu-arm`.

## Vulnerability Details

### Package format

The image is a vendor container (26,738,688 bytes, SHA-256 above) with a 0x5B8-byte header:

- magic `.2Tvax3000`; board name `luofu` at `+0x94`; chip id `ctc` at `+0xA4`;
- signature flag at `+0xE4` (1 byte);
- section count at `+0xEC`, section table at `+0xF0` (0x4C bytes each: type, offset, length, name) — the official image has two sections, type `0x20002` (kernel, 5,311,248 bytes) and type `0x20003` (rootfs, 20,447,232 bytes);
- package length at `+0x5B0`, header CRC-32 at `+0x5B4`;
- the last 4 bytes of the package are a standard CRC-32 of `package[0 .. len-4)`; for a signed package the last 0x180 bytes hold the RSA signature instead.

### The gate

The upgrade worker (`libhi_upgrade.so` 0x6470, entered from `hi_hi_upgrade_image_write_file_ipc` at 0x82dc, the service-side handler behind `hi_upgrade_image_write_file()`) reads the flag straight from the header buffer:

```
6cbc: ldrb r6, [r3, #0xe4]      ; r3 = 0x5B8-byte header read from the package
6cc0: cmp  r6, #0
6cc4: beq  0x6f10                ; flag == 0 -> jump over the whole signature check
```

Only when the flag is non-zero does the worker read the 0x180 signature bytes (0x6cdc), call `hi_ipc_call("hi_hi_encrypt_rsa_de_call")` (0x6d00; `libhi_encrypt.so` performs OpenSSL `RSA_public_decrypt` with a 3072-bit public key embedded in the library), hash the package with `hi_encrypt_sha256_image(fd, 0, len-0x180)` (0x6d28), compare the 32-byte digest (0x6d58) and abort on mismatch (0x6da0). The trust anchor is sound; the defect is that the switch that disables the check is an unauthenticated field of the attacker's own package.

![image](image/1.png)

### The official package is unsigned

In the released image `hdr[0xE4] = 0x00` and the 0x180-byte signature slot is filled with 0xFF, i.e. the vendor never signs its updates. Both remaining checks are unkeyed CRCs that an attacker recomputes: the header CRC is a reflected CRC-32 (init 0xFFFFFFFF, no final XOR) over `hdr[0 .. 0x5B4)`, the package CRC is the standard CRC-32. Both were recomputed and match the fields of the official image.

![image](image/3.png)

### The CRC path is enforced (correction of the earlier analysis)

On the `flag == 0` path the worker computes the CRC-32 of `package[base .. len-4)` and compares it with the trailing 4 bytes (0x6fe8). On mismatch it prints `--packet crc error!!!` and loads the error code into `r6` (`mov r6, #0x70000000` at 0x7020). The line `--packet crc check ok!!---` is printed unconditionally at 0x7034, which makes the log misleading, but 0x7044 (`bne 0x6da0`) then aborts the upgrade. The earlier analysis report's "CRC result is ignored / fail-open" reading is therefore wrong; the CRC is enforced, and it is not a security control because it has no key.

![image](image/2.png)

### Entry points and attacker model

- **Web upload** (per the static analysis): `webServer` upload CGI writes `/tmp/imagefile.bin` and calls `igdCmFirmwareUpgradeApi` → `hi_upgrade_image_write_file()`; the upload requires a logged-in session (`auth_authorize`). Default credentials were not verified.
- **TR-069 / ACS Download RPC**: the client stores the downloaded file under the same name and uses the same API.
- **CLI** (serial/telnet): `hi_upgrade_cmd file=<image>` uses the block API (`hi_upgrade_block_start/write/stop`).
- **URL download**: `libhi_upgrade.so` fetches the package with `wget --no-check-certificate`, so where URL-based upgrade is enabled an unauthenticated man-in-the-middle can supply the package.

## Proof of Concept

`poc/make_poc_images.py <official.bin> <out_dir> [<rootfs>/usr/lib/libhi_encrypt.so]` derives packages from the real header; the payloads are inert ASCII markers.

| Package | flag | Content |
|---|---|---|
| `poc_flag0_tampered_full.bin` (25,759,948 B) | 0 | the complete official package with two 64-byte markers patched into the kernel and rootfs payloads; header untouched, only the trailing CRC-32 recomputed |
| `poc_flag0_tampered.bin` (9,660 B) | 0 | minimal package, marker sections, valid header CRC and package CRC |
| `poc_flag0_badcrc.bin` | 0 | same with a deliberately wrong package CRC |
| `poc_flag1_badsig.bin` | 1 | same sections, 0x180 bytes of 0x41 as "signature" |
| `poc_flag1_wrongsig.bin` | 1 | same sections, a well-formed RSA-3072 PKCS#1 v1.5 signature (made with the vendor's embedded public key) over a different SHA-256 digest |

On a device, uploading `poc_flag0_tampered_full.bin` through the firmware-upgrade page makes the updater print `--packet crc check ok!!---` and write the package; the same file with `hdr[0xE4] = 1` is rejected. `poc/inspect_header.py` reproduces the header facts (output in `poc/evidence_header_check.txt`).

## Emulation Verification

**Level 1 — full-system QEMU (attempted).** The JFFS2 rootfs extracted from the image boots under `qemu-system-arm` with the generic `arm_virt` kernel:

```
~/.conda/envs/iotverify/bin/python ~/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py --rootfs <rootfs> --probe "GET /" --json boot1.json
```

Result (log: `poc/emu/logs/full_system_boot.json`): arch `armel`, libc `musl`, boot in 33.7 s, `GET /` answered with HTTP 404 by the busybox `httpd` that the harness starts. The vendor web daemon is not started by the vendor's init script (the `webServer` line is commented out) and the upgrade service (`hi_appm` + `libhi_ipc`) needs the vendor kernel modules (`/dev/hi_ipc`) and real MTD partitions, which the generic kernel does not provide. The upgrade flow was therefore verified at Level 2.

**Level 2 — qemu-user component emulation (used as evidence).** The unmodified vendor libraries from the firmware rootfs run under `qemu-arm`. The harness (`poc/emu/upg_harness.c`) calls `hi_upgrade_init()` and then the service-side entry point `hi_hi_upgrade_image_write_file_ipc()`; `poc/emu/ovl_shim.c` supplies the environment (details in `poc/emu/README.md`): file-backed `/dev/mtd0..14` with the partition table of the firmware DTB, board name from the DTB `compatible` property, factory env `bootflag=a`, in-process dispatch of `"<svc>_call"` to the exported `"<svc>_ipc"` handler (so the real `libhi_encrypt.so` RSA code runs), and stubs for the notifier, config-manager and sysinfo services.

| Package | Vendor updater result | Flash activity |
|---|---|---|
| `poc_flag0_tampered_full.bin` | header CRC ok, board ok, `--packet crc check ok!!---`, worker return code 0, no signature check | `kernela` (96 × 64 KiB) and `rootfsa` (720 × 64 KiB) erased, 64 KiB onetrack block written to each, `hi_sys_env_set("bootflag","a")`, flag-set handler rc = 0 |
| `poc_flag0_badcrc.bin` | `--packet crc error!!!`, return code 0x70000000 | none |
| `poc_flag1_badsig.bin` | `hi_hi_encrypt_rsa_de_ipc()` rc = 0x70000000, return code 0x70000000 | none |
| `poc_flag1_wrongsig.bin` | `hi_hi_encrypt_rsa_de_ipc()` rc = 0x70000000, return code 0x70000000 | none |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

**What this proves and what it does not.** With the flag cleared, a package whose kernel and rootfs were modified by an attacker passes every check the updater performs, the updater returns success and starts erasing and writing the target flash partitions and finalises the slot bookkeeping. With the flag set, the same payload is rejected by the vendor's own RSA verifier, and a wrong package CRC is rejected as well. Limitations of the emulation: the vendor's onetrack payload copy did not run, so the patched payload markers are not present in the emulated flash — only the erase, the 64 KiB onetrack descriptor block per partition and the slot bookkeeping were observed; the process ends with SIGILL inside `libhi_ipc.so` during teardown, after all output shown; the board/env/notifier/sysinfo values are emulation stand-ins. The CLI block-API path was attempted as well (`poc/emu/logs/cli_block_api_attempt.strace.log`): a writer thread started by `hi_upgrade_block_start` wrote erase-pattern blocks to the inactive kernel slot before any verification, and the run then stopped with 0x70000003 from the last `block_write`, so the CLI path is not used as evidence here.

## Impact

An attacker who can deliver a package to the update interface replaces the kernel and rootfs (the worker also has slots for `esbc` and `boot` sections) with arbitrary content. The router then runs attacker code with full control of the device and of all traffic passing through it; the implant survives reboots and factory resets, and a malformed package can brick the unit. Where URL-based upgrade is reachable by a network man-in-the-middle (`wget --no-check-certificate`) or the web interface uses default credentials, the same impact is reachable without an administrator session (8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).

## Suggested Remediation

1. Make the signature check mandatory: remove the `hdr[0xE4]` gate (or reject any package with the flag cleared) and sign every released image with the key that is already embedded in `libhi_encrypt.so`.
2. Verify before touching flash: the CLI block API erases the target slot at `hi_upgrade_block_start`, before the package has been verified.
3. Authenticate the download channel (remove `--no-check-certificate`, pin the ACS certificate) and add an anti-rollback version check.

## Verification notes

Re-verified against the real firmware file (SHA-256 matched, read-only): header fields, both CRC values (recomputed), the absence of signature bytes, and a fresh disassembly of `libhi_upgrade.so` with `llvm-objdump`. Differences from the original analysis report:

1. **Issue 2 (CRC-32 fail-open, CWE-354) is refuted.** 0x7020 sets `r6 = 0x70000000` on mismatch and 0x7044 aborts; confirmed dynamically (return code 0x70000000, no flash access). The issue should be dropped or restated as "only an unkeyed CRC-32 protects the unsigned path".
2. The padding after the end of the package is 0x00, not 0xFF.
3. The fourth field of the `hi_upgrade_image_write_file` request is an offset (`offset=%d` in the worker's log line), although the CLI definition names it `crc`.
4. The board check first compares the header board name with the constant `one_track`, then with the board name reported by the device.
5. In the emulated web-style flow with `bootflag=a` the writer targeted `kernela`/`rootfsa`; in the CLI block-API run `block_start` opened `kernelb`/`rootfsb`.

Not verified: default web credentials, the TR-069 TLS policy, bootloader-level signature checks, and the onetrack payload copy in emulation.

## References

- Firmware URL: ftp://ftp.ufanet.ru/pub/firmware/Enfortech/Router%20AX3000/c2e10c28c89ffa15a44d16f14b917aee_2676254963492749384_m.bin
- Firmware ID: B13-25
