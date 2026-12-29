# TRENDnet TEG-30102WS — Firmware update "signature" is an unkeyed, attacker-re-computable MD5 (no authenticity check)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); also CWE-347 (Improper Verification of Cryptographic Signature), CWE-328 (Use of Weak Hash), CWE-757 (Selection of Less-Secure Algorithm) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW_TEG-30102WS_v1(1.00.21).zip` → `1.00.21.mfi` (v1.00.21, Hardware v1.0R; image header product string `TPE-30102WS`, shared with TPE-30102WS) |
| SHA-256 | zip `34668b843c5dccc90f3f8b4901616583ca648ad034b15d6577945045ef06a598`, `.mfi` `df6a0bf8095f00ba1eaf478cfecdf01fad05503a67f96d5edac335d3d3453bd0` |
| Vendor | TRENDnet |
| Firmware ID | B16-23 |
| Report date | 2026-12-29 |

## CVE Submission Summary

TRENDnet TEG-30102WS firmware 1.00.21 authenticates firmware update images with an image-selectable, unkeyed MD5 digest (`sig_type == 1`) rather than a cryptographic signature. An attacker with permission to initiate a firmware update can modify kernel, rootfs, application, or web payloads and recompute the MD5 digest to pass `firmware_check()`. Dynamic verification against the unmodified vendor binary confirmed that the forged image is accepted, leading to persistent root code execution on the switch (CVSS 3.1: 7.2).

- **Affected Product & Firmware**: TRENDnet TEG-30102WS (image header product string `TPE-30102WS`), firmware `1.00.21` (`FW_TEG-30102WS_v1(1.00.21).zip` -> `1.00.21.mfi`), HW v1.0R.
- **Vulnerability Type & CWE**: Firmware update authenticity bypass via unkeyed MD5 and image-controlled algorithm selector — CWE-494 (also CWE-347, CWE-328, CWE-757).
- **Vulnerable Component / Function**: `/usr/bin/switch_app` — `FirmwareDownload::check()` (0x629654) -> `firmware_check()` (0x62d720) -> `mscc_vimage_validate` (0x631284) and `mscc_vimage_stage2_check_tlv` (0x632860).
- **Attack Vector & Preconditions**: Network-delivered firmware image via an authenticated management session (Web `POST /config/firmware` or CLI `firmware upgrade`); forging requires only MD5 recomputation, with no secret key.
- **Confirmed Impact**: Unmodified vendor `firmware_check()` accepted a tampered `.mfi` with a recomputed MD5 (`rc=0x00000000`) and rejected the identical payload with the original digest (`rc=0xffe30017`), enabling persistent root compromise of the switch.

## Summary

The management daemon of TRENDnet TEG-30102WS v1.00.21 (`/usr/bin/switch_app`, Microchip Jaguar2 "SMBStaX" stack,
MIPS32r2 LE) validates every firmware update image with `firmware_check()`. The code contains an RSA-SHA256/512
path, but the signature *algorithm selector is stored inside the image itself* and the value `1` ("plain MD5")
is accepted everywhere: for the kernel/rootfs region (`mscc_vimage_validate`) and for every stage-2 TLV that
carries the rootfs, the application and the web UI (`mscc_vimage_stage2_check_tlv`). The official image is itself
MD5-only, so no key material is ever involved. An attacker who can trigger a firmware update (authenticated web
session or CLI `firmware upgrade`) can therefore modify kernel-region or stage-2 TLV payloads, recompute the corresponding 16-byte MD5 digests, and
pass `FirmwareDownload::check()` / `firmware_check()` (as well as the boot-time self-check `firmware_init_os`, which calls the same verifier), allowing an unsigned modified image to reach the `FwManager::store_async` flash stage.

## Vulnerability Details

