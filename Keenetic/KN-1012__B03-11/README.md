# Keenetic KN-1012 — ECDSA firmware signature excludes the 60-byte ZNBG trailer (verification scope gap, impact unconfirmed)

| Field | Value |
|---|---|
| CVE ID | Pending (not requested — status `not_cve`, see Assessment) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | n/a (not CVE-worthy as shipped; no security impact demonstrated in `ndm` or flash path) |
| Affected firmware | KN-1012_stable_5.2.2_5.02.C.2.0-1.bin (KeeneticOS 5.02.C.2.0-1) |
| SHA-256 | f4459c24bbf10c71bd30fb01925b70853ff4b87ccf940aa78286c24a6fe7abda |
| Vendor | Keenetic |
| Firmware ID | B03-11 |
| Report date | 2026-12-28 |
| Status | not_cve |

## Summary

The KN-1012 firmware image is authenticated by an ECDSA signature (secp256k1, SHA-256) that covers the image body `[0, file_size - 60)` only. The trailing 60-byte `ZNBG` trailer — magic, firmware ID, a 48-byte model/version string and a CRC-32 — lies outside the signed range; the update stack checks it only with format checks and a CRC-32 of the body. We reproduced the device-side verification offline: the vendor signature validates over the reconstructed body, and rewriting the trailer's ID string leaves the signed digest unchanged. Inside the OS update stack (`ndm`) the trailer fields are validated but never consumed, and the install path we traced does not write the trailer to the flash partition, so no security impact could be demonstrated. The bootloader, the likely consumer of the trailer, is not part of the image.

## Vulnerability Details

### Image layout

| Offset | Content |
|---|---|
| 0x0 – 0x1CCB88 | U-Boot FIT image (kernel + FDT; `hash` nodes only, no `signature` node) |
| 0x1E0000 – 0x1E1180 | `TLV.NDM.` metadata segment (certificate chain, digest name, signature, block size, image size, pad byte, model / version / hardware ID) |
| 0x1E1180 – 0x200000 | 0xFF padding |
| 0x200000 – 0x1E4648D | SquashFS rootfs (xz, 128 KiB blocks, 2298 inodes) |
| 0x1E4648D – 0x1E60000 | zero padding |
| 0x1E60000 – 0x1E6003C | 60-byte `ZNBG` trailer: `"ZNBG"`, firmware ID `0x00801012`, `"KN-1012 5.02.C.2.0-1"` + NUL padding, CRC-32 `0x54a5c1c4` |

### What is signed

`ndm_fw_dump_` (`lib/libndmBase.so` 0x132ca0) decides the range. In file mode it takes the file size and subtracts the trailer size (`sub x21, x2, #0x3c` at 0x132cbc), requires the result to be a multiple of the block size (TLV tag 0x00010005 = 0x20000, otherwise error 903), scans every block for the `TLV.NDM.` segment and finally reads the 60-byte trailer. The trailer is checked for the magic `ZNBG`, a firmware ID that is not 0 / 0xFFFFFFFE / 0xFFFFFFFF, a non-empty ID string and a CRC-32 equal to the CRC-32 of the body — no cryptographic check. When the caller supplies a size (partition mode) the trailer is not read at all.

![image](image/3.png)

`ndm_fw_dump` (0x1345b0) performs the signature check: the certificate chain from TLV tag 0x00010002 is verified with `X509_verify_cert` against `/usr/share/sign-ca-certificates` (0x13583c), the 76-byte signature value (tag 0x00010004) is zeroed in place with `ndm_tlv_table_set` (0x135340), and `ndm_tlv_table_img_offs_crc` (0x20ea0) reports the segment CRC field at offset 8, length 4. The body is then hashed block by block with `EVP_DigestVerifyUpdate`; the block that holds the TLV segment is rebuilt as `blob[0:8] || 4 zero bytes || blob[12:0x1180] || 0xFF padding` (0x13543c–0x1354f8) and `EVP_DigestVerifyFinal` (0x135524) is called with the 71-byte DER signature.

