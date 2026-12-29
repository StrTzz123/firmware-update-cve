# Swann NHD-876 — Firmware update has no signature verification: images are accepted on a plain MD5 whose expected value comes from the attacker (SD card `Flash.md5`, or a digest inside the image), and the bootloader can be replaced

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (SD-card path: physical, no credential; see Impact for the network paths) |
| Affected firmware | `Flash_NHD-876_SD1FM1WL0RB0SR0P-SWANN_NHD-v01.00.230109.1501.img` (v01.00.230109.1501, OEM board `ANLIAN-FH8856`, Fullhan FH8856, RT-Thread 2.1.0, SDK `FH_RT_V1.3.1_20190125`) |
| SHA-256 | `0e27dd35860dad7ec9c029a025d47d3e17f26ffb646c506de07e4a8a33f679a9` |
| Vendor | Swann (OEM: Shenzhen Anlian / Fullhan SDK) |
| Firmware ID | B07-10 |
| Report date | 2026-12-29 |

## Summary

The NHD-876 firmware is an 8 MiB full-flash image whose application (`rtthread.bin`, a flat ARM/RT-Thread image at `0xA0000000`, no symbols) upgrades the device from a network upload ("noodles" TCP
protocol / ONVIF), an SD card, U-Boot or a cloud server. None of these paths verifies a signature or any other secret-bound value: the application compares a **plain MD5** whose expected value is
supplied by whoever provides the image — the text of `/sd/upgrade/Flash.md5` on the same SD card, or 16 digest bytes stored inside the image header itself — and for a raw `Flash.img` the comparison is
**skipped entirely when `Flash.md5` is missing**. U-Boot offers CRC-32 checks only. An attacker who can reach any update entry (physical: SD card or U-Boot console/TFTP; network: upgrade command, if
its preceding login is absent or bypassed) therefore installs arbitrary firmware, including older versions and a modified bootloader (`uboot_en` on the SD card adds the `uboot` and `bootstrap`
partitions `0x440`, while the network upgrade command adds `0x440` when `0xA0107B08()` returns non-zero or `METHOD=all` ORs in `0x800444`).

## Vulnerability Details

### 1. Where the checks live

`poc/unpack_fw.py` parses the `2BL*` header (partition table at `0x100`, 0x40-byte entries `name[0x18]` + 10 u32 `{0,0,size,flash_offset,load1,load2,flag,crc32,0,0}`) and the CIMG containers: the
`kernel` partition (flash `0x90000`) holds a raw 0x33000-byte part plus an LZO-compressed part that decodes to 0x250000 bytes; together they form `rtthread.bin` (`0xA0000000..0xA0283000`); the `app`
partition (flash `0x2C0000`) is a JFFS2 volume with the web UI and config files. Function names below are the vendor's own `__FUNCTION__` strings used in its log lines; file offsets are those of
`rtthread.bin` (address − `0xA0000000`). `poc/disasm.py <rtthread.bin> <start> <end>` reproduces every listing.

### 2. Network upload: `ut_fwimg_upgrade_check_buffer()` (0xA0164830)

`noodles_cmd_upgrade()` (0xA00E30CC) receives the image into a buffer, then calls `ut_fwimg_upgrade_check_buffer(buf, &mask)` at 0xA00E31A4. If the first word is the pmg magic `0x20150422`, the whole
check is an MD5 over `buf + hdr[+4]` for `hdr[+8]` bytes (both taken from the unauthenticated header) compared with the 16 bytes at `hdr+0x14` — i.e. with a digest shipped inside the image:

![image](image/1.png)

On success it only compares the image header with the flash header of the running system (`_ut_fwimg_upgrade_check_img_same`, 0xA01635FC: product number, image version, partition names and offsets)
and returns 0; the caller then answers `<UPGRADE_ACK>Burn</UPGRADE_ACK>` (0xA00E31B0) and calls `ut_fwimg_upgrade(buf, mask | 0x80000000, 2)` at 0xA00E3224. A mismatch makes it print `Invalid upgrade
image data: verify md5(...) != buffer md5(...)` and return −1 (`upgrade file invalid`, `<UPGRADE_ACK>Err:Image</UPGRADE_ACK>` at 0xA00E326C). The partition mask starts at `0x45011` (0xA00E30DC; note `0x45011 & 0x440 == 0`, so the initial mask does **not** include `uboot` `0x40` or `bootstrap` `0x400`),
and gains `uboot`/`bootstrap` (`0x440`) either when `METHOD` is `all` (which ORs in `0x800444` at `0xA00E3130-0xA00E3134`) or conditionally when `0xA0107B08()` returns non-zero (`0xA00E313C-0xA00E314C`).

