# MikroTik RouterOS 7.17.2 (ARM64) — Claimed boot-time NPK signature-verification bypass: not substantiated

| Field | Value |
|---|---|
| CVE ID | None — finding not substantiated (`not_cve`) |
| CWE | CWE-347 (claimed; not substantiated) |
| CVSS 3.1 | n/a |
| Affected firmware | routeros-7.17.2-arm64.npk (RouterOS 7.17.2, build 102) |
| SHA-256 | 8e6cd94ec087d44c419ba68e15af04830a0c25d64f867c1ecd7a94552ffb00d5 |
| Vendor | MikroTik |
| Firmware ID | B03-09 |
| Report date | 2026-12-28 |

## Summary

The earlier analysis of this firmware reported a high-confidence `VERIFY_BYPASS`: the boot-time
package installer (`/nova/bin/installer --reinstall`, started by `/sbin/sysinit`) was said to
loop-mount and install every `.npk` found in `/rw/pckg/.download/`, `/flash/rw/pckg/` and
`/flash/var/pckg/` "with NO signature verification", and the recheck (`CONFIRMED_VDM`) repeated
that the only `eddsa::verify` call site is unreachable from the boot path.

Re-verification against the firmware does not support that conclusion. The boot-time staging
function `0x1d990` contains a second loop (`0x1db0c-0x1dcac`) that re-opens every scanned `.npk`
and passes it to the full package parser `0x1c600`, which calls `0x1b510` and, at the type-9
TLV, `eddsa::verify` (`0x1bb18`). A package whose signature does not verify is rejected with
`installation of %s failed: broken package`, the package list is emptied and the installer
has nothing to stage.
The signature check itself was reproduced offline: Ed25519 over `SHA-256(NPK[0x0E : signature
TLV + 6])`, public key at installer `.data 0x3125c`, signature at bytes `+0x44..+0x84` of the
type-9 payload. No path that installs an unverified package was found.

All addresses below are virtual addresses of the 32-bit ARM `/nova/bin/installer`
(71,544 bytes, SHA-256 `2d53772fdc28609b13cce1146ed28fc9a3abf97a75ea6a601ddeb3e05275a0d1`).
Screenshot line numbers refer to `poc/installer_excerpts.asm`.

## Vulnerability Details

### NPK layout and what is signed

The installer stream parser (`0x18c94`, `0x167f4`) reads the 8-byte header (magic `0xBAD0F11E`,
length) and then a chain of `{u16 type; u32 size; payload}` records starting at offset 8:

| Offset | Type | Size | Content |
|---|---|---|---|
| 0x000008 | 0x19 | 0 | hash marker (switches the stream hash to SHA-256, `0x16924`) |
| 0x00000E | 0x01 | 0x24 | name block: `system`, version 7.17.2 build 102, build time |
| 0x000038 | 0x18 | 6 | `stable` |
| 0x000044 | 0x10 | 5 | `arm64` |
| 0x00004F | 0x02 | 46 | description |
| 0x000083 | 0x17 | 40 | digest string `a6931ec66e298eaba83e5fe81a2127c28d78f629` |
| 0x0000B1 | 0x03 | 2 | flags |
| 0x0000B9 | 0x16 | 0xF3B | zero padding |
| 0x000FFA | 0x15 | 0x8D8000 | SquashFS 4.0 root file system (xz, 756 inodes, 9,269,822 bytes used) |
| 0x8D9000 | 0x07 | 1 | flag byte |
| 0x8D9007 | 0x04 | 0x32961B | boot image (zlib, 3,314,711 bytes) |
| 0xC02628 | 0x09 | 0x84 | signature block (132 bytes) |
| 0xC026B2 | 0x10 | 1 | `I` |

The signature block starts with `98649fcb`; bytes `+0x44..+0x84` are the Ed25519 signature.
The signed message is the 32-byte SHA-256 digest kept at `stream+0x194` of the parser state.
Reproduction shows that it is the SHA-256 of file bytes `0x0E..0xC0262E`, i.e. the name block,
every TLV header and the complete SquashFS and boot image, up to and including the header of
the signature TLV. The 8-byte file header, the type-0x19 marker and the one trailing TLV
(`0xC026B2`) are outside the signed range.

