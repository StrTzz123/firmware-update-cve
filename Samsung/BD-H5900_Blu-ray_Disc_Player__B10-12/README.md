# Samsung BD-H5900 (B-HM60BSPWWB-1016.3) — `.RUF` firmware verification function (`sub_82CE34`) relies on a key-less trailer MD5 without cryptographic signature checks

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 6.6 `CVSS:3.1/AV:P/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `B-HM60BSPWWB-1016.3.zip` -> `B-HM60BSPWWB-1016.3.RUF` (version 1016.3, 2017-09-14; `TARGET_IC_INFO MT8560`, `SAMSUNG_2K13`) |
| SHA-256 | zip `2b97ed6753dc506d2b87f3a7a1b725ce4cc3186fa30207d368fdc3d52dc2960b`; .RUF `c68c58d0319f210bd311356d746fc46f5992da11f1addfef2a733440d74fc221` |
| Vendor | Samsung |
| Firmware ID | B10-12 |
| Report date | 2026-12-29 |

## CVE Submission Summary
Samsung BD-H5900 firmware 1016.3 verifies `.RUF` update packages in `/usr/local/bin/bdpprog` using only an unkeyed MD5 digest stored inside the package's own trailer, alongside an embedded `XoRS/SRoX` XOR checksum and clear-text model tags. An attacker who can deliver a USB update can modify unencrypted firmware regions (SquashFS rootfs, kernel `uImage`, or U-Boot), recompute the public checksums without any secret key, and pass the `.RUF` digest verifier. Running the unmodified vendor function `sub_82CE34` under `qemu-arm` confirmed that a rootfs-tampered image with a recomputed trailer MD5 returns `1` (accept).
- **Affected Product & Firmware:** Samsung BD-H5900 Blu-ray Disc Player, `B-HM60BSPWWB-1016.3` (`B-HM60BSPWWB-1016.3.RUF`, MTK MT8560)
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature); CWE-345 (Insufficient Verification of Data Authenticity) — CVSS 3.1 **6.6** (`CVSS:3.1/AV:P/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:H`)
- **Vulnerable Component / Function:** `<UPG>` `.RUF` verifier `sub_82CE34` (`0x82CE34-0x82D008`) in `/usr/local/bin/bdpprog`
- **Attack Vector & Preconditions:** Physical USB update (`AV:P`, user interaction required); attacker recomputes trailer MD5 and `XoRS` checksum and keeps the encrypted first-stage loader and clear-text platform tags intact. Upper USB/UI caller chain into `sub_82CE34` was not exhaustively traced (`partially_confirmed`).
- **Confirmed Impact:** Acceptance of tampered firmware by the vendor digest function, enabling persistent unauthorized firmware modification and code execution on the player (C:H/I:H/A:H) if reached by the update flow.

## Summary
Within the `<UPG>` module of `/usr/local/bin/bdpprog` (14.9 MB stripped ARM EABI5 main application), the `.RUF` integrity check function `sub_82CE34` (`0x82CE34-0x82D008`) validates an update image (`110,615,050` bytes) solely against an unkeyed MD5 digest **stored inside the trailer of the file itself** (`CHECKSUM_HEADER <32 hex> CHECKSUM_TAIL`, the last 60 bytes), comparing it with `MD5(file[0 : offset(CHECKSUM_HEADER)))`. The adjacent `<UPG>` helpers inspected in `0x82C58C-0x82CDE6` likewise check only an embedded 4-byte `XoRS/SRoX` checksum read from the package, plain-text `MT8560` / `SAMSUNG_2K13` trailer tags, and a version number parsed from the file name. Executing unmodified `sub_82CE34` under `qemu-arm` confirms that modifying the SquashFS rootfs region and recomputing the trailer MD5 returns `1` (match), whereas leaving the trailer unchanged returns `0` (mismatch).

*Evidence scope (`partially_confirmed`):* `sub_82CE34` and the adjacent `<UPG>` helper routines (`0x82C58C-0x82D008`), plus string/header checks of the unencrypted U-Boot/uImage regions, contain no asymmetric signature or keyed MAC. However, upper-level UI/USB/OTN caller chains into `sub_82CE34`, complete call-graph exclusion of `bdpprog`'s OpenSSL `RSA_*`/`SHA1` imports across all update branches, and the encrypted 66,944-byte first-stage SoC loader at offset `0x0` were not exhaustively traced end-to-end. Even leaving the encrypted first-stage loader untouched, modifying the unencrypted U-Boot, kernel `uImage`, or SquashFS rootfs regions requires no secret to pass `sub_82CE34`.

## Vulnerability Details

### Package layout (offsets in `B-HM60BSPWWB-1016.3.RUF`, re-measured in this pass)

| Offset | Content |
|---|---|
| 0x00000000 | First-stage loader (`66,944` B, high-entropy/SoC-encrypted per initial triage; not modifiable without SoC ROM key, not re-analysed here) |
| 0x00010580 | MTK loader + U-Boot 2009.08 (`U-Boot 2009.08 (Aug 14 2017 - 11:24:01)` @0x539C8); env `upg_usb_path=UPG` @0x64D79; `[appendXOR] last u4XorChecksum = 0x%08x !!` @0x5BF74, `[UPG] xor checksume unmatch, xor checksume cal by upg = 0x%X, xor checksume from be = 0x%X` @0x5BFA6 |
| 0x00068210 | uImage (magic 0x27051956, dcrc 0xED9CA6E4 = CRC32 of the 1,531,716-byte zImage at 0x68250) — CRC32 only |
| 0x003C5BF0 | SquashFS 4.0 (gzip) rootfs -> `/usr/local/bin/bdpprog` |
| 0x0687D8C0 | `XoRS` / `SRoX` tags (0x687D8C0, 0x687D8C8), `PACKIN_DATA_TABLE_HEADER` @0x687D8D0 (`DVD.bin`, FE/ODD firmware) |
| 0x0697D946 | `BINARY_INFO_HEADER ... BINARY_INFO_TAIL`, `TARGET_IC_INFO_HEAD MT8560 TARGET_IC_INFO_TAIL`, `TARGET_BRANCH_INFO_HEAD SAMSUNG_2K13 TARGET_BRANCH_INFO_TAIL` (clear text) |
| 0x0697D9CE | `CHECKSUM_HEADER 8243c6bf79b99c65ba652fd00e6de0dc CHECKSUM_TAIL` — 60 bytes, end of file (0x697DA0A) |

`md5(RUF[0:0x697D9CE])` = `8243c6bf...e6de0dc` = the shipped value, i.e. the reference digest travels in the trailer of the file being checked. The `0x36DD8` region of the image carries a second `SRoX ... XoRS` pair (bytes at `0x36DE0`: `F7 CB F3 07`).

### Verified `.RUF` digest function — `sub_82CE34` in `bdpprog` (0x82CE34-0x82D008, Thumb; file SHA-256 `409d91c9...acea5`)

1. `fopen(path,"rb")`, `fseek(END)`, `ftell`, `fseek(size-10000)`, `malloc(10000)`, `fread` of the **last 10,000 bytes**.
2. In that buffer `memcmp(...,"CHECKSUM_HEADER",15)` and `memcmp(...,"CHECKSUM_TAIL",13)` (0x82CEB0 / 0x82CEC4); the bytes between
   the two tags are `memcpy`'d out (0x82CF06) and logged as `get binary md5 checksum value: %s`.
3. `MD5_Init` -> `MD5_Update` over `file[0 : hdr_index + size - 10000)` in 10,000-byte chunks -> `MD5_Final` -> `%02x` string.
4. String compare of the computed and extracted digests (0x82CFC4): equal -> **return 1**; different -> **return 0**;
   tags not found -> `binary check sum value not found!`, **return -2**; `fopen`/`fread` failure -> **return -1**.

![image](image/1.png)

![image](image/2.png)

No key or device secret enters `sub_82CE34`: it calls only `fopen/fseek/ftell/fread/malloc/free/memcmp/memcpy/MD5_Init/MD5_Update/MD5_Final/fclose/snprintf/strncat` (via PLT, using the firmware's `libcrypto.so.0.9.8` at PLT `0x2D6E0`/`0x2CA50`/`0x2D20C`) plus internal string/logging helpers.

### Adjacent `<UPG>` gates inspected (`0x82C58C-0x82CDE6`) and static scope limits

| Function | VA | What it does |
|---|---|---|
| `upg_get_binary_custom_checksum_value` | 0x82CAAC-0x82CC0E | reads the last 10 MB, locates tags `XoRS`/`SRoX` (pool 0x82CC44/0x82CC48), copies the <=4 bytes delimited by them into a `uint32` (`get binary checksum : %x`) — read from the package itself |
| `upg_verify_binary_platform_info` | 0x82CC5C-0x82CDE6 | `memcmp` of `BINARY_INFO_HEADER/TAIL`, `MT8560` (pool 0x82CE24) and `SAMSUNG_2K13` (0x82CE28) against the clear-text trailer |
| version gate (`search_samsung_upgrade_file` 0x82C58C...) | atoi @0x82C7F4 / 0x82C848, compare helper 0x82C97C-0x82CA7C | version parsed from the **file name**; `0000.0` = "upgrade always" (0x82CA3A); upper bound 999 (literal 0x3E7 @0x82CAA0); `<upg/mtk71572> b_upgrade_switch_open, upgrade mpeg no version limit` (pool 0x82CAA8) |

U-Boot strings (`[0x10580, 0x68210)`) show an XOR checksum comparison (`xor checksume cal by upg ... from be`) and contain no `rsa`, `ecdsa`, `sha*`, `x509`, `certificate`, or `hmac` strings (`poc/emu/evidence/misc_check.txt`), and the kernel `uImage` carries only CRC32 headers. However, three boundaries remain open to instruction-level call-graph tracing: (1) the exact upper-level USB/UI/OTN callers of `sub_82CE34` and any sibling steps between `sub_82CE34` and U-Boot/NAND flashing; (2) full cross-reference verification confirming that none of `bdpprog`'s OpenSSL `RSA_*`/`SHA1`/`EVP_VerifyFinal` imports (attributed in the initial triage to AACS/BD+/BD-J/OTN) are reachable along an update branch; and (3) the encrypted 66,944-byte first-stage loader at `0x00000000-0x00010580`.

## Proof of Concept
To demonstrate that `sub_82CE34` accepts an unencrypted rootfs modification without any secret key:

1. `unzip B-HM60BSPWWB-1016.3.zip` -> `B-HM60BSPWWB-1016.3.RUF`.
2. `python3 -I poc/tamper_ruf.py B-HM60BSPWWB-1016.3.RUF <dir>`: flips one SquashFS rootfs byte at `0x2000000` (`0xD2` -> `0x92`, leaving the encrypted first-stage loader untouched) and emits `tampered_no_md5.RUF` (trailer untouched) and `tampered_remd5.RUF` (trailer rewritten to `md5(file[0:0x697D9CE])` = `8f01dc1f0ad4b5089606f8c429952a9b`).
3. Execute unmodified `sub_82CE34` under `qemu-arm` (see Emulation Verification): `tampered_no_md5.RUF` -> `0` (mismatch), `tampered_remd5.RUF` -> `1` (match).
4. An end-to-end USB update package keeps the encrypted first-stage loader intact, rebuilds SquashFS / uImage, updates any affected `XoRS/SRoX` XOR checksum word as well as the trailer MD5, and uses a higher `<model>-<major>.<minor>.RUF` filename.

![image](image/3.png)

## Impact
Subject to the upper caller chain noted above, absence of cryptographic signature verification on `.RUF` packages allows an attacker with physical USB delivery (`AV:P/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:H`, **6.6**) — or network delivery if the OTN transport/server trust were bypassed (`AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`, **8.1**) — to modify unencrypted firmware components (such as the SquashFS rootfs, kernel `uImage`, or U-Boot, while preserving the encrypted 66,944-byte first-stage loader), recompute the `XoRS` checksum and trailer MD5, and achieve persistent code execution on the player. Separately, static disassembly of the panel MCU (`micom`) path (`search_micom_upgrade_file` `0x751C48-0x751D7E`, `micom_upgrade` `0x751E0C-0x751F26`) found no digest check at all before writing to `/proc/micom/micom_upgrade_interface`.

## Suggested Remediation
1. Sign the entire `.RUF` package (including trailer metadata) with an asymmetric signature (e.g., RSA-PSS or Ed25519) verified against a hardware/bootloader-anchored public key before any NAND write; do not use an embedded MD5 or `XoRS` checksum for authenticity.
2. Bind firmware version, target IC, and model metadata inside the signed manifest rather than trusting the file name or clear-text trailer.
3. Require cryptographic signature verification on sub-firmware images (`DVD.bin`, `micom` binary) prior to driver flashing.

## Emulation Verification
**Function-level execution under `qemu-arm` (`poc/emu/evidence/l2_run.txt`).** `sub_82CE34` is executed unmodified from the real `bdpprog` with the firmware's own `ld-linux.so.3` (glibc 2.12.2) and `libcrypto.so.0.9.8`. The entry-patch harness `poc/emu/make_harness.py` modifies only `e_entry` and 47 bytes at `0x82C97C` (`adr r0,path; blx sub_82CE34; and r0,#0xff; bx exit@plt`), asserting `0x82CE34..0x82D00A` byte-identical, inside an isolated user/PID/mount namespace (`unshare -Urmnpf --kill-child=SIGKILL` + `poc/emu/jail_run.py`):

