# Lantronix G520 — Firmware signature does not cover the header field that decides what is written to flash (verified bytes ≠ written bytes)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 5.5 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:N/I:L/A:H` |
| Affected firmware | G520_2.7.0.0R30.signed.rom (version 2.7.0.0 R30) |
| SHA-256 | c7189ab198d1550c2eb9598518ab8bc9c8d0ee0eb1de0b1f962d0fb3d58509e4 |
| Vendor | Lantronix |
| Product | G520 (product code `U1`, OpenWrt / ARM926EJ-S) |
| Firmware ID | B02-18 |
| Report date | 2026-12-28 |

## Summary

The G520 firmware image is a vendor-specific `NUEVO-2` container holding two independently signed segments, a kernel and a UBIFS root filesystem. Each segment is a 256-byte header followed by content. The ECDSA-P256 signature covers a SHA-256 digest of the content bytes only; the header is protected by nothing but a keyless 32-bit checksum. The header field at offset 0xDC (file offset 220) is the split point that `/sbin/flash_fw.sh` uses to decide how many bytes go to the kernel partition and where the root filesystem volume starts, and the verifier never reads it. An attacker who can hand a firmware image to any update entry point can change that field, recompute the keyless checksum and obtain an image that passes every verification step although the bytes written to flash are not the bytes that were verified. The statically derived consequence on a unit with a provisioned secure element is a bricked device; in addition, units whose product configuration lacks the `tpm` feature skip signature verification altogether.

## Vulnerability Details

### Image layout

| Segment | Header offset | Content range | Content length `hdr[0x38]` | Type `hdr[0x18]` |
|---|---|---|---|---|
| 0 – kernel (ARM zImage + FDT) | 0x000000 | [0x000100, 0x329E3A) | 0x329D3A | 4 |
| 1 – rootfs (UBIFS, 362 LEBs of 126,976 B) | 0x329E3A | [0x329F3A, 0x2EFFF3A) | 0x2BD6000 | 16 |

Header fields, big-endian: `0x00` magic `NUEVO-2\0`; `0x08` format version (1); `0x0C` header length (256); `0x10` header checksum; `0x18` segment type; `0x1C` mangle/seed (0); `0x24` version string `R30`; `0x28` product code `U1`; `0x38`/`0x3C` content length; `0x40` load address `0x20008000`; `0x44`/`0x48` CRC32; `0x98` signature flag (1); `0x9C`–`0xDB` 64-byte ECDSA signature; `0xDC` total segment length (hdr0: `0x329E3A`, hdr1: 0).

### What is verified

Every update entry point — LuCI web upload (`flash.js:25,651`), `sysupgrade` on the shell (also accepts `http://`/`https://` URLs, `sysupgrade:327-333`), the `dota.sh` OTA job, the `ltrx_mach10` cloud agent for `NUEVO-2` payloads, and USB/SD media (`fw_flash_from_storage.sh:126`) — ends in the same chain:

`/sbin/sysupgrade:414` → `/usr/libexec/validate_firmware_image:57` → `/lib/upgrade/platform.sh:36` → `/bin/is_ltrx_image_valid -pU1 -s <image>`

`is_ltrx_image_valid` is a stripped ARM ELF (13,428 bytes). Its `_verify_file` routine (0x10cec) walks the file segment by segment and, per segment:

1. reads 256 header bytes into a stack buffer at `sp+252` (0x10e00);
2. checks `strncmp(hdr, "NUEVO-2", 7)` (0x10e9c), `hdr[0x08] == 1` (0x10eb4), `hdr[0x0C] == 256` (0x10ed0) and `hdr[0x1C] == 0` (0x10eec);
3. checks the header checksum (0x10f04–0x10fa8): a 64-bit sum of the 64 big-endian words of the header with the checksum field zeroed, carry folded back, result inverted. No key and no secret are involved;
4. compares the product code at `hdr+0x28` with `U1` (0x10fd8–0x11004) and rejects `hdr[0x98] == 0` ("ERROR: Image is not signed", 0x11024);
5. hashes exactly the content bytes `[pos+256, pos+256+hdr[0x38])` with SHA-256 (0x11090–0x110e0) and calls `ltrx_tpm_verify_signature(slot, digest, 32, hdr+0x9C, 64, &verified)` (0x1115c–0x1117c), which reaches `atcab_verify_extern` in `libsecurity.so.0.0` (0x6dd8); the public key lives in the ATECC secure element.