### 3. SD card: `apl_sd_upgrade()` (0xA010A7CC) and `ut_fwimg_verify_image_file()` (0xA0164FB0)

![image](image/2.png)

With `/sd/upgrade/Flash.img` present, the code reads up to 35 bytes of `/sd/upgrade/Flash.md5` (0xA010A838-0xA010A840), starts from mask `0x1011`, adds `0x440` if `/sd/upgrade/uboot_en` exists
(0xA010A8B4-0xA010A8D0; a file `/sd/upgrade/opt` containing `anyway` forces the upgrade regardless of the version) and passes the MD5 text as the second argument:

![image](image/3.png)

* `strlen(md5_text) <= 0` returns **1 ("ok") without hashing anything** (0xA0164FE0-0xA0164FEC) — a missing or empty
  `Flash.md5` disables the check. Because the reader zeroes the buffer when the file cannot be opened, this is the default
  behaviour for a card that only holds `Flash.img`.
* Otherwise `md5_file()` (0xA015F494, the vendor's MD5 over the whole file) is hex-encoded and `strcmp`'d with the text
  (0xA0164FF8-0xA0165018). Both operands belong to the attacker.
* 0xA01647D4 (no name string in the image; called `ut_fwimg_check_image_file` here) then compares the image header
  with the current flash contents (no MD5, no authenticity) and `ut_fwimg_upgrade(path, mask, 1)` (0xA010A92C) erases and writes the selected partitions.

Mask bits, taken from the vendor's size routine at 0xA016495C (`poc/evidence/disasm_upgrade_mask_bits.txt`): `0x1` app, `0x4` data, `0x10` kernel, `0x1000` rtt-arc, `0x40` uboot, `0x100` uboot-env,
`0x400` bootstrap. The SD default `0x1011` therefore covers app + kernel + rtt-arc, and `uboot_en` adds uboot + bootstrap.

### 4. No cryptographic verification anywhere

In `rtthread.bin` the patterns `rsa`, `sha1`, `sha256`, `x509`, `ecdsa`, `signature`, `public key` and `cert` have 0 hits; the only `md5` strings are the upgrade checks above and `md5-sess` (HTTP
digest login). In U-Boot 2010.06 (`U-Boot 2010.06-dirty (Sep 24 2019 - 10:56:47)`, flash `0x20000`) the `upgrade` command loads `fatload mmc 0 %x upgrade/Flash.img` or `tftp %x %s` (variables
`update_ipaddr`, `update_serverip`) and knows only `CRC32`, `Bad Data CRC` and `verify flash image OK/fail` (`poc/evidence/uboot_upgrade_strings.txt`). The other entries found in the first analysis
(ONVIF `soap_FirmwareUpgrade`/`StartFirmwareUpgrade`, cloud host `cloud.ygtek.cn`) were not re-analysed here; no signature code exists that they could call.

### 5. Secondary observation (not part of this report's claim)

`config/self.crt` + `config/self.key` in the app partition are a self-signed RSA-2048 **placeholder test certificate** (`O=Example.com, OU=Development, CN=localhost, Seattle`, serial
`D5439C603BC04DAE`, valid 2015-10-29 to 2025-10-26, `CA:TRUE`, expired). The same private key ships in every unit of this firmware, but no code in the image references the files (0 hits for
`self.crt`/`self.key` and for X.509 strings in bootstrap, U-Boot, rtt-arc and `rtthread.bin`), so its use as a "device TLS identity" could not be established (see Verification notes). The application
also contains the hard-coded FTP credential `ftp://pub:pub181225@ftp.ygtek.com.cn/plugins/yare.exe` (0xA007A8E8) and the cloud host `cloud.ygtek.cn` (0xA007A854):
`poc/evidence/hardcoded_key_and_credentials.txt`.

## Proof of Concept

Scripts are in `poc/` (usage in `poc/README.md`); nothing was run against a real device.

1. `python3 -I poc/unpack_fw.py <Flash_...img> <out>` — unpacks the image (`poc/evidence/unpack_fw.txt`).
2. Forge a full-flash image: take the stock file and change what should be changed (the PoC renames the RT-Thread banner
   string at flash `0xB9208`, 5 bytes, and sets the crc32 field of the `kernel` partition entry to a new value, 4 bytes, so
   the partition is selected). Put it on an SD card as `/sd/upgrade/Flash.img`, optionally with `/sd/upgrade/Flash.md5`
   containing its MD5, and optionally an empty `/sd/upgrade/uboot_en` to replace U-Boot/bootstrap too. Insert the card
   and power-cycle the device.
3. Network form: wrap the same image as a pmg container — 0x400-byte header `{0x20150422, 0x400, payload_len, 0}` with
   `MD5(payload)` at offset `0x14` (verified dynamically at `ut_fwimg_upgrade_check_buffer` in Unicorn; if delivered over a live `noodles_cmd_upgrade` socket, static disassembly at `0xA00E31B0` shows the handler would reply
   `<UPGRADE_ACK>Burn</UPGRADE_ACK>` and invoke `ut_fwimg_upgrade`, e.g. with `METHOD=all` to include `0x440`).

## Emulation Verification

**Full-system QEMU (Level 1) — attempted, does not reach the upgrade service.** The firmware is an RT-Thread flat image
without a Linux rootfs, so `emu_boot_probe.py --rootfs <jffs2> --probe "GET /"` returns `outcome: UnsupportedArch`. An earlier emulation pass (`emulation_evidence/`: `README_run.md`, `commands.sh`,
`console.log`, `manual.json`) booted the image with a custom TCG plugin for the FH8856 peripherals: the RT-Thread banner, `Mount app done!`, lwIP 2.0.2 and DHCP (10.0.2.15) appear, then `!!!!! No
sensor` … `Open file fail: /app/rsc/ipc_def_db.txt` … `Restarting system...`. Nineteen `GET /` probes over three runs received no HTTP byte, so no update request could be sent to a running system.

**Function-level emulation (Level 2, Unicorn 2.x, ARM) — vendor code executed, confirmed.** `poc/emu_fwimg_check.py`
maps the real `rtthread.bin` at `0xA0000000` (plus zeroed `.bss` up to `0xA03418C0`) and calls the vendor functions with forged inputs. Only routines that need a live kernel, flash or file system are
stubbed: `rt_malloc` (0xA0004034), `rt_free` (0xA0004418), `rt_kprintf` (0xA0006878, text captured), `fopen`/`fread`/`fclose` (0xA025D384/0xA025D6A4/0xA025CAAC, served from a dictionary of files
standing in for the SD card), `ut_fwimg_read_imginfo` (0xA016336C, returns the 0x400-byte header of the stock image as "current flash") and `get_mtd_info` (0xA01662E8, base offsets from the stock
partition table). All header parsing, MD5, `memcmp` and `strcmp` code is the vendor's, unmodified.

```
python3 -I poc/emu_fwimg_check.py <rtthread.bin> Flash_NHD-876_SD1FM1WL0RB0SR0P-...img   # full log: poc/evidence/emu_fwimg_check.txt
```

Network path (`ut_fwimg_upgrade_check_buffer`): the forged pmg container (stock image with 9 bytes changed, digest recomputed with `hashlib.md5`) is **accepted**; the same container with one payload
byte flipped is rejected:

![image](image/4_emulation.png)

SD-card path (`ut_fwimg_verify_image_file`, then `ut_fwimg_check_image_file`): the forged `Flash.img` is accepted with the attacker's `Flash.md5` (return 0) and with **no** `Flash.md5` at all (return
1, nothing hashed); it is rejected only when the card still carries the vendor's original digest. The vendor's MD5 equals `hashlib.md5` of the same file (`405b076c692d202290e88f20c0a492fe`), so the
digest is reproducible by anyone:

![image](image/5_emulation.png)

| Claim | Static evidence | Dynamic evidence |
|---|---|---|
| pmg upload checked by MD5 against a digest inside the image | disassembly 0xA01648A4-0xA01648DC (image 1) | forged container returns 0, "Verify pmg format image file md5 ok"; stale digest returns −1 |
| SD `Flash.img` checked against the `Flash.md5` text | disassembly 0xA0164FF8-0xA0165018 (image 3) | attacker digest → 0, vendor digest → −1 with "verify md5 fail" |
| Missing/empty `Flash.md5` skips the check | disassembly 0xA0164FE0-0xA0164FEC (image 3) | empty text → returns 1 |
| Header comparison is a product/layout check only | `_ut_fwimg_upgrade_check_img_same` 0xA01635FC | forged and stock images both return 0; random bytes return −1 |
| `uboot`/`bootstrap` can be selected | mask bits at 0xA016495C, callers 0xA010A8D0 / 0xA00E30DC | not executed (flash writes need hardware) |

Not verified: authentication required before the network `UPGRADE` command (its listening port and any session/login handling were not identified; the first 0x180 bytes of `noodles_cmd_upgrade`,
0xA00E30CC-0xA00E3248, contain no credential check), the ONVIF and cloud paths, `ut_fwimg_verify_pmg_file()` (0xA016452C, SD-card pmg files), the U-Boot `upgrade` implementation beyond its strings,
the actual flash write and the boot of a forged image, and the `METHOD`/`CHECKSTATUS` semantics.