**Image format** (`poc/mfi_tool.py info`): a 0x5c-byte header (magic `EDD4D5DE`/`987B4C4D`, `signed_end`@0x10,
platform@0x14, SoC `jaguar2`@0x34, family@0x54, **signature type@0x58 = 1**), a TLV chain from 0x5c to `signed_end`
(first TLV type 1 = the 16-byte "signature" at 0x68, then type 0 kernel, type 2 stage-1 loader initramfs SquashFS at 0x19fd3c, type 3/4 cmdline/license, type 5 stage-1 kernel) and a
stage-2 TLV chain (magic `A7B263FE`, **signature type at TLV+0x10 = 1**) with the rootfs, application, web UI and
custom-web containers. Each digest is an unkeyed MD5: `MD5(img[0:0x68] || 16 zero bytes || img[0x78:signed_end])`
for the kernel region and `MD5(TLV[0:len-16])` for each stage-2 TLV.

**Verification chain in `switch_app`** (sha256 `e3834bc8…59e9d`, stripped, non-PIE; all addresses are dynsym values):

- `FirmwareDownload::check()` @0x629654 → `firmware_check(image, len)` @0x62d720. `check()` is the gate of every
  update entry point: the Web upload worker `firmware_update_async` (call at 0x62f068, `FwManager::store_async`
  only on success), the CLI `firmware_icli_upgrade` (call at 0x63380c, on failure prints
  `Invalid image, need a MFI image`), the CLI bootstrap/load-ram commands and the boot-time self-check
  `firmware_init_os` (see `poc/disasm/xref.txt`):
![image](image/3.png)
- `firmware_check()` → `mscc_vimage_hdrcheck` (magics, family) → platform comparison → `mscc_vimage_find_tlv(type 1)`
  → **`mscc_vimage_validate` @0x631284**. The signature type is loaded from the image (`lw $18, 0x58($a0)`);
  types 2/3 take the RSA branch (`mbedtls_pk_verify`, key from MTD partition `fwkey`), type 1 requires a 16-byte
  signature, hashes the image with the internal MD5 routine at 0x630c50 and `memcmp`s it with the stored bytes.
  No key, no secret:
![image](image/1.png)
- `firmware_check()` then walks the stage-2 chain and calls **`mscc_vimage_stage2_check_tlv` @0x632860** for every
  TLV. Same design: the type comes from TLV+0x10, type 1 → MD5 of the TLV minus its last 16 bytes → `memcmp`:
![image](image/2.png)

**The official image is MD5-only** (`emulation_evidence/fwcheck_forge_verify.txt`): header type@0x58 = 1, the stored
kernel-region value `ecb2fb001103f1454a210aca4f569125` equals the recomputed MD5, and all four stage-2 TLVs
(`e806c608…`, `02891783…`, `c8ca9248…`, `6ac0235b…`) are plain MD5 as well. The RSA code path is never used by the
vendor, so an attacker does not even have to "downgrade" anything: the format that the product actually ships is
already the unsigned one. Because the algorithm selector is inside the attacker-authored image, even a future
RSA-signed release would still accept an image that declares type 1.

A related static observation on the RedBoot/stage-2 bootloader path (`poc/disasm/xref.txt`): `firmware_check_bootloader_simg` @0x62e8a8 itself only calls the structural parser `simage_parse` (and is called directly by CLI `check_bootloader` @0x632f8c), while `firmware_update_stage2_bootloader` first calls `mscc_vimage_stage2_check_tlv` at `+0x104` (0x62edbc) before `firmware_check_bootloader_simg` at `+0x2bc` (0x62ef74) — meaning that path is likewise gated at best by the same image-selectable `sig_type == 1` unkeyed MD5.

**Return-value and symbol conventions**: `mscc_vimage_validate` and `mscc_vimage_stage2_check_tlv` return booleans (`1` = valid, `0` = invalid), whereas `firmware_check()` returns a `mesa_rc` status code (`0` = accepted, `0xFFE30017` on digest mismatch). The internal cryptographic helpers are stripped local functions (referred to by the analysis labels `md5_hash_fn`, `do_sha_validate_n`, and `load_auth_key` at `0x630c50`, `0x630f50`, and `0x630d5c` respectively); disassembly listings in `poc/disasm/` label them by their nearest exported dynsym.