![image](image/2.png)

![image](image/3.png)

The header buffer is accessed only at `sp+0x104`, `sp+0x108`, `sp+0x10c`, `sp+0x114`, `sp+0x118`, `sp+0x134` and `sp+0x194`, i.e. `hdr+0x08`, `0x0C`, `0x10`, `0x18`, `0x1C`, `0x38` and `0x98`, plus the magic, the product code and the signature. `hdr+0xDC`, `hdr+0x40`, `hdr+0x44` and `hdr+0x48` are never read, and no header byte is part of a digest.

### What is written

After validation `/sbin/sysupgrade` hands the image to `/lib/upgrade/do_stage2`, which calls `/sbin/flash_fw.sh` (line 11) and then reboots unconditionally (lines 17–18). `flash_fw.sh` verifies nothing and takes its geometry from the header:

- `flash_fw.sh:20` — `kromsz` = big-endian u32 at file offset 220, i.e. `hdr0[0xDC]`;
- `flash_fw.sh:25,28` — `mtd erase /dev/mtd9`, then `dd bs=$kromsz count=1 | mtd write - /dev/mtd9`: the kernel partition receives `file[0, kromsz)`;
- `flash_fw.sh:32` — `rootsz` = big-endian u32 at file offset `kromsz+56`;
- `flash_fw.sh:60,69` — `ubimkvol -t static -s $rootsz`, then `dd skip=$((kromsz+256)) | ubiupdatevol -s $rootsz`: the rootfs volume receives `file[kromsz+256, kromsz+256+rootsz)`;
- `flash_fw.sh:102-110` — the 256 bytes at `file[0]` and at `file[kromsz]` are base64-encoded into the U-Boot environment as `kernel_single_header` and `rootfs_single_header`.

![image](image/1.png)

`/sbin/sysupgrade` reads the same two fields before validation (lines 369 and 397) but only checks that they are greater than 0 and smaller than the file size (lines 370, 378, 390, 398, 406). Nothing checks `hdr0[0xDC] == 256 + hdr0[0x38]`, nothing checks that a valid header starts at `kromsz`, and nothing checks `rootsz == hdr1[0x38]`. `--force` cannot be used to skip validation (`sysupgrade:58-59` hard-codes `FORCE=0`), so the signature check cannot be switched off — but it does not constrain the split either.

![image](image/4.png)

### The gap

| Object | Covered by ECDSA | Actually written |
|---|---|---|
| kernel content | `file[0x100, 0x329E3A)` | mtd9 = `file[0, hdr0[0xDC])` |
| rootfs content | `file[0x329F3A, 0x2EFFF3A)` | rootfs volume = `file[hdr0[0xDC]+256, hdr0[0xDC]+256+rootsz)` |
| both 256-byte headers | no (keyless checksum only) | mtd9 prefix and two U-Boot environment variables |

In a genuine image `hdr0[0xDC]` happens to equal `256 + hdr0[0x38]`, so the verified content and the written content coincide — but that equality is a property of the vendor's build, not something any code enforces. Since the keyless checksum can be recomputed by anyone and the field is not part of the signed digest, the split can be moved without invalidating the signature.

### Additional observation — units without the TPM feature accept unsigned images

`main` calls `ltrx_tpm_enabled()` (0x10ad0); the library returns 1 only if the feature string in the factory `prod_config` MTD partition contains `tpm` (`libsecurity.so.0.0`, 0x5c18). When it returns 0, `_verify_file` skips the signature-flag test, the digest and the ECDSA call (`cmp r8, #0` at 0x1100c, 0x110c4, 0x110f0), yet the `verified` byte at `sp+63` has already been set to 1 when the header checksum passed (0x10fd0: `strb r12, [sp, #0x3f]`). The function therefore returns `*result = 1` (0x11214–0x11220, 0x11394) and `main` exits 0, i.e. "valid" (0x10b44–0x10b4c). On such a unit any file with a well-formed header (magic, version, length, keyless checksum, product code `U1`) is accepted as firmware without any signature check. The `prod_config` partition is not part of the ROM, so this report cannot say which shipped configurations are affected.

