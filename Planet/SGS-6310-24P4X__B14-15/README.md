# Planet SGS-6310-24P4X — the firmware-upgrade "signature" is a keyless SHA-256 stored inside the image: attacker-modified firmware passes the upgrade check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity or Authenticity Check); secondary CWE-798 (Use of Hard-coded, Default Credentials) |
| CVSS 3.1 | 8.8 High `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (factory-default device: built-in `admin/admin`, HTTP on). With a changed admin password: 6.8 Medium `AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW-SGS-6310-24P4X_2.2.0F_118865.zip` → `SGS-6310-24P4X_2.2.0F_118865.bin` (version 2.2.0F, build 118865, 2023-10) |
| SHA-256 | `02928bf61895784a099c0e92e59c62494f3c613c34cb3f57723350f9b0b55206` (zip) / `1e2a62c93d345094ca6361c3e8e6a497423f0e31bc2c9434498bd1200be170fe` (.bin) |
| Vendor | Planet Technology (BDCOM "matrix" platform: MIPS32 big-endian, VxWorks 6.5) |
| Firmware ID | B14-15 |
| Report date | 2026-12-28 |

## CVE Submission Summary

The firmware upgrade verifier authenticates images only with a keyless SHA-256 digest stored in the last 64 bytes of the uploaded file itself, allowing anyone able to upload firmware to craft an accepted, attacker-modified image. Factory-default configuration ships `admin/admin` with HTTP enabled, making the upgrade path reachable by an adjacent unauthenticated attacker.

- **Affected Product & Firmware:** Planet SGS-6310-24P4X, firmware `2.2.0F` build `118865` (`FW-SGS-6310-24P4X_2.2.0F_118865.zip`), BDCOM "matrix" platform (MIPS32 big-endian, VxWorks 6.5).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity or Authenticity Check); secondary CWE-798 (Use of Hard-coded, Default Credentials). CVSS 3.1: 8.8 High (`CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `check()` at `0x8028921c` and `sha_tail()` at `0x80288f68`, called by HTTP `POST /goform/UpdateFirmware` (`0x810E2330`), `copy tftp:/ftp:`, and the TFTP server.
- **Attack Vector & Preconditions:** Adjacent network access to the management interface; unauthenticated on factory-default units via built-in `admin/admin` and HTTP server (admin credentials otherwise required).
- **Confirmed Impact:** Attacker-modified images with a recomputed trailing SHA-256 pass verification (`rc=0`) in the unmodified vendor code under Unicorn, enabling persistent firmware compromise or device denial of service after installation and reboot.

## Summary

Every firmware image given to the switch (Web UI `POST /goform/UpdateFirmware`, `copy tftp:/ftp:`, the device's
TFTP server) is validated by one function, `check()` at `0x8028921c`, which only verifies a `"BDCO"` magic, a
minimum size, a model string inside the image and a SHA-256 digest that is **stored in the last 64 bytes of the
uploaded file itself**. There is no digital signature and no secret on the device side, so whoever can upload a file
can produce an image that passes: modify it, recompute the digest, append it. The image also ships the factory
configuration `username admin password 0 admin` and `ip http server`, so on an unprovisioned device any adjacent
attacker has the admin session needed to reach the upgrade function. Executing the vendor's unmodified check code
under Unicorn accepted an attacker-modified image (`rc=0`) and rejected it only when the carried digest was stale.

## Vulnerability Details

**Container layout** (offsets in the `.bin`, all fields big-endian): `0x00` magic `"BDCO"`, `0x08` load/entry
`0x80010000`, `0x10` packed size `0x6A5616`, `0x14` payload offset `0x2040`, `0x18` version `2.2.0F`; from `0x30`
the compressed sizes of 54 RAR archives (53 × 512 KiB + 320,768 B = 28,108,032-byte flash image); from `0x6A7656`
a TLV tail (`u32 key`, `u32 len`, value) and, as the **last 64 bytes, the ASCII-hex SHA-256 of everything before it**:

| TLV | file offset | content |
|---|---|---|
| `0x1` | `0x6A7656` | default config: `aaa authentication enable default none`, `username admin password 0 admin`, `ip http server`, `snmp-server community 0 nmscloud RW` |
| `0xA` | `0x6D9FC7` | `key=matrix-220F_2928E_MIPS34KC`, `littleVer=118865`, `bigVer=2.2.0F`, `cmd=update switch` |
| `0xD` | `0x6DA050` | default config: `username admin password 0 admin`, `aaa authentication enable default none`, `ip address 192.168.0.1 255.255.0.0`, `ip http server` |
| — | `0x6DA165` | `22a01af2ae8d7d646569bc747f5d44707fbba729f2a8d4d343bcc1bd86591e6f` = `SHA256(file[0:0x6DA165])` |

![image](image/3.png)

**The check.** `check(buf, size)` at `0x8028921c` (flash offset `0x27921C`) is called from the tftp-server/copy
module (`0x80DCA23C`, `0x80DD14D8`, `0x80DD37D8`, `0x80DD99B4`) and from the HTTP upload handler (`0x810E2330`).
Reconstructed from the disassembly (capstone, no source available):