## Proof of Concept

1. Unpack `1.00.21.mfi` (zip -> stage-1 `stage2-loader` SquashFS at `0x19fd3c` in kernel-region TLV `type=2`, plus the four stage-2 SquashFS layers at `0x1f164d` base Buildroot rootfs, `0x6aa6df` `switch_app`, `0xadb74c` `webstax`, and `0xb5e7c4` `custom`), append one line
   to the unpacked `0x1f164d` base rootfs `/etc/init.d/rcS` (`echo "B16-23 PoC: tampered firmware running, uid=$(id -u) ..." > /dev/console`)
   and rebuild that SquashFS as `rootfs_patched.sqfs` (`mksquashfs -comp xz -b 131072 -all-root`).
2. `python3 poc/mfi_tool.py forge 1.00.21.mfi forged.mfi --replace-tlv 2:rootfs_patched.sqfs` replaces **kernel-region TLV `type=2`** (the stage-1 initramfs/rootfs TLV at `0x19fd30`, expanding `signed_end` from `0x1d87c4` to `0x6637c4`), appends the four stage-2 TLVs unchanged, and stores the recomputed 16-byte kernel-region MD5 at `0x68..0x78` without any secret key. (Because `mscc_vimage_stage2_check_tlv` also accepts `sig_type == 1` unkeyed MD5 on every stage-2 TLV, a modified stage-2 TLV can likewise be re-stamped with `MD5(tlv[0:total-16])`.)
   The same command with `--no-restamp` keeps the original digest and serves as the negative control.
![image](image/4.png)

## Impact

An attacker with permission to start a firmware update — an authenticated management session (Web
`POST /config/firmware`, multipart field `firmware`; or CLI `firmware upgrade` from TFTP/HTTP) — flashes an image
with arbitrary changes to the kernel, rootfs, `switch_app` or web UI and obtains persistent root code execution on
the switch (C:H/I:H/A:H). The MD5 is public, so integrity holds only against accidental corruption; the RSA path
and the boot-time self-check (`firmware_init_os` → same `firmware_check`) give no protection. The stage-2 bootloader (`simg`) update function `firmware_update_stage2_bootloader` calls `mscc_vimage_stage2_check_tlv` (which likewise accepts unkeyed `sig_type == 1` MD5) followed by `firmware_check_bootloader_simg` (structural `simage_parse` only). The PR:H/7.2
score assumes only administrators can upgrade; if a lower-privileged role can, PR:L gives 8.8.
Statically, the base rootfs `/etc/shadow` contains an empty root password field (`root::`) alongside a serial getty,
so weak or blank console credentials would further lower the barrier to obtaining update privileges.

## Suggested Remediation

1. Remove the image-controlled algorithm selector: the verifier must mandate one asymmetric signature
   (RSA-PSS / ECDSA over SHA-256) covering the complete image, verified against a key baked into the
   immutable boot loader; reject signature type 1 and remove MD5 from the verification code.
2. Sign the official images with that key and apply the same mandatory check to every stage-2 TLV and to the
   RedBoot/stage-2 bootloader image.
3. Add a version/anti-rollback counter to the signed header, and set a unique non-empty root password (or disable
   the serial getty) so that the update permission is not obtainable with a blank credential.

## Emulation Verification

The unmodified vendor `/usr/bin/switch_app` binary was executed directly as the verifier inside a full-system QEMU
Malta guest (Debian `vmlinux-4.19.0-21-4kc-malta` kernel booting the vendor rootfs, `/sbin/init`, `/etc/inittab` and
`rcS`). A dependency-free mipsel shared object (`poc/fwcheck_preload.c`, soft-float ABI, raw syscalls only) is
`LD_PRELOAD`ed into `switch_app`; its constructor runs after the dynamic loader has relocated the vendor binary and
invokes `firmware_check()` @0x62d720 plus the two validation primitives by address, then exits with code 42 for
accepted and 43 for rejected. The vendor binary itself is unpatched.