### What the boot-time path does

1. `sysinit` passes `--reinstall` and `/nova/bin/installer` to its exec wrapper
   (`sysinit 0x16c60-0x16c94`).
2. `main` sets a streaming flag only when an argument equals `-` (`0x136b0-0x136c4`);
   with the flag clear (`0x13cc0-0x13cc8`) it calls the boot-time staging function `0x1d990`
   (`0x13ff0`).
3. `0x1d990` picks the directories: `/rw/pckg/.download/` when
   `/rw/pckg/.download/IGNORE` is absent, otherwise `/flash/rw/pckg/` and
   `/flash/var/pckg/` (`0x1da00-0x1da9c`).
4. Pre-scan `0x1ccd0` reads each `*.npk` / `*.dpk`, checks the file size against the NPK
   length field, parses metadata and applies package rules. Its TLV stop-set
   (`0x1cefc-0x1cfb8`) is `{0x12, 1, 0x18, 0x10, 2, 0x17, 3, 0x13, 0x11, 0x15}` and does not
   contain type 9. This pre-scan is the code the earlier analysis looked at.

![image](image/4.png)

5. The verification loop `0x1db0c-0x1dcac` then walks the list built by the pre-scan, opens
   each file by its stored path (`0x1dc30-0x1dc48`) and calls `0x1c600` (`0x1dc94`). The
   call graph confirms `0x1d990 -> 0x1c600 -> 0x1b510 -> eddsa::verify@plt` and that
   `0x1ccd0` alone does not reach the verifier.

![image](image/1.png)

6. `0x1c600` pushes the stop-set `{1, 0x12, 0x14, 0x10, 3, 0x13, 0x11, 0x15, 4, 9}`
   (`0x1c638-0x1c6f4`) and calls `0x1b510` (`0x1cbb8`, and `0x1cb1c` for further packages
   in one stream). `0x1b510` reads all TLVs, skips the SquashFS payload through the hashing
   stream, and at type 9 computes the digest (`0x1b9ac-0x1b9cc`), reads the 132-byte block
   and calls `eddsa::verify` with the key at `0x3125c` (`0x1bad0-0x1bb18`).

![image](image/2.png)

7. The check is fail-closed. `0x1bb1c` accepts only a non-zero return; otherwise
   `0x1b9f0` logs `installation of %s failed: broken package` and returns 0, `0x1c600`
   returns 1 (`0x1cbb8-0x1cbc4`), and `0x1d990` empties the package list and returns
   (`0x1dca4-0x1dcfc`); `main` then finds an empty package list and an empty staging tree
   (`0x1436c`, `0x13240`) and does not mark `/flash/PCKGS_CHANGED`.
   Only after a successful check is the package recorded for staging to
   `/flash/var/pdb/<name>/image` (`0x1dd00-0x1def0`).

![image](image/3.png)

### Evidence that the check is real

`poc/verify_signature.py` recomputes the digest and verifies the signature with the key read
from the binary. One byte flipped inside the SquashFS makes verification fail; the original
package verifies.

![image](image/5.png)

### Residual observations (informational, not substantiated as vulnerabilities)

- The staging step addresses the package by path (`0x17e48`), not through the verified file
  descriptor, so a gap exists between the verification read and the copy. It is inside one
  boot-time installer run; no attacker primitive for it was found.
- The pre-scan loop-mounts the SquashFS of a package named `branding` at `/ram/branding`
  before verification, when `/pckg/branding/FORCE_DEFCONF_ON_RESET` exists
  (`0x1d274-0x1d4b0`; ioctl `0x4C82`, `0x4C00`, `0x4C02`, `mount(..., "squashfs", MS_RDONLY)`).
  Only the presence of that file is read before `umount`. `0x4C02` is the pre-2.6 value of
  `LOOP_SET_STATUS`.