![image](image/4.png)

### Where the scope is decided

At boot, `Core::FileSystem::Flash::Acquire` (`lib/libndmCorePack.so` 0x2a3a80) calls `CheckSignature__(ActiveSize() - TrailerSize())` (0x2a4794–0x2a47b8). `TrailerSize()` (0x34f960) returns the constant 60; `ActiveSize()` (0x354a10) is `roundup(squashfs bytes_used, 128 KiB) + 60 + backup partition size`. A failure marks the partition Broken (0x2a47d4).

![image](image/1.png)

At install time, `Core::System::Firmware::Close` (0x355d40) copies the 60 trailer bytes from the write buffer, checks the magic, compares the firmware ID with the hard-coded constant `0x00801012`, compares the CRC-32 of the written bytes with the inverted trailer CRC field and then calls `CheckSignature__(bytes written)` (0x356114) on the partition; a failure sets the object status to Broken. `CheckSignature__` (0x355940) reads the partition block device back and rejects every state except 0.

![image](image/2.png)

## Proof of Concept

`poc/verify_trailer_gap.py` re-implements the verification with the Python standard library; no code from the image is executed and no device or network is involved.

    python3 poc/verify_trailer_gap.py KN-1012_stable_5.2.2_5.02.C.2.0-1.bin

1. Parse the `TLV.NDM.` segment: certificate chain (tag 0x00010002), digest name (0x00010003 = `sha256`), signature (0x00010004 = 4-byte big-endian length + 71-byte DER).
2. Rebuild the signed stream as `ndm_fw_dump` does: 243 blocks of 0x20000 bytes; the block at 0x1E0000 is the TLV blob with the 76-byte signature value and the segment CRC field zeroed, followed by 0xFF padding.
3. SHA-256 of that stream is `deb48dc90a81745c11c985c6355304c0c1531676dfc3c794f52ff5980bfa75aa`; ECDSA verification against the leaf certificate key (`CN=Firmware Signing Certificate`) returns VALID.
4. Replace the trailer ID string with `KN-1012 9.99.C.9.9-9`; firmware ID and CRC field stay as they are because the trailer CRC covers the body only. All trailer checks of `ndm` still pass, the digest is unchanged and the signature still verifies.

![image](image/5.png)

## Emulation Verification

Static cryptographic re-verification only (`not_cve`): ECDSA (secp256k1/SHA-256) verification over the signed body `[0, 0x1E60000)` was reproduced offline (`poc/verify_trailer_gap.py`), confirming that `ndm` neither consumes the unsigned 60-byte `ZNBG` trailer for security decisions nor writes it to flash.

## Impact

What the scope gap allows: the 48-byte ID string (and the CRC field, which only has to match the CRC-32 of the body) of a legitimately signed image can be rewritten without invalidating the vendor signature; the firmware ID must stay `0x00801012` for `Firmware::Close` to accept the image.

What that achieves on the evidence available:

- Nothing inside `ndm`. The only readers of the 60 trailer bytes in the libraries examined are `Firmware::Close` and `ndm_fw_dump_` (file mode), both of which validate and discard them; the `ZNBG` constant is referenced exactly once, in `Close`. The ID string is not stored, displayed or compared with the signed TLV. Model, version and hardware-ID decisions use the signed TLV (tags 0x00000001 / 0x00000011 / 0x00000003; error strings `wrong TLV firmware ID`, `wrong device firmware`).
- The trailer is not written to the flash partition by the install path we traced: `SysFlush` (0x354f80) writes only full device buffers, and `Close` validates the trailer from the unflushed tail. The flash layout nevertheless reserves 60 bytes for it (`ActiveSize`), and the boot-time verification skips them.
- The bootloader (U-Boot) is not included in the image. Its use of the trailer — model check, version display, CRC-32 integrity, image selection — could not be analysed. If it makes a security decision from the trailer, the gap matters; otherwise there is no impact.

The provisional CVSS vector scores only the worst case in which a bootloader consumes the trailer: a network-reachable update path, high attack complexity, an authenticated upload, and an integrity impact limited to the trailer metadata.

