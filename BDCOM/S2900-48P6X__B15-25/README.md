# BDCOM S2900-48P6X — Firmware update container lacks cryptographic signature (key-less CRC-32 / SHA-256 digests and magic-only CLI update checks)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `BD_3954_interAptiv_2.2.0F_103119.bin` (2.2.0F build 103119, model token `matrix-220F_3954_interAptiv`) |
| SHA-256 | `7c7516f75031822fcda64b19d5125b4d2c7d84de1f48cd029c4ddd7a89b64491` |
| Vendor | BDCOM (Shanghai Baud Data Communication) |
| Firmware ID | B15-25 |
| Report date | 2026-12-29 |

## Summary

The S2900-48P6X upgrade package is a proprietary `BDCO` container: a header, 57 RAR v3 chunks that expand to one
monolithic VxWorks 6.5 MIPS32 big-endian image, a TLV tail and a trailing SHA-256 hex digest. Nothing in the container
is cryptographically signed and no firmware-verification public key or certificate was found in the image. Its only
whole-image integrity fields are two key-less digests: a CRC-32 (poly `0xEDB88320`) stored in TLV `0xC` over
`file[0:0x6CA8AF]` and the plain SHA-256 of `file[0:0x6CAA47]`. Statically, the privileged CLI `update` module
(`0x80385ecc`, requiring `enable`) checks only the 4-byte `"BDCO"` magic in `update switch <file>` (`0x80386730`) and
performs no content check in `update bootrom` (`0x80385a2c`), while `littleVer`/`bigVer` are unreferenced. Unicorn
execution of `check_image()` (`0x80266044`) confirms that a TLV-edited prefix `file[0:0x6CA8BB]` is rejected (`rc = -4`)
only while TLV `0xC` is stale and is **accepted (`rc = 0`)** once recomputed; however, `check_image()` has no in-package
caller, and Web `/goform/UpdateFirmware` file handling, CLI `copy tftp/ftp` checks, flash writes, and reboot execution
were not dynamically executed (`partially_confirmed`).

## Vulnerability Details

### Container layout (file offsets, all big-endian)

| offset | content |
|---|---|
| `0x00` | `BDCO`, version 3, load = entry = `0x80010000`, packed size `0x693D77`, payload offset `0x2040`, version `2.2.0F`, build 2022-09 |
| `0x30` | 57 u32 sizes of RAR v3 chunks (sum `0x693D77`; each chunk length + CRC32 verified while unpacking) |
| `0x2040` | 57 RAR chunks → `firmware.bin`, 29,462,720 bytes, VxWorks 6.5 MIPS32 BE (no Linux rootfs) |
| `0x695DB7` | TLV `[u32 key][u32 len incl. header][value]`: key 1 (len `0x130`, factory config), key 2 (len `0x349C8`, address table), **key `0xC` (len `0xC`, stored CRC32)**, key `0xA` (len `0x8B`, update metadata), key `0xD` (len `0x101`, factory config) |
| `0x6CAA47` | last 64 bytes: lowercase hex SHA-256 of `file[0:0x6CAA47]` = `57173699…6652c1` |

Both integrity values were recomputed independently: `zlib.crc32(file[0:0x6CA8AF]) ^ 0xFFFFFFFF = f868cdb4` equals the
value stored in TLV `0xC`, and `hashlib.sha256(file[:0x6CAA47])` equals the trailer. There is no signature, public key or
certificate field anywhere in the container. The data covered by these digests includes the factory configuration
(`username admin password 0 admin`, `ip http server`) and the update metadata (`cmd=update switch`,
`BD_3954_interAptiv_2.2.0F_103119.bin=switch.bin`, `bigVer=2.2.0F`), all attacker-writable once the digests are redone.

![image](image/5.png)

### The image validator: `check_image(buf, len)` at `0x80266044` (flash offset `0x256044`)

It is the only routine found in the firmware that verifies a digest over the whole image. Its complete logic:

| address | check | return code |
|---|---|---|
| `0x8026608c` | `len < 0x2040` | 1 |
| `0x802660c8` – `0x802660d0` | `lui/ori 0x4244434F` ("BDCO") compared with `*(u32*)buf` | 2 |
| `0x802660e4` – `0x802660ec` | `buf[4]` (format version) must only be non-zero — no comparison, no anti-rollback | 3 |
| `0x80266120` – `0x80266200` | TLV walk from `buf[0x10] + buf[0x14]` (max 13 records); record missing/truncated → 4 / -2 / -3; stops at key `0xC` | |
| `0x80266224` | `stored = *(u32*)(TLV_0xC + 8)` | |
| `0x8026623c` | `jal 0x80260810`: `crc32(buf, len - 0xC)` | |
| `0x80266250` | `stored != crc32` → -4; otherwise | **0 (accept)** |