## Proof of Concept

`poc/tamper_demo.py` builds the tampered image offline and re-runs every check the device performs. It needs no key and touches no device:

```
python3 poc/tamper_demo.py G520_2.7.0.0R30.signed.rom tampered.rom
```

1. `hdr0[0xDC]` is changed from `0x329E3A` to `0x329E32` (file offset 220).
2. `hdr1[0x30]`, an unused header word, is set to `0x200000`; with the new `kromsz` this is the word `flash_fw.sh:32` reads as `rootsz` (offset `kromsz+56`).
3. The two keyless header checksums are recomputed. Nothing else changes: 4 of 49,282,874 bytes differ, all inside the two headers. The tampered file's SHA-256 is `3e702d0172cd5b745a161274be43cfed7208811f50b4c99d353ee2bbf29eae75`.

![image](image/5.png)

All seven header checks of the verifier and all five sanity checks of `sysupgrade` pass, and both segments present exactly the same (digest, signature) pairs as the genuine image, so the ECDSA result on a provisioned unit equals that of the genuine image. `flash_fw.sh` then installs:

- mtd9 = `file[0, 0x329E32)` — the kernel image is 8 bytes short;
- rootfs volume = `file[0x329F32, 0x529F32)` — starts 8 bytes before the UBIFS superblock and is 2 MiB instead of 43.8 MiB;
- `rootfs_single_header` = `file[0x329E32, 0x329F32)`.

The `mount` of the new rootfs fails (`flash_fw.sh:73`, `exit 1`); `do_stage2` ignores the exit status and reboots (lines 11–18). Feeding `tampered.rom` to any entry point (LuCI "Backup / Flash Firmware", `sysupgrade tampered.rom`, the OTA job, the cloud agent, USB/SD) is therefore enough. This was verified statically only; no device was flashed.

## Emulation Verification

**Level:** full-system QEMU (Level 1). **Target:** the vendor root filesystem of this ROM (UBIFS segment 1, ARM EABI5 / musl OpenWrt userland of the ARM926EJ-S based G520), booted with the generic ARM `virt` kernel `vmlinuz-6.1.0-50-armmp`. **Result:** the static conclusion is confirmed — the tampered image is accepted by the vendor's own update-validation chain, and the bytes `/sbin/flash_fw.sh` writes are not the bytes the signature covers.

### What was run

```sh
# host: build the tampered image (4 header bytes changed, keyless checksums recomputed)
python3 poc/tamper_demo.py G520_2.7.0.0R30.signed.rom tampered.rom        # sha256 3e702d01…ae75
# host: unpack the signed rootfs segment and boot it with the IotAgentQemu live harness
dd if=G520_2.7.0.0R30.signed.rom of=rootfs.ubifs bs=4096 iflag=skip_bytes,count_bytes skip=$((0x329F3A)) count=$((0x2BD6000))
ubireader_extract_files -e 126976 -o rootfs_extract rootfs.ubifs
python3 ~/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py --rootfs rootfs_extract --probe "GET /"
#   qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512 -kernel vmlinuz-6.1.0-50-armmp -initrd <initramfs from rootfs_extract>
#   -> {"arch": "armel", "outcome": "ReachOK", "boot_s": 29.5}, GET / -> 200 OK (LuCI landing page)
# guest: image served from the host over the QEMU user network (192.168.0.2 = host)
wget -q -O /tmp/tampered.rom http://192.168.0.2:18718/tampered.rom
/bin/is_ltrx_image_valid -v -pU1 -s /tmp/tampered.rom
/usr/libexec/validate_firmware_image /tmp/tampered.rom
/sbin/sysupgrade -T /tmp/tampered.rom
LD_PRELOAD=/tmp/tpm_shim.so /bin/is_ltrx_image_valid -v -pU1 -s /tmp/tampered.rom
PATH=/tmp/stub:$PATH /sbin/flash_fw.sh /tmp/tampered.rom
```

`qemu-arm` user-mode emulation was tried first, but the host's QEMU 10.2.1 exits with status 1 and no message before the guest program starts (it stops right after reading `/proc/sys/vm/mmap_min_addr`), so every vendor binary was executed inside the full-system guest.

### Observed (real captured output)