```
bash poc/emu/run_l2.sh <rootfs> <rootfs>/usr/local/bin/bdpprog <image dir> <work dir>
```

| Image | md5 of the image | digest in trailer | `sub_82CE34` | Meaning |
|---|---|---|---|---|
| `original.RUF` | `8243c6bf...e6de0dc` | `8243c6bf...e6de0dc` | **1** | digest match |
| `tampered_no_md5.RUF` | `8f01dc1f...952a9b` | `8243c6bf...e6de0dc` | **0** | digest mismatch |
| `tampered_remd5.RUF` | `8f01dc1f...952a9b` | `8f01dc1f...952a9b` | **1** | **modified image matches recomputed trailer** |
| `no_marker.RUF` (first 1 MiB) | — | none | **254** (-2) | control: tags not found |
| no file | — | — | **255** (-1) | control: open failure |

![image](image/4_emulation.png)

Harness setup outside `sub_82CE34`: `libaacs.so`/`libbdplus.so` (dangling symlinks into an encrypted partition absent from `.RUF`) are satisfied with stand-in DSOs so `ld.so` loads `bdpprog`, and `/dev/kmem` is a sparse file for `libskmem.so`'s constructor. The verdict is observed directly from `sub_82CE34`'s integer return value (`1` / `0` / `-2` / `-1`).

**Full-system QEMU boot (`emulation_evidence/`).** Booting the vendor rootfs with `vmlinuz-6.1.0-50-armmp` reaches SysV runlevel 3, starting `ipcd`, `netinfd`, and `dialserver`, with DIAL `/dd.xml` on TCP 35633 returning `HTTP/1.1 200 OK`.

![image](image/5_fullsystem.png)

| Claim | Dynamic / static status |
|---|---|
| `sub_82CE34` compares `MD5(prefix)` only against the file's own trailer digest | **Confirmed dynamically** (`orig -> 1`, `tampered -> 0`, `tampered+re-MD5 -> 1`, controls `254`/`255`) |
| Adjacent `<UPG>` helpers (`0x82C58C-0x82CDE6`) check only embedded `XoRS`, clear-text tags, and filename version | **Confirmed statically** by disassembly |

## References
- Firmware URL: https://downloadcenter.samsung.com/content/FM/201711/20171101211329071/B-HM60BSPWWB-1016.3.zip
- Firmware ID: B10-12
- Local evidence: `poc/` (`tamper_ruf.py`, emulation harness, disassembly and transcripts in `poc/emu/evidence/`), `emulation_evidence/`