```c
int check(void *buf, int size) {                       /* 0x8028921c */
    if (!buf) return -1;
    if (size <= 0x1FFFFF) return -2;                   /* "TFTP:len too short to be a bin"        */
    if (*(u32 *)buf != 0x4244434F) return -3;          /* "BDCO" -> "TFTP:IOS siganature is wrong" */
    off = buf->packed_size + buf->payload_off;         /* first TLV of the tail                    */
    for (left = 13; ; off += hdr.len) {
        if (--left == -1) return -5;                   /* "TFTP:not find aux ver info"             */
        if (!(off < size)) return -4;
        memcpy(&hdr, buf + off, 8);                    /* u32 key, u32 len (len includes header)   */
        if (hdr.key == 0xA) { aux = buf + off + 8; break; }
    }
    memcpy(local, aux, 0x80); local[0x7F] = 0;
    p = strstr(local, "2928E_MIPS34KC");               /* model token compiled into this firmware  */
    if (!p) return -6;                                 /* "TFTP:ios is not to be used the equipment" */
    if ((q = strstr(p + 1, "2928E_MIPS34KC")) != 0) p = q;
    if (p[14] != '\r' && p[14] != '\n' && p[14] != '_') return -7;
    if (!sha_tail(buf, size)) return -8;               /* "TFTP:ios SHA256 fignermark is mismatch" */
    return 0;
}
```

![image](image/1.png)

`sha_tail()` at `0x80288f68` is the only integrity test: the last 64 bytes must be lower-case hex, then the vendor's
OpenSSL `SHA256()` (`0x80F144E0`) is run over `size - 0x40` bytes, formatted with `sprintf("%02x")` and compared
with `strcmp()` against those trailing bytes — `return strcmp(stored, hex) == 0;` — so both operands come from the
uploaded file.

![image](image/2.png)

`check()` spans `0x8028921C`–`0x802894B4` and returns eight codes (`-1` through `-8`), which the callers map through
jump tables (HTTP jump table `0x8129D200`) to messages (`poc/evidence/static_verify.txt`): `-2` too short, `-3` wrong
"signature" (the magic), `-4`/`-5` aux ver info missing, `-6`/`-7` wrong equipment (model string), `-8` digest
mismatch. In `sha_tail()` the comparison is `strcmp()` at `0x802891E4`, and the model check at `0x802893A0` is a
`strstr()` for the compiled-in constant `2928E_MIPS34KC` (`0x811CEA78`) followed by a CR/LF/`_` delimiter test — a
match against text in the uploaded file, not a device-specific value. A non-zero code aborts the transfer; `0` lets
the caller go on to open the destination and copy the received file (this module handles `image:primary` /
`image:secondary`).

**Entry points and preconditions.** The upgrade page is `<form method=post action=/goform/UpdateFirmware
enctype=multipart/form-data>` (flash `0x147F33F`); its handler (around `0x810E21A4`–`0x810E24D4`; strings
`file_name`, `application/octet-stream`, `/ios.asp`, `IOS updated`) calls `check()` at `0x810E2330`; on `0` it
completes the upload, otherwise it logs `%%HTTP-%d-UPLOAD: User %s from %s upload file "%s" failed(...)`. The
management session it needs is free on a factory-default device: the configuration shipped in the image (TLV `0x1`,
`0xD`) contains `username admin password 0 admin` and enables `ip http server`. The same function guards
`copy tftp:/ftp:` and the optional device TFTP server.

**Why it is not a signature.** The complete call graph of `check()`/`sha_tail()` is `memcpy`, `strstr`, `strlen`,
`strcmp`, `sprintf`, `memset`, `SHA256` (`Init`/`Update`/`Final`) and five VxWorks task-pool helpers. The image does
contain OpenSSL 1.0.2m `RSA_verify`, `X509_verify_cert` etc. for its HTTPS/SSH features, but nothing on the upgrade
path calls them, and the check uses no key, nonce or device-specific value.

## Proof of Concept

`poc/craft_images.py` edits the vendor `.bin` in the default-configuration block (TLV `0xD`: `username admin password
0 admin` → `username admin password 0 Pwn3d`, 5 bytes) and appends `hashlib.sha256(data[:-64]).hexdigest()`; no key
or device access is needed. `poc/reproduce.sh` runs the whole chain (unpack → craft → execute the vendor check code):

```sh
bash poc/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_14/planet/FW-SGS-6310-24P4X_2.2.0F_118865.zip <scratch> evidence
```