1. **The vendor validation chain accepts the tampered image.** `/bin/is_ltrx_image_valid` prints `yes` and exits 0, `/usr/libexec/validate_firmware_image` returns `"valid": true`, and `/sbin/sysupgrade -T` (the real update entry point, test mode) exits 0 — the image would be flashed. The genuine image gives the same results.

![image](image/6_emulation.png)

2. **The signature check sees exactly the genuine inputs.** The VM has no secure element, so as shipped `ltrx_tpm_enabled()` returns 0 and the signature step is skipped (the fail-open branch described above). To exercise the signature path, a small freestanding ARM `LD_PRELOAD` stand-in answers the three `libsecurity` entry points the verifier calls: `ltrx_tpm_enabled()` → 1, `ltrx_tpm_verification_slot_get()` → slot 12, and `ltrx_tpm_verify_signature()` → `verified = 1` **iff** the (digest, signature) pair it is handed equals a pair of the genuine vendor image. With this stand-in the verifier computes, for the tampered image, digest `258935c0…8983` for segment 0 and `0d105a29…d391` for segment 1 — the same two digests and the same two 64-byte signatures as for the genuine image — and reports `yes`, exit 0. A real ECDSA verification is a function of exactly these inputs (digest, signature, key), so a provisioned unit verifies the tampered image exactly as it verifies the genuine one. Two controls show that the check discriminates: one kernel content byte flipped (headers untouched) gives digest `bd02667f…7542` → `verified=0` → exit 1, and a broken header checksum gives `ERROR: Bad checksum.` → exit 1.

3. **The bytes written are not the bytes verified.** The VM has no MTD/UBI devices, so `/sbin/flash_fw.sh` was run as a dry run with logging sinks (`mtd`, `ubiupdatevol`, `mount`, `fw_setenv`, …) first in `PATH`; the script itself, its header arithmetic and its `dd` ranges are the vendor's. For the tampered image it derives `kromsz = 3317298` (0x329E32) and `rootsz = 2097152` (0x200000) from the unsigned header: `/dev/mtd9` receives the 256-byte header plus 3,317,042 of the 3,317,050 signed kernel bytes (8 bytes are cut off), and the rootfs volume receives 2,097,152 bytes starting 8 bytes before the UBIFS superblock (first 16 bytes `00000000 00000000 31181006 53473f73`, SHA-256 `3b5dfff7…c8ca`). The logging `mount` sink reports that the volume no longer starts with the UBIFS magic, and the script exits 1. For the genuine image the same run writes 45,965,312 bytes whose SHA-256 `0d105a29…d391` is exactly the signed digest of segment 1.

![image](image/7_emulation.png)

The screenshots are excerpts of the captured session log (command lines prefixed with `guest$`, output lines verbatim). Scratch material (extracted rootfs, images, driver, stand-in) lived in `report_dir/_work/emu/` and was deleted after the run.

### Comparison with the static conclusion

| Static claim | Emulation |
|---|---|
| The tampered image passes all verifier and `sysupgrade` checks | **Confirmed** (live vendor binaries: `yes` / `"valid": true` / `sysupgrade -T` exit 0) |
| The tampered image presents the same (digest, signature) pairs as the genuine image | **Confirmed** (the vendor verifier itself computed them; both equal the genuine pairs) |
| `flash_fw.sh` writes a truncated kernel and a misaligned 2 MiB rootfs | **Confirmed** (dry run: 3,317,298 / 2,097,152 bytes, mount fails, exit 1) |
| Units without the `tpm` feature accept unsigned images | **Confirmed as behaviour** (the VM has no secure element: both images are accepted after the keyless header checks only) |
| The device does not come back after the reboot | **Not verified** — no flash device exists in the VM and nothing was written; this remains a derived consequence |

**Not executed:** the ATECC ECDSA verification itself (the public key is not in the ROM; the stand-in decides on identity of the (digest, signature) pair, which is the input a real check consumes), the physical flash write, and U-Boot's handling of `kernel_single_header` / `rootfs_single_header`. In the VM `/proc/device-tree/lantronix/product_id` does not exist, so `sysupgrade`'s `NUEVO-2` magic pre-check is skipped there; the tampered image carries the genuine magic anyway.

## Impact