## Assessment

The scope gap is real and cryptographically confirmed, but no security impact is demonstrated: the unauthenticated bytes carry only redundant metadata that the OS update stack does not consume, and the update chain is otherwise sound in the paths examined (the signature is verified on the written partition at install and on every boot; `CheckSignature__` has exactly two callers; every state except 0 is rejected; a failure marks the partition Broken). We do not recommend filing a CVE on the current evidence (`status: needs_review`); the finding would become relevant only if the bootloader is shown to make a security decision from the trailer.

## Suggested Remediation

1. Include the trailer in the signed range, or remove it and let the bootloader derive model and version from the signed TLV.
2. Keep every model / version / anti-rollback decision on the signed TLV values, and have the bootloader verify the same ECDSA signature instead of the trailer CRC-32.
3. Hardening: `ndm_fw_dump` does not check certificate validity — the leaf signing certificate expired on 2023-11-17 and is still accepted.

## References

- Firmware URL: https://osvault.keenetic.net/KN-1012/5.02/KN-1012_stable_5.2.2_5.02.C.2.0-1.bin
- Firmware ID: B03-11
- Rootfs trust anchor: `usr/share/sign-ca-certificates/4096-KNT-root-ca.crt` (`CN=Keenetic Ltd, Root CA`, 2017-04-27 .. 2037-04-22)

## Verification notes

Everything below was re-verified against the firmware file (SHA-256 above) by static analysis only. Screenshots were rendered from this firmware's rootfs with `tools/shot/shot.py`.

Confirmed from the earlier analysis report (`analysis_batch_03/runs/B03-11/report.md`):

- `TrailerSize()` = 60 (0x34f960); `CheckSignature__` (0x355940) called from `Flash::Acquire` (0x2a47b8) with `ActiveSize - TrailerSize` and from `Firmware::Close` (0x356114).
- `ndm_fw_dump_` `sub x21, x2, #0x3c` (0x132cbc); `EVP_DigestVerifyInit/Update/Final` at 0x135200 / 0x1353e0 / 0x1354b0–0x1354f8 / 0x135524; `X509_verify_cert` at 0x13583c; `ndm_tlv_table_img_offs_crc` returns (8, 4).
- No certificate validity check in `ndm_fw_dump`; the kernel FIT has no `signature` node.

Differences and corrections:

1. **Signing curve**: secp256k1 with explicit ECParameters (p = 2^256 - 2^32 - 977, a = 0, b = 7), not NIST P-256. OpenSSL 3.5.5 refuses the chain with `error 94 ... Certificate public key has explicit ECC parameters`.
2. **Signature reproduction**: the earlier report stated that 50+ reconstruction attempts failed. The verification succeeds with the scheme the code implements (step 2 above); the whole TLV blob after the signature value must be kept, because it carries model, version and hardware ID.
3. **Signed range**: `[0, 0x1E60000)` is now confirmed cryptographically, not only by code reading.
4. **Trailer on flash**: the earlier report states that the trailer is written to and resides in flash. The install path traced here does not write it (see Impact).
5. **Firmware-ID check**: `Close` compares the trailer firmware ID with the hard-coded constant `0x00801012`, not with the TLV value.
6. **Unpacking**: `unsquashfs` is not installed on this server; the earlier report says it was used. The rootfs was re-extracted with a standard-library reader. It is a SquashFS 4.0 image with two deviations from the standard on-disk format: basic directory inodes are 32 bytes (`start_block`, `nlink`, 16-bit `file_size`, 16-bit `offset`, `parent_inode`) and directory `file_size` includes 3 padding bytes; some inodes span metadata blocks.
7. **TLV encoding**: tags and lengths are big-endian; the signature TLV value is 76 bytes; segment CRC `0x9dc0c767` = CRC-32 of the segment with the CRC field zeroed; trailer CRC `0x54a5c1c4` = ~CRC-32(body).

Not verified: bootloader behaviour, other firmware versions, dynamic behaviour.