| uploaded image (7,184,805 bytes unless noted) | change | trailing digest | vendor `check()` |
|---|---|---|---|
| `vendor_original.bin` | none | vendor | `rc=0` accepted (control) |
| `tampered_norehash.bin` | 5 bytes edited | vendor digest left in place | `rc=-8` `TFTP:ios SHA256 fignermark is mismatch` |
| **`tampered_resigned.bin`** | 5 bytes edited | **recomputed by the attacker** | **`rc=0` accepted** |
| `bad_magic_resigned.bin` | `BDCO` → `BDCX`, digest recomputed | recomputed | `rc=-3` `TFTP:IOS siganature is wrong` |
| `no_aux_resigned.bin` | TLV `0xA` key → `9`, digest recomputed | recomputed | `rc=-4` `TFTP:not find aux ver info` |
| `wrong_model_resigned.bin` | `2928E_MIPS34KC` → `2928E_MIPS34KD`, digest recomputed | recomputed | `rc=-6` `TFTP:ios is not to be used the equipment` |
| `garbage_digest.bin` | digest field = `"0" * 64` | garbage | `rc=-8` `TFTP:ios SHA256 fignermark is mismatch` |
| `short.bin` (2,097,151 bytes) | truncated | — | `rc=-2` `TFTP:len too short to be a bin` |

To install such an image an attacker logs in to `http://<switch>/` with `admin`/`admin` and posts it to
`/goform/UpdateFirmware` (`multipart/form-data`, fields `file_name`, `file`).

## Impact

An adjacent attacker who can reach the management interface uploads a firmware image of their choosing and, after
the next reboot, controls the switch permanently: modified system image, backdoor accounts, traffic capture or
manipulation on all ports, or a bricked device. Nothing on the device distinguishes such an image from a vendor
release, and no version comparison was found on this path, so it most likely also allows downgrade to any older
release; it leaves no forensics. On factory-default units the prerequisite collapses to network adjacency because
of the built-in `admin/admin` account (the default SNMP RW community `nmscloud` is a further fixed credential).

## Suggested Remediation

1. Sign firmware images (e.g. RSA-2048/ECDSA P-256 over the container digest) and verify the signature in `check()`
   against a vendor public key stored on the device, rejecting unsigned images; keep the SHA-256 as a corruption
   check only. The bundled OpenSSL 1.0.2m should be updated as well.
2. Ship units with a unique password (or a forced first-login change), disable `ip http server` until an
   administrator enables it, and remove the fixed SNMP RW community.
3. Record the installed version in a protected location and refuse images older than it (anti-rollback).

## Emulation Verification

**Function-level emulation of the unmodified vendor verifier (Unicorn 2.1.4, MIPS32 BE).** `poc/emu_fw_check.py` maps
the unpacked flash image at `0x80010000`, places each test image in an upload buffer and calls `check()`
`0x8028921c`; the returned code is fed to the vendor TFTP caller at `0x80DCA244` (jump table `0x81272F4C`) until it
reaches `printf()`. All parsing, `strstr`, `sprintf` and SHA-256 code executed is the vendor's, unmodified; only five
VxWorks task/memory-pool helpers and `printf` are stubbed, with `emu_start()` driven in 50M-instruction chunks
(2M, 10M and 100M instruction chunk sizes produced identical results).

```sh
~/.conda/envs/iotverify/bin/python -I -u poc/emu_fw_check.py _work/payload/firmware.bin _work/images --json emu_results.json
```

![image](image/4_emulation.png)

Observed output (`poc/evidence/emu_run.log`): the vendor code computes `SHA256()` = `9dd364675f29…9a7e` for both
edited images. With the stale vendor digest (`22a01af2…`) left in place, `check()` returns `-8` and the caller prints
`TFTP:ios SHA256 fignermark is mismatch`; with the attacker-recomputed digest appended, `check()` returns `0`
(**accepted**). The unmodified vendor image also returns `0`, and each structural counter-example produces the
exact rejection code and message predicted by the disassembly.

| Behavior tested | Observed result under emulation |
|---|---|
| Genuine vendor image | `rc=0`; vendor `SHA256()` matches the stored `22a01af2…` digest and `hashlib` |
| 5-byte TLV edit with stale vendor digest (`tampered_norehash.bin`) | `rc=-8`, `TFTP:ios SHA256 fignermark is mismatch` |
| Same edit with attacker-recomputed digest (`tampered_resigned.bin`) | `rc=0` (**accepted**) |
| Recomputed digest, wrong magic / missing aux TLV / wrong model / short file / zeroed digest | `rc=-3`, `-4`, `-6`, `-2`, `-8` respectively, with the corresponding caller messages |

The preserved full-system serial boot record shows the monolithic VxWorks image starting up to
`System startup OK` under `qemu-system-mips 10.2.1 -M malta` before reporting
`[2][init] !rtkErr: Hardware profile not exist!`:

![image](image/5_emulation.png)

## References

- Firmware URL: https://ftp.asm.cz/Planet/SGS-6310-x/Firmware/FW-SGS-6310-24P4X_2.2.0F_118865.zip
- Firmware ID: B14-15
- Evidence: `poc/evidence/` (`static_verify.txt`, `static_crosscheck.txt`, `emu_run.log`, `emu_results.json`);
  `emulation_evidence/` (full-system serial console logs and commands)