![image](image/1.png)

`crc32()` at `0x80260810` is the table-driven CRC-32 (init `0xFFFFFFFF`, table `0x81665E70`, standard polynomial
`0xEDB88320`, result returned without final xor). Its only inputs are the buffer and its length: no secret, no key.

The `update` command module (`0x80385ecc` – `0x803879ac`: `update bootrom`, `update switch <file>`, `update <member> switch`)
applies even less to a switch image. Its header reader (`0x80386730`) reads the first `0x2040` bytes of the file, compares
just the "BDCO" magic (`0x803867ec` – `0x803867f4`; otherwise it returns NULL at `0x803867fc`) and the caller continues to
the chunk reader `0x80265b40` (`0x8038685c`). The CRC computed afterwards (`0x803869c4` → `0x802608a4`, the incremental form
of the same key-less CRC-32 over 16 KiB pieces) is transfer bookkeeping for the stack members, not an authenticity check.

![image](image/2.png)

### Update entry points and what each one verifies

| entry point | preconditions | verification of the image | status of this statement |
|---|---|---|---|
| Web `POST /goform/UpdateFirmware` (multipart upload) | HTTP session (factory `admin`/`admin`, `ip http server` on by default) | form handler `0x81208718`, registered at `0x8123b814`, gated by login flag `0x81a34820`; the web module also carries the CLI template `update switch %s` (next to `/synchronize.asp`) | registration, login gate and template re-verified; processing of the uploaded file not traced |
| CLI `update switch <file>` / `update <member> switch` (`update` module `0x80385ecc`) | enable access | **magic only** (`0x803867ec`), then chunk reader; key-less per-piece CRC for transfer | re-verified statically |
| CLI `update bootrom` | enable access | no content check: bytes collected, then flash write `0x80343f88` (`0x80385a2c`, 2 tries), only the written length compared | re-verified statically |
| CLI `copy tftp://…` / `copy ftp://…` + `boot system flash:` + `reload` | enable access; cleartext TFTP/FTP | key-less CRC32 / SHA-256 at best | entry point from the original analysis; check not traced |

`check_image()` itself has **no caller inside the package** (neither `jal` nor a 32-bit pointer to `0x80266044`), so it
is reached from code outside the package (the BootROM) or is unused; with the whole file length it returns -4 even for the
untouched vendor image, i.e. it is meant for `file[0:0x6CA8BB]`. The package carries no signature, so none of these paths
can verify one; the strongest integrity test found in the firmware is the key-less CRC32 shown above, and the remaining
460 bytes (TLV `0xA`, TLV `0xD`, SHA-256 field) can only be covered by the plain SHA-256 trailer. No routine that compares that trailer was located in this image; `bin_sha`
("boot file is %s,it's sha value is: ") only displays it.

### Absence of authenticity checks

- Strings matching `signature verify|signed image|image sign|firmware sign`: none.
- `littleVer` / `bigVer` (the version fields of TLV `0xA`) occur 0 times in the firmware code: no version comparison, no downgrade protection.
- Public-key routines present in the image (`RSA_verify` ×4, `X509_verify_cert`, `ssh_rsa_verify` ×8) are library code of the bundled OpenSSL/SSH; the executed validator calls nothing but `memcpy` and `crc32`, and the container holds nothing they could verify.

## Proof of Concept

Scripts are in `poc/` (`bash poc/reproduce.sh <vendor.bin> <scratch_dir> [evidence_dir]`).

1. Unpack: `unpack_bdco.py` splits the 57 RAR chunks (`7z x -so`, length + CRC32 checked) into `firmware.bin` and the TLV tail.
2. Craft (`craft_images.py`): inside TLV 1 replace `username admin password 0 admin` with `username admin password 0 Pwn3d`
   (same length). `tampered_nocrc.bin` keeps the old CRC field; `tampered_recrc.bin` stores the recomputed
   `crc32_raw(file[0:0x6CA8AF])`. For the complete file the SHA-256 trailer is replaced by `sha256(file[:-64])`
   (`tampered_full_resigned.bin`, last 64 bytes `e28dabe5…1eeb28a`).