- When Ed25519 fails or a 68-byte block is present, a second scheme runs
  (`0x1bb24-0x1c3e0`): SHA-1 of the first 20 digest bytes, XOR with 16 block bytes, big-number
  arithmetic
  with key material at `0x3127c`, final 16-byte `memcmp`. Its strength was not assessed.
- `sysinit` mounts the staged image `/var/pdb/system/image` when it exists
  (`sysinit 0x16660-0x166a0`); no signature check is visible there, so the staging directory
  is trusted.

## Proof of Concept

Static only; nothing is executed from the firmware and the firmware file is not modified.

```bash
cd <report_dir>
bash poc/run_verification.sh _work/verify      # python3 (stdlib + cryptography), llvm-objdump, file
```

1. `poc/npk_tlv.py` parses the NPK chain from offset 8 and extracts the SquashFS payload.
2. `poc/sqfs.py` (standard-library SquashFS reader) extracts `/nova/bin/installer`.
3. `poc/callgraph.py` builds the direct-call graph from `llvm-objdump -d` output and reports
   whether `eddsa::verify@plt` is reachable from `0x1d990`, `0x1ccd0` and `0x1c600`.
4. `poc/verify_signature.py` reproduces the signature check and runs two control tests.

Result: `eddsa::verify@plt` is reachable from `0x1d990` (boot-time staging) and from
`0x1c600`, not from the pre-scan `0x1ccd0`; TEST 1 (original) ACCEPTED, TEST 2 (one byte
flipped in the SquashFS) REJECTED, TEST 3 (one byte flipped after the signature) ACCEPTED.

## Impact

None from the claimed issue. Had the claim held, a user allowed to upload files (for example
the RouterOS `ftp` or `file` group) could have had an arbitrary package installed at the next
boot. The code shows that such a package is rejected at boot unless it carries a valid
signature. The residual observations above were not shown to be exploitable.

## Suggested Remediation

1. No fix is required for the reported issue.
2. Optional hardening: stage from the verified file descriptor or re-hash the staged copy;
   remove or document the second signature scheme; do not loop-mount an unverified image.

## Verification notes

Re-verified against `routeros-7.17.2-arm64.npk` (SHA-256 above) by static unpacking only:
NPK chain, SquashFS (514 regular files), `installer`, `sysinit`, `ftpd`, `sys2` strings,
`llvm-objdump` disassembly, direct-call graph, offline signature reproduction.

Differences from the earlier reports:

- The central claim is refuted. The boot-time function `0x1d990` calls `0x1c600` at
  `0x1dc94`; both earlier reports missed this call site and concluded that `eddsa::verify`
  is unreachable from the boot path.
- The earlier description of `0x1d2f0-0x1d4b0` as the SquashFS mount of every package is
  wrong: it is the `branding`-only pre-scan mount at `/ram/branding`.
- The recheck's signed message `SHA1(stream) || 12 x 00` is wrong for standard NPKs. The
  type-0x19 marker selects SHA-256; the message is `SHA-256(NPK[0x0E : signature TLV + 6])`.
  This is why the earlier reproduction attempts failed.
- The earlier TLV tables are off for the first records: the chain starts at offset 8
  (type 0x19, then the type-1 name block at 0x0E); `stable` is at 0x38, `arm64` at 0x44,
  the description at 0x4F, the digest string at 0x83, the SquashFS TLV at 0xFFA.
- The recheck's TOCTOU window "the whole reboot cycle" does not exist: the file is verified
  in the same boot-time run, immediately before staging.
- The streaming staging path string is `/flash/var/pdb/image`, not `/flash/var/pdb//image`.

Not verified: behaviour on a device; the 27 unresolved `blx rN` call sites in the
boot-time reachable set; the kernel's handling of ioctl `0x4C02`; the second signature scheme.

## References

- Firmware URL: https://download.mikrotik.com/routeros/7.17.2/routeros-7.17.2-arm64.npk
- Firmware ID: B03-09
- Earlier analysis: `analysis_batch_03/runs/B03-09/report.md`, `analysis_recheck/runs/B03-09/report.md`