- **Persistent denial of service (derived by static analysis):** the kernel partition is erased and rewritten with a truncated image, the rootfs volume is erased and filled with a misaligned image, and the device reboots. The unit does not come back up and needs physical recovery.
- **Integrity of boot metadata:** the attacker-chosen 256-byte header (every field the verifier does not constrain, including the load address at `0x40`) is written to the kernel partition and to the U-Boot environment (`kernel_single_header`). How U-Boot consumes these variables cannot be determined from the ROM; if it trusts the load address or length in the header, the impact would exceed denial of service.
- **Attacker model:** anyone who can supply an image to an update entry point — an authenticated administrator (LuCI, SSH), a compromised OTA/cloud update channel, or someone with access to the USB/SD slot. The CVSS vector assumes the administrator; an attacker who can inject the image into the OTA channel without device credentials scores higher (PR:N → 8.1).

## Suggested Remediation

1. Sign the header together with the content: compute the digest over the 256-byte header (signature field zeroed) followed by the content, or add an authenticated manifest that binds `kromsz`, `rootsz`, segment type and load address to the signed digest.
2. Derive the flash geometry only from verified values: require `hdr0[0xDC] == 256 + hdr0[0x38]`, read `rootsz` from the header at the verified segment boundary, reject any mismatch in `sysupgrade` before validation and again in `flash_fw.sh`, and abort without rebooting when `flash_fw.sh` fails.
3. Fail closed when no verification key is available: a header-only check must not be reported as "valid" when `ltrx_tpm_enabled()` is 0.

## Verification notes

- The ROM (49,282,874 bytes, SHA-256 as above) was re-parsed read-only and the UBIFS rootfs was re-extracted with a small custom Python extractor into a scratch directory that was deleted afterwards. The node layout of this image differs from mainline UBIFS (eight zero bytes after the key, data-node keys of the form `(1 << 29) | block`, inode mode at +104, directory entry name at +56, data payload at +48, raw deflate payloads); the extracted file sizes match the earlier analysis (`sysupgrade` 18,127 B, `flash_fw.sh` 3,838 B, `is_ltrx_image_valid` 13,428 B).
- Both keyless header checksums (0xFBA84150, 0x8DFCEB7B) and both content digests (`258935c0…`, `0d105a29…`) were reproduced from the ROM.
- Every line number and address cited above was read from the extracted files or from `llvm-objdump` output. The two IDA Hex-Rays pseudocode screenshots show `_verify_file` (`sub_10CEC` at 0x10cec): header checks and the keyless checksum setting `verified` (`v56`) before product/signature checks, then content-only SHA-256 hashing, the ECDSA call, and the no-TPM skip path.
- ECDSA was not executed because the public key is inside the secure element. The claim is limited to the fact that the tampered image presents the same (digest, signature) pairs as the genuine one.
- Not verifiable from the ROM: U-Boot's handling of the two header variables, the contents of the `prod_config` partition, and whether shipped units have the `tpm` feature.
- Differences to earlier internal reports: (a) `is_ltrx_image_valid` is invoked at `platform.sh:36` (first report: 42–44); (b) both earlier reports describe the no-TPM branch as fail-closed ("`verified` stays 0, image rejected") — the disassembly shows `verified` is set to 1 at 0x10fd0 before the TPM-dependent code, so that branch is fail-open (see above); (c) the line numbers of the recheck report (`flash_fw.sh:20/25–28/32/60/68–69/102–110`, `sysupgrade:369–413/414/58–59`, `do_stage2:11/15–19`) and its `tampered.rom` SHA-256 were reproduced exactly; (d) the "fwtool layer" remark of the first report (`ucert` absent, `fwtool.sh:4-9` returns 0) was confirmed but is not part of this issue.
- Related weaknesses seen during verification, not part of this report: `ltrx_mach10` installs cloud-delivered zip payloads with `opkg install *.ipk` without any signature check (string at 0x251f8; `/etc/opkg.conf` has `option check_signature` without a value); there is no anti-rollback in `sysupgrade` or `is_ltrx_image_valid` (`dota.sh:531` sets `forceupgrade=1`); `sysupgrade:335-349,474-487` validates a path and copies the file later (TOCTOU, local root only).

## References

- Firmware URL: https://ts.lantronix.com/ftp/G520/G527/2.7.0.0R30/G520_2.7.0.0R30.signed.rom
- Firmware ID: B02-18