3. Candidate delivery paths (not executed end to end in emulation): run `update switch <file>` from an `enable` CLI
   session (statically verified to check only the `"BDCO"` magic), upload via `/goform/UpdateFirmware` behind HTTP login
   (the web module embeds `update switch %s`, though multipart file handling was not traced), or intercept an
   admin-initiated cleartext `copy tftp/ftp` transfer (whose `copy` check was not traced).
4. Note on scope of `craft_images.py`: the PoC script edits plaintext factory config inside TLV 1 rather than repacking
   the 57 RAR v3 chunks; statically, modifying `firmware.bin` would require rebuilding RAR v3 chunks, updating the
   chunk-size table at `0x30` and total packed size at `0x10`, and recomputing TLV `0xC` plus the trailing SHA-256.

Expected result of the vendor validator (step 2 of `reproduce.sh`, output in `poc/evidence/emu_run.log`):

| image | len argument | rc | meaning |
|---|---|---|---|
| `vendor_prefix.bin` (`file[0:0x6CA8BB]`) | 7,121,083 | 0 | accepted |
| `tampered_nocrc.bin` | 7,121,083 | -4 | CRC32 mismatch (`f868cdb4` stored vs `ed6abe94` computed) |
| `tampered_recrc.bin` | 7,121,083 | **0** | **accepted** (`ed6abe94` = `ed6abe94`) |
| `bad_magic_recrc.bin` / `zero_version_recrc.bin` / `no_crc_tlv.bin` / `short.bin` | — | 2 / 3 / 4 / 1 | rejected by format checks |
| `vendor_full.bin` (whole file) | 7,121,543 | -4 | CRC range `file[0:0x6CAA7B]` ≠ what TLV `0xC` holds |

![image](image/3_emulation.png)

## Emulation Verification

**Level 1 — full-system QEMU (attempted, not reaching the update path).** The IotAgentQemu harness refuses the payload
(`arch=unknown`, `outcome=UnsupportedArch`): there is no Linux rootfs, only a bare VxWorks image. The earlier full-system
runs recorded in `emulation_evidence/` boot the extracted image directly with
`qemu-system-mips -machine malta -cpu 24Kc -m 256M -icount shift=6,align=off,sleep=off -rtc clock=vm -kernel <image wrapped in an ELF loader> …`
(one VM at a time). The VxWorks kernel starts, but without the board's devices it prints
`Unsupport device ID, 0xffffff`, `bootrom_init failed,rc:-9.`, `System startup OK`, `product_info_init error`, takes a
breakpoint exception in the `root` task and stops in the reboot stub; three `GET /` probes through the forwarded port timed
out with 0 bytes. No web server, CLI or upgrade handler became reachable, so no PoC request could be sent end to end.

![image](image/4_emulation.png)

**Level 2 — function-level execution of the vendor validator (Unicorn 2.1.4, MIPS32 BE).** With `firmware.bin` mapped at
its runtime base `0x80010000` and each test image in a buffer, the unmodified code of `check_image()` (`0x80266044`),
`crc32()` (`0x80260810`) and the vendor `memcpy` runs; nothing is stubbed. The single deviation is the `lw` at
`0x80266224`, which reads the stored CRC from an unaligned offset (`buf+0x6CA8B7`): Unicorn aborts unaligned word loads,
so that one load is performed byte-wise by a hook. `emu_start()` is driven in instruction chunks (Unicorn 2.1.4 crashes on
an un-chunked run of this image). About 3.4 s and roughly 178 million instructions per CRC-protected image.

```sh
~/.conda/envs/iotverify/bin/python -I -u poc/emu_check_image.py <scratch>/payload/firmware.bin <scratch>/images \
    --json emu_results.json --full-with-prefix-len
```

Observed (`poc/evidence/emu_run.log`, `poc/evidence/emu_results.json`): `vendor_prefix.bin` → rc 0 with
`crc_range = file[0x0:0x6ca8af]` and `stored_crc = vendor_crc32 = f868cdb4`; `tampered_nocrc.bin` → rc -4 with
`f868cdb4` vs `ed6abe94`; `tampered_recrc.bin` → **rc 0 accepted** with `ed6abe94` = `ed6abe94`; bad magic → 2,
version 0 → 3, missing TLV `0xC` → 4, short → 1.

| claim (static) | emulation result |
|---|---|
| only magic / version≠0 / TLV layout / CRC32 are checked | confirmed: return codes 1, 2, 3, 4, -4 reproduced; call graph = memcpy + crc32 |
| CRC field is key-less and recomputable | confirmed: edited image + recomputed CRC → rc 0 |
| CRC covers `file[0:0x6CA8AF]` | confirmed: vendor `crc32` range and value equal `zlib` result |
| SHA-256 trailer is recomputable | computed with `hashlib` only; no vendor routine comparing it was found |
| web / TFTP / update / bootrom entry points accept such an image | **not verified dynamically** (no reachable service); `update` module read statically: magic only, bootrom no content check |