## Verification notes

Everything above was re-derived from the firmware file (read-only) on the server; the earlier analysis was used as a map.

* **Corrected:** `ut_fwimg_verify_image_file` is at **0xA0164FB0**, not 0xA01647D4. 0xA01647D4 is the header-versus-flash
  comparison (no MD5), and there is no "global expected MD5 stored at 0xA0164FB0" — the expected digest is the function's
  second argument, i.e. the `Flash.md5` text.
* **Added:** an empty or missing `Flash.md5` disables the MD5 comparison for a raw `Flash.img`; the pmg branch never
  validates `hdr[+4] == 0x400` (the MD5 window is `buf + hdr[+4]`, length `hdr[+8]`, while the flash header is read from
  `buf + 0x400`); the network command's default mask `0x45011` (`0x45011 & 0x440 == 0`) excludes `uboot`/`bootstrap` by default and adds them (`0x440`) via `METHOD=all` (`| 0x800444`) or when `0xA0107B08()` returns non-zero;
  the partition-bit mapping of the upgrade mask.
* **Corrected:** `config/self.crt`/`self.key` are a generic placeholder test certificate (O=Example.com, CN=localhost,
  expired 2025-10-26), not a vendor device identity, and nothing in the image references them. The earlier statement that
  the key can be used for man-in-the-middle or impersonation is therefore **not supported** by this firmware and the item is
  not counted as part of this CVE (CWE-321 would need proof that the key is used).
* Confirmed: the hard-coded FTP credential (exact address 0xA007A8E8), `cloud.ygtek.cn` (0xA007A854), the partition table
  and sizes, the LZO container (10 blocks, Adler-32 verified), the U-Boot strings, the absence of RSA/SHA/X.509 in the
  application image, and all function addresses quoted in the text.
* Minor: a 2BL table entry is `name[0x18]` followed by ten words, with `size` at +0x20 and `crc32` at +0x34.

## Impact

Anyone who can hand the device an image — through the SD card slot (no credential of any kind), or over the network if the upgrade command is reachable — installs firmware of their choice: persistent
code execution on the NVR, with full access to every camera stream and credential stored on it, old (vulnerable) versions (no anti-rollback), and with `uboot_en` a modified bootloader that survives
later "official" updates. `ut_fwimg_upgrade()` rewrites whole partitions, so a wrong image bricks the device (availability). The CVSS vector above scores the SD-card path (AV:P). If the network
command turns out to need no login, the same impact is `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (9.8); with a normal user login it would be `PR:L` (8.8).

## Suggested Remediation

1. Sign every upgrade image (for example an RSA-2048/3072 or ECDSA P-256 signature over the SHA-256 of the complete
   flash image or of each partition) and verify it in `ut_fwimg_upgrade()` and in U-Boot against a public key stored in
   the bootloader before any erase; keep MD5 at most as a transport check.
2. Remove the "empty `Flash.md5`" shortcut and never take the expected digest from the same medium as the image.
3. Refuse to update `bootstrap`/`uboot` from the SD card and the network command unless that part is signed, add an
   anti-rollback counter, and delete the unused sample certificate/private key and the hard-coded FTP account from the image.

## References

- Firmware URL: https://www.dropbox.com/scl/fi/1qomi6blryujihi837n1w/Flash_NHD-876_SD1FM1WL0RB0SR0P-SWANN_NHD-v01.00.230109.1501.img?rlkey=ggtri6a8wt6yo65azf42icero&dl=1
- Firmware ID: B07-10
- Vendor log strings naming the code: `ut_fwimg_upgrade_check_buffer`, `ut_fwimg_verify_image_file`, `apl_sd_upgrade`, `noodles_cmd_upgrade`
- PoC and raw evidence: `poc/` (`poc/README.md`, `poc/evidence/`, screenshot specs in `poc/shots/`), full-system logs in `emulation_evidence/`