```sh
python3 -I poc/emu/mkinitramfs.py _work _work/emu/system.cpio.gz --add=/b16/orig.mfi=... --add=/etc/init.d/rcS=<patched rcS> ...
python3 -I poc/emu/run_fullsystem.py _work/emu/system.cpio.gz _work/emu/run1 --timeout 150
#   qemu-system-mipsel -name B16-23-poc -M malta -cpu 24Kf -m 768 -accel tcg -display none -monitor none \
#     -serial stdio -no-reboot -nic none -kernel ~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta \
#     -initrd _work/emu/system.cpio.gz -append 'console=ttyS0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=2'
# guest (poc/emu/guest_fwcheck.sh): LD_PRELOAD=/b16/fwcheck_$t.so /usr/bin/switch_app   for t = orig forged forged_nostamp
```

Observed on the serial console (`emulation_evidence/fwcheck_fullsystem.console.log`):

| image | `firmware_check()` | `mscc_vimage_validate` | 4 stage-2 TLVs | exit |
|---|---|---|---|---|
| official `1.00.21.mfi` | `rc=0x00000000` (ACCEPTED) | 1 (valid) | valid | 42 |
| `forged.mfi` (kernel-region TLV `type=2` replaced, MD5 re-stamped) | **`rc=0x00000000` (ACCEPTED)** | 1 (valid) | valid | **42** |
| `forged_nostamp.mfi` (same replacement, original MD5 kept) | `rc=0xffe30017` (REJECTED) | 0 (invalid) | valid | 43 |

*Note on the guest console banner:* `mkinitramfs.py` injects the patched `rcS` directly into the test harness
initramfs (which prints `B16-23 PoC: tampered firmware running, uid=0, kernel=4.19.0-21-4kc-malta` during guest
startup); dynamic confirmation of the vulnerability specifically comes from `switch_app`'s `firmware_check()`
accepting `forged.mfi` (`rc=0`) and rejecting `forged_nostamp.mfi` (`rc=0xffe30017`).
![image](image/5_emulation.png)

Static findings versus observed behaviour:

| static finding (`switch_app` disassembly) | observed in the guest |
|---|---|
| signature type read from image+0x58; type 1 → MD5 → `memcmp`, no key | official image: `mscc_vimage_validate` = 1, `firmware_check` rc = 0 |
| every stage-2 TLV checked with MD5 taken from TLV+0x10 | 4/4 TLVs report valid for both accepted images |
| any content passes once the 16-byte MD5 is recomputed | `forged.mfi`: `firmware_check` rc = 0, exit 42 |
| digest mismatch → `Validation fails` → error code | `forged_nostamp.mfi`: `firmware_check` rc = 0xffe30017, exit 43 |

`bash poc/run_all.sh <zip> _work` reproduces the full chain from scratch in about 25 seconds and yields the same
three verdicts (`emulation_evidence/fwcheck_run_all.log`). The negative control confirms that the rejection of the
unmodified-digest sample is caused solely by the 16 digest bytes: with the MD5 recomputed, the identical tampered
payload passes. The `[bt]` / `No registration for module_id=28` lines in the raw log are vendor trace messages
emitted before trace modules are registered in `main()`. Running the verifier under the full-system kernel (rather
than qemu-user) ensures the MIPS kernel's unaligned-load fix-ups handle the non-4-byte-aligned stage-2 TLV offsets
present in the official image.

## References

- Firmware URL: https://downloads.trendnet.com/TEG-30102WS/firmware/FW_TEG-30102WS_v1(1.00.21).zip
- Firmware ID: B16-23
- PoC: `poc/mfi_tool.py` (parse/verify/forge), `poc/emu/` (full-system harness), `poc/disasm/` (listings),
  `emulation_evidence/fwcheck_*` (raw logs)