Not verified: the upload itself, the flash write, activation after `reload`, and execution of the modified firmware — no
hardware and no board model were available.

## Impact

Because the `BDCO` container carries no cryptographic signature and the statically verified CLI `update switch` /
`update bootrom` routines perform only a 4-byte `"BDCO"` magic test (or no content test at all), an attacker with
privileged management access (`enable` / administrator credentials, shipped as `admin`/`admin` in TLV 1) faces no
signature gate in the audited `update` module when staging modified firmware or downgrading (`littleVer`/`bigVer` are
unreferenced), subject to any untraced checks in external BootROM or file-upload routines. Primary CVSS: `6.8`
(`CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` — management VLAN `AV:A`, privileged `enable`/admin access `PR:H`).
If an on-path attacker on the management VLAN intercepts an administrator-initiated cleartext TFTP/FTP transfer and the
untraced `copy` path performs no check beyond the container's key-less CRC-32 / SHA-256 digests, the conditional MITM
vector is `7.1` (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).

## Suggested Remediation

1. Sign every release image with an offline vendor key (e.g. RSA-3072/ECDSA P-256 over the SHA-256 of `file[0:0x6CAA47]`) and verify the signature in the BootROM against a public key fused into the device before any CRC/TLV parsing; refuse unsigned images.
2. Verify the signature on every path — Web upload, `copy tftp/ftp`, file-syn push, `update bootrom` — over the exact bytes written to flash, and fail closed; keep the CRC32 only as a transport check.
3. Compare `bigVer`/`littleVer` against the running release in protected storage to prevent downgrades, stop shipping `admin/admin` with `ip http server` enabled, and offer the download over an authenticated channel.

## Verification notes

Everything was re-derived from the firmware file (read-only) with the scripts in `poc/`; the pre-existing
`emulation_evidence/` (Codex full-system record, 2026-12-28) was read and used as the Level 1 evidence.

- Confirmed: BDCO header and 57 RAR chunks; TLV tail; trailing SHA-256 = `sha256(file[:0x6CAA47])`; validator, CRC routine and
  table (standard polynomial); magic-only check in the `update` handler; bootrom write without content check; goform
  registration and login gate; factory configuration and update metadata strings.
- Corrected against the original analysis report:
  1. The stored value `f868cdb4` **was** reproduced (the report could not): it is `zlib.crc32(file[0:0x6CA8AF]) ^ 0xFFFFFFFF`, i.e. everything before TLV `0xC`, as the `crc32(buf, len - 0xC)` call at `0x8026623c` implies for `len = 0x6CA8BB`.
  2. Offsets: TLV `0xA` header is at `0x6CA8BB` (value at `0x6CA8C3`), not `0x6CA8C9`; TLV `0xD` header at `0x6CA946` (value at `0x6CA94E`), not `0x6CA94F`; the key-2 record is `0x349C8` bytes (its value starts with a nested `key 2, len 0x349C0` header).
  3. `check_image()` has no caller inside the package and rejects the complete vendor file (`len` = 7,121,543 → -4); it validates the first `0x6CA8BB` bytes. The report's statement that the Web/TFTP paths pass through this function is therefore not shown by the package — the conclusion (key-less CRC only) stands, but the per-entry-point checks were not traced.
  4. The magic-only check at `0x803867ec` belongs to the `update` command module (`0x80385ecc`, header reader `0x80386730`), not only to the stack push; the bootrom path writes the collected bytes without any content check.
  5. No routine comparing the SHA-256 trailer was located in this firmware (unlike the sibling BDCOM image of B14-15); it is reported as a plain digest by computation only.
- Not re-verified (taken from the original report): the TFTP/FTP `copy` check, the multipart write of the uploaded file, and whether `tftpdownload` is enabled by default.

## References

- Firmware URL: https://data.nag.ru/BDCOM%20switches/Firmware/BDCOM%20S2900-48P6X/BD_3954_interAptiv_2.2.0F_103119.bin
- Firmware ID: B15-25
- Evidence: `poc/evidence/` (static_verify.txt, check_disasm.txt, emu_run.log, emu_results.json, fullsystem_codex_evidence.txt), `emulation_evidence/README_run.md`
