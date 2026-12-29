# LANCOM LC-GS-3528X — Flash gate `mscc_vimage_validate()` accepts a keyless MD5 digest as the image "signature" (algorithm chosen by the image; the official image is MD5-only) — claimed raw-image bypass of the UPX RSA layer not confirmed

| Field | Value |
|---|---|
| CVE ID | Pending (not filed — see Verification notes) |
| CWE | CWE-327 (Use of a Broken or Risky Cryptographic Algorithm); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | Not assigned (no exploitable path confirmed). Conditional: 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` if a path that hands a raw MFI image to `firmware_check()` without `upx_unpack()` exists |
| Affected firmware | LC-GS-3528X-4.30.0503-SU11.upx (4.30 SU11) |
| SHA-256 | 11f74aff6f2e1b643f9ec05e60233983f06aff62725c9a812768d937915dfe99 |
| Vendor | LANCOM Systems |
| Firmware ID | B14-14 |
| Status | needs_review |
| Report date | 2026-12-28 |

## Summary

The last check before a firmware image is written to flash, `mscc_vimage_validate()` in `usr/bin/switch_app`, selects the verification algorithm from a field in the image header (offset +0x58). Type 1 compares a 16-byte MD5 digest computed over the image itself — no key is involved. Types 2 and 3 verify RSA-SHA256 / RSA-SHA512 against a public key read from the `fwkey` MTD partition. The official 4.30.0503-SU11 image is type 1, i.e. the vendor's own release image is "authenticated" by a keyless MD5. This was confirmed dynamically by executing the vendor's function under qemu-mipsel: the official image validates, and so does an image whose 2.19 MB OS payload was replaced with attacker content and the MD5 recomputed. However, the bypass claimed by the earlier analysis — a raw image uploaded through the Web UI or fetched by the CLI goes straight to this gate and thus bypasses all RSA verification — is not supported by the code: every entry point traced calls `FirmwareDownload::upx_unpack()` first, and that function only succeeds for a `.upx` container that passes the LANCOM two-level RSA check. A raw image takes the "UPX firmware check failed" path and is rejected. The weakness is therefore real but no reachable path that exploits it was found.

## Vulnerability Details

Container layout (verified against the firmware file, read-only). The MFI image is `file[0xD80 : 0xD80 + 0x256388]` (2,450,312 bytes): a 0x5C-byte header (`magic1=0xEDD4D5DE`, `magic2=0x987B4C4D`, `hdrlen=0x5C`, `image_size=0x256388`, `machine="jaguar2c"`, `soc="jaguar2"`, `+0x54=7`, `+0x58=1`) followed by six TLVs `{u32 type, u32 len, u32 value_len, data}`:

| TLV offset | type | value_len | content |
|---|---|---|---|
| +0x5C | 1 | 0x10 | signature: 16-byte digest at +0x68 |
| +0x7C | 0 | 0x220D04 | XZ-compressed OS image |
| +0x220D90 | 2 | 0x33000 | squashfs (stage2-loader) |
| +0x253DA0 | 3 | 0x30 | kernel command line `init=/usr/bin/stage2-loader loglevel=4 image=mfi` |
| +0x253DE0 | 4 | 0x60 | `Date: 2026-11-05T18:05:19+01:00` / `Version: 4.30.05...` |
| +0x253E50 | 5 | 0x2528 | XZ blob |

`mscc_vimage_validate(image, sig_ptr, sig_len)` at `switch_app` 0x74AFA0 (MIPS32r2 LE, stripped):

- reads the signature type from the image: `lw $18, 0x58($4)`; type 1 requires `sig_len == 0x10`; types 2/3 require `0x100 <= sig_len <= 0x400`; any other value fails with "Type %d signature is unsupported" (string 0x12F3628);
- checks that the signature lies inside `image_size` ("Signature lies outside image", 0x12F35E0) and builds three hash segments: `image[0 : sig_ptr - image]`, `sig_len` zero bytes, `image[sig_ptr + sig_len : image_size]`;
- type 1: `md5_calc_n` (0x74A754, OpenSSL `MD5_Init/Update/Final` through libcrypto) followed by a 16-byte `memcmp` (GOT[0x1610]); on a match it logs "MD5 signature validated" (0x12F3600) and returns 1;
- types 2/3: `do_sha_validate_n` (0x74AD74) → `load_auth_key` (0x74AB98) reads the `fwkey` MTD partition (0x12F34A0); a missing key fails closed ("No firmware authentication key installed.", 0x12F34EC); success logs "Firmware was rsa-%s authenticated" (0x12F3548).

![image](image/1.png)

The official image declares type 1, and its digest is a plain MD5 with no secret: `MD5(image[0:0x68] || 0^16 || image[0x78:0x256388]) = 7326aae3e5381e8434d078a2035751d2`, equal to the 16 bytes stored at +0x68 (recomputed offline with `poc/recompute_md5.py`).

![image](image/2.png)

Why this gate is not reached with attacker-chosen content in this firmware:

- `FirmwareDownload::check()` (0x7393D0) maps the staged image and tail-calls `firmware_check(image, size)` (0x746480), whose MFI path (0x745BAC) runs `mscc_vimage_hdrcheck` (0x74A980), then `mscc_vimage_find_tlv(image, &tlv, 1)` (0x74A470) and `mscc_vimage_validate` (call at 0x745EE8), then the stage-2 TLV handling.
- Every caller of `check()` calls `FirmwareDownload::upx_unpack()` (0x73A418) immediately before: `firmware_update_async` (0x740D38, call at 0x740DDC), `firmware_update_async_commit` (0x740BCC), `FirmwareDownload::download` (0x73CD00, used by `firmware_icli_upgrade`, `firmware_icli_load_image`, `firmware_icli_bootstrap`, `firmware_icli_load_ram`) and one further internal caller at 0x7465B0.
- `upx_unpack()` builds an `lc3upx::UpxFileHandler` over the staged bytes. Without device data it calls `CheckFirmware()` (0xABAC78), which runs the LANCOM secure-update check (`lancom_update::SecureUpdate`, virtual call at 0xABAE20, "Secure update check failed" on failure) and must return non-zero; then `ExtractFirmware()` must yield a non-empty image; only then does it return 0. A file that is not a validly signed `.upx` logs "UPX firmware check failed." (0x12F0F5C) and returns the handler status (`handler+0x34`, e.g. 0xFF540003) or -1, which the callers return as an error. An empty firmware yields 0xFF540006, which the callers treat as "nothing to flash".

![image](image/4.png)

## Proof of Concept

1. `python3 -I poc/recompute_md5.py LC-GS-3528X-4.30.0503-SU11.upx` — shows `signature_type = 1` and that the stored digest equals the keyless MD5 (MATCH).
2. `python3 poc/make_cases.py LC-GS-3528X-4.30.0503-SU11.upx <outdir>` — writes five images: the official one; a forged one in which TLV type 0 (the 2.19 MB vendor OS image) is replaced by a 1.3 KB attacker XZ payload, `image_size` adjusted and the digest recomputed with `hashlib.md5`; the same forged image with the stale official digest; the official image re-declared as type 2 with a bogus 256-byte signature; the official image with one payload byte flipped.
3. Run the vendor's own `mscc_vimage_find_tlv()` + `mscc_vimage_validate()` on each image under qemu-mipsel (`poc/run_emulation.sh`, see below). Expected: 1, 1, 0, 0, 0.

No device or network was touched; the analysis is static plus local emulation of the vendor binary.

## Emulation Verification

- Level: 2 (qemu-user component emulation), architecture mipsel (MIPS32r2 LE), `qemu-mipsel version 10.2.1`.
- Method: a scratch copy of `usr/bin/switch_app` (the firmware file itself was not modified) whose ELF entry point is replaced by a small freestanding MIPS harness (`poc/cave.S`, `poc/patch_entry.py`). The vendor's own `ld.so.1`, libc and libcrypto from the unpacked rootfs load and relocate the binary; the harness reads the test image with raw syscalls and calls `mscc_vimage_find_tlv` (0x74A470) and `mscc_vimage_validate` (0x74AFA0) exactly as `firmware_check` does. One GOT entry (`vtss_trace_global_module_lvl_get`) is redirected to a stub returning 10 ("trace disabled") because the trace subsystem is not initialised outside the full application and its level query recurses; this only suppresses log output. The verification code is unmodified.
- Command: `qemu-mipsel -L rootfs rootfs/usr/bin/switch_app_emu /tmp/<case>.bin b` (rootfs = squashfs #2 at file offset 0x276335 merged with squashfs #3 at 0x8CC3BD).

| image | what it is | `mscc_vimage_validate` return |
|---|---|---|
| case0_official | official MFI image, untouched | 1 (valid) |
| case1_forged | OS payload replaced by attacker content, MD5 recomputed, no key | 1 (valid) |
| case2_forged_stale_digest | same payload, digest not recomputed | 0 |
| case3_type2_rsa | header re-declared as type 2, bogus 256-byte signature | 0 (no `fwkey` in emulation) |
| case4_official_tampered | official image, one payload byte flipped | 0 |

![image](image/3_emulation.png)

- Not executable in this setup: `mscc_vimage_hdrcheck`, `firmware_check` and `upx_unpack` abort in user mode (`control_system_assert_do_reset(): Assertion '0' failed` / unhandled C++ exception) because application state such as the capability table and board info is not initialised. The full gate and the UPX layer were therefore verified statically only.
- Level 1 attempt: `emu_boot_probe.py --rootfs <rootfs> --probe "GET /"` reports `NoWebDaemon` (the management stack is the monolithic `switch_app` for a Microchip Jaguar2 switch SoC, not a standalone web daemon), so no full-system boot was performed.

## Impact

As shipped, no security impact was demonstrated: the MD5-only gate sits behind the mandatory `.upx` signature check on every path traced, so an attacker who can submit an image (an administrator, or a MITM on a plaintext TFTP/HTTP firmware download) still needs a LANCOM-signed container. The gate would accept any type-1 image with a matching digest, so any path that reaches `firmware_check()` without `upx_unpack()` — for example on another model sharing the mscc stack, or in the boot loader — turns this into persistent unsigned firmware and full device control.

## Suggested Remediation

1. Do not let the image choose the algorithm: reject `signature_type == 1` in `mscc_vimage_validate()` (or require an RSA type for every image) and publish type 2/3 images with a device key provisioned in `fwkey`.
2. Keep `upx_unpack()` mandatory on all update entry points and add a regression test that a raw MFI image is rejected.
3. Treat MD5 as an integrity checksum only; do not report it as "MD5 signature validated".

## Verification notes

Re-verified against `downloads/batch_14/lancom/LC-GS-3528X-4.30.0503-SU11.upx` (SHA-256 matches the queue entry). Unpacking: squashfs #2 (0x276335) and #3 (0x8CC3BD) with `unsquashfs`; the MFI image was sliced at 0xD80.

- Confirmed: `mscc_vimage_validate` 0x74AFA0 dispatches on header +0x58; type 1 = keyless MD5 (`md5_calc_n` 0x74A754 + `memcmp`); the official image is type 1. Offsets match the earlier analysis report.
- Resolved the earlier report's open point: the 16-byte digest covers `image[0:0x68] || 0^16 || image[0x78:0x256388]`; the earlier report could not reproduce it because it treated +0x68 as a fixed header field and tried the XZ payload alone. The signature is a TLV (type 1 at +0x5C) and `image_size` covers all six TLVs.
- Correction to the earlier report (Issue 1, "raw image upload/download path bypasses all RSA verification", high confidence, cve_candidate=yes): not supported. `FirmwareDownload::upx_unpack()` is called before `check()` on every path traced and fails closed for anything that is not a validly signed `.upx` with a non-empty firmware section. The UPX layer was not executed dynamically (see Emulation Verification).
- Not verified: the UPX signature scheme itself (two-level RSA, keys as described in the earlier report), the sideband MD5-only data, the LANconfig channel, and whether other LANCOM models reach `firmware_check()` without `upx_unpack()`.

## References

- Firmware URL: https://ftp.lancom.de/LANCOM-Releases/LC-GS-3528X/LC-GS-3528X-4.30.0503-SU11.upx
- Firmware ID: B14-14
