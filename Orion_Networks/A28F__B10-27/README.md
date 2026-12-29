# Orion Networks A28F — Firmware updates lack cryptographic signatures: Web/CLI/TFTP paths check header fields only and Bootstrap accepts forged images with a 32-bit additive byte sum

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary: CWE-345 (Insufficient Verification of Data Authenticity), CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated Web/CLI/TFTP firmware upgrade with no body checksum in NOS and unsigned additive sum in Bootstrap; on-path TFTP/HTTP MITM during admin upgrade scores 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`) |
| Affected firmware | `NOS_4.15.1584.A28F-WEB.002.20190227.zip` (NOS 4.15.1584, Bootstrap 3.1.10) |
| SHA-256 | `13222083da58b81e464c67cb8fea2b8d4423530f8f1916d6d6f8846f72311d7b` |
| Vendor | Orion Networks (Raisecom ISCOM2100EAMAPWR-class switch, VxWorks 6.8, MIPS32 big-endian) |
| Firmware ID | B10-27 |
| Report date | 2026-12-29 |

## Summary

The upgrade package of the Orion Networks A28F switch contains two images (NOS and bootstrap) in a
proprietary container whose only integrity value is a 32-bit **additive byte sum** over the body.
No signature, MAC or cryptographic hash exists anywhere in the update chain, and the NOS-side update
entry points (Web upload, SNMP online upgrade, CLI download, DHCP auto-upgrade and the link-layer
"extended OAM" remote upgrade) write whatever they receive to `flash:/system_boot.Z` after at most a
comparison of header fields. The bootstrap (`Bootstrap_3.1.10.Alpha-A28F.0.20170414`) re-computes the
sum at boot and then decompresses and jumps into the image. An attacker who can supply an update
therefore patches the VxWorks image, re-compresses it, fixes the length and the sum — one O(n) pass —
and owns the device on the next reboot. Because `extOamFileCrcCheck` applies a signed-byte sum to non-config (`type != 2`) OAM transfers while the Bootstrap applies an unsigned-byte sum, authenticated Web/CLI/TFTP upgrade paths (which perform header-field checks only) represent the primary verified delivery vector (`7.2`).

## Vulnerability Details

**Container layout** (both zip members, big-endian; verified with `poc/unpack.py`):

| offset | NOS member | bootstrap member | meaning |
|---|---|---|---|
| 0x00 | `FFDC CBF2` | same | magic |
| 0x08 | `0006 0068` | same | product id (compared by the NOS-side checks) |
| 0x0C | `0100 0002` | `0500 0000` | type (NOS image / bootstrap) |
| 0x10 | `040F 0630` | `0301 000A` | version 4.15.1584 / 3.1.10 |
| 0x14, 0x18 | `0058 A847` | `0005 BB40` | body length |
| 0x1C | `2EEC E4FF` | `02F9 03E3` | **sum of all body bytes mod 2^32** |
| 0x20.. | `08` + zlib stream (at 0x21) | ROM stub + zlib stream (at 0x4311) | compressed VxWorks ELF |

**Bootstrap — the final gate** (`Bootstrap.bin` = zlib-expanded member, load base 0x83500000):

1. `0x8350B790(fd, name)` prints `Decompress start...`, reads the 32-byte header, compares the magic
   (`0x8350B824`), sizes the buffer and reads the body.
2. `0x8350F468(buf, len)` returns 0 only if `len >= 0x20`, `buf[0] == 0xFFDCCBF2`,
   `len - 0x20 >= hdr[0x18]` and **`Σ buf[i] & 0xFF (i = 0x20 .. hdr[0x18]+0x20) == hdr[0x1C]`**.
3. Non-zero prints `CRC Checking...Error` and aborts the boot; zero prints `CRC Checking...OK` and
   the zlib stream is inflated to RAM_LOW (`0x835A29D0`) and executed.

![image](image/1.png)

![image](image/2.png)

**NOS 4.15.1584 (`NOS.bin`, ELF32 MSB MIPS32r2, entry 0x80100000)** — no check of the payload at all:

* The image magic appears at five places: `0x8049EA90`, `0x8073CBE4`, `0x8073CEDC`, `0x8088ADB0`,
  `0x8088BCBC`. `0x8073C890` (online-upgrade header check: magic, type byte, product id and a
  version compare that `download check-version disable` skips) and `0x8088AD68` (Web upload of
  `/fs/sysBootUp.html`) compare header fields only; neither contains a sum over the body.
* Inside the NOS, `extOamFileCrcCheck` (`0x8049EA10`) is called at `0x804A19D4` by the 802.3ah extended-OAM
  receive state machine when the peer's file type is **not** 2 (`0x804A199C: beq $v1, 2, 0x804a1a3c` skips
  the check for `type == 2` configuration files, which are handled at `0x804A1A74`, whereas `type != 2`
  firmware/bootstrap transfers execute `jal 0x8049ea10` and commit at `0x804A19E4` only when `$v0 == 0`).
  Because `extOamFileCrcCheck` sums **signed** bytes (`lbu; sll 24; sra 24; addu`) while the Bootstrap
  sums **unsigned** bytes, a normal Web (`/fs/sysBootUp.html`, `0x8088AD68`) or CLI/TFTP (`0x8073C890`)
  upgrade — neither of which calls `extOamFileCrcCheck` — is the clean delivery path for an unsigned-sum
  forged image (`forged_unsigned.img`) accepted directly by the Bootstrap loader.
* The OpenSSL/RSA strings of the image belong to SSH/SSL user authentication, not to image validation;
  the bootstrap contains no cryptographic code at all.

![image](image/3.png)

**Attack surface (who can supply the file)** — established statically, in the order of the batch report:

| entry point | credentials | check before the flash write |
|---|---|---|
| 802.3ah extended OAM remote upgrade (`extOamFile.c` / `extOamRemoteUpgrade.c`, L2 multicast, no auth field) | **none** (requires `extended-oam start <port> active\|passive`, an operator configuration) | file type == 2 (config): skips `extOamFileCrcCheck` (`beq 0x804A199C`); file type != 2 (firmware/bootstrap): calls `extOamFileCrcCheck` (`0x8049EA10`, signed-byte sum) |
| Web upload `POST /fs/sysBootUp.html` | Web management login (not re-traced) | magic + type + product id (`0x8088AD68`) |
| SNMP `raisecomUpgrade` online upgrade | write community | `0x8073C890` (magic + product id + optional version) |
| CLI `download system-boot tftp\|ftp …` | enable mode | none (`0x80762BE0`, per the batch report) |
| DHCP auto-upgrade (`auto_config enable`) | DHCP/TFTP control | `0x8073C890` (per the batch report) |

Handlers and strings of every row, the two header-check routines, the version-check flag
(`0x8073CDBC`) and the `0x804A19D4` call were re-verified in `NOS.bin`.

## Proof of Concept

All steps run on the server with the Python standard library plus Unicorn; the firmware file itself is
only read. `poc/emu/run.sh <zip> <scratch>` performs steps 1-3 in one go.

1. **Unpack and confirm the weak check** — `python3 -I poc/unpack.py <zip> <work>`: both members pass
   `sum(data[0x20:0x20+len]) & 0xFFFFFFFF == hdr[0x1C]` (NOS `0x2EECE4FF`, bootstrap `0x02F903E3`).
2. **Forge** — `python3 -I poc/forge_image.py <work>/package <work>/forged`: inflate the NOS member,
   replace the VxWorks target-name string `vxTarget` by `b10-27!!` (8 bytes, a harmless marker; any
   code patch works the same way), deflate again, copy the genuine header fields, set the body length
   and `hdr[0x1C] = Σ body bytes`. Result: 5,754,611-byte member with `hdr[0x1C] = 0x2E75A43C`.
3. **Run the vendor gate on it** — `python3 -I poc/emu/emu_gates.py <work>` (output in
   `poc/emu/logs/emu_gates.log`, screenshots below).
4. **On a device** (not executed, no hardware): deliver the forged member through any entry point
   above and reboot. The bootstrap prints `CRC Checking...OK` and boots the patched image; a member
   whose sum was not fixed prints `CRC Checking...Error` / `Fail to boot %s from flash!` (denial of
   service, recoverable through the bootstrap menu).

## Emulation Verification

* **Level 1 (full system) — attempted, not sufficient.** The NOS is a bare VxWorks image, so the
  IotAgentQemu harness has nothing to boot (`UnsupportedArch` / `NoWebDaemon`,
  `emulation_evidence/boot.json`). The Codex record in `emulation_evidence/` (25 `qemu-system-mips`
  10.2.1 Malta runs, 74Kf, 128 MiB, plus a QEMU-plugin board model) boots the VxWorks kernel
  (`Target Name: vxTarget`, `Adding 32221 symbols for standalone.`) until `tRosApp` dies with a TLB
  load exception at `0x80BCE188` in `bcm_tms_vlan_init`; the bootstrap started from ROM reaches its
  countdown but then follows the network boot line. No management port opens and no upgrade request
  was ever sent. I re-checked the record: `emulation_evidence/` is byte-identical to
  `~/lab_runs/B10-27/out`, and the faulting instruction in `console.log` (`0x80bce188 8c420010
  lw v0,16(v0)`) is what `NOS.bin` contains at that address.
* **Level 2 (user mode, function-level)** — the two vendor gates were executed with Unicorn Engine
  2.1.4 (QEMU TCG core), MIPS32 BE. The image bytes are mapped unmodified; only `printf`, `read`,
  `errno`, the RAM-bounds callback and the NOS `log()` are modelled (`jr $ra` written to their entry
  in emulated RAM). The vendor checksum loop itself runs untouched (≈ 5.8 million iterations).

```
PY=~/.conda/envs/iotverify/bin/python
$PY -I poc/unpack.py  <NOS_4.15.1584.A28F-WEB.002.20190227.zip> _work
$PY -I poc/forge_image.py _work/package _work/forged
$PY -I poc/emu/emu_gates.py _work            # 10 cases, 0 harness errors, ~30 s
$PY -I poc/make_shots.py . _work             # screenshots 1-5
```

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| vendor routine | input | vendor output | verdict |
|---|---|---|---|
| bootstrap `0x8350B790` | genuine NOS member | `CRC Checking...OK` | accepted (control) |
| bootstrap `0x8350B790` | patched member, checksum field stale | `CRC Checking...Error`, rc −1 | rejected (control) |
| bootstrap `0x8350B790` | genuine member, one payload byte flipped | `CRC Checking...Error` | rejected (control) |
| bootstrap `0x8350B790` | **patched member, sum recomputed** | **`CRC Checking...OK`, decompressor reached** | **forged image accepted** |
| bootstrap `0x8350B790` | patched member, sum of signed bytes | `CRC Checking...Error` | rejected |
| NOS `extOamFileCrcCheck` | genuine member (1,024-byte fragments) | sum `0xFFCCFEFF` ≠ `0x2EECE4FF`, rc −1 | vendor image rejected (signed-sum bug) |
| NOS `extOamFileCrcCheck` | patched member, unsigned sum | rc −1 | rejected by this routine |
| NOS `extOamFileCrcCheck` | **patched member, sum of signed bytes** | **`extOamFileCrcCheck: CRC OK.`, rc 0** | **forged content accepted** |

Not verified dynamically: the OAM/Web/SNMP/CLI delivery itself, the flash write and the reboot into the
forged image (the NOS cannot be booted far enough in QEMU). The static part of that path is listed above.

## Impact

An attacker-supplied image is executed as the device firmware with full control: backdoor accounts,
traffic mirroring or manipulation on all switch ports, persistence across resets (the image is what is
booted), and a permanent brick if the sum is left wrong. There is no anti-rollback either.

| attacker model | vector | score |
|---|---|---|
| **Primary**: holder of Web/SNMP-write/CLI-enable credentials uploading a modified image (no body check in NOS; unsigned byte sum in Bootstrap) | `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` | **7.2** |
| Secondary: on-path network attacker tampering with a plaintext HTTP/TFTP firmware transfer initiated by an administrator | `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` | 7.5 |
| Note on 802.3ah extended OAM (link-local L2, requires `extended-oam start <port> active\|passive`) | `type == 2` (`STARTUP` config) skips `extOamFileCrcCheck`; `type != 2` (`SYSBOOT=1` / `BOOTSTARP=4`) runs signed-byte `extOamFileCrcCheck` vs. Bootstrap unsigned-byte sum (not scored as primary RCE vector without end-to-end device verification) | N/A (config overwrite / conditional) |

## Suggested Remediation

1. Sign every release image (e.g. Ed25519/RSA-2048 PKCS#1 v1.5 or ECDSA over SHA-256) with an offline
   vendor key and verify the signature in the **bootstrap**, which must hold the public key in ROM;
   the bootstrap refuses to jump into an unsigned image. Keep the additive sum only as a typo check.
2. Until a signing bootstrap is deployed, disable the extended-OAM file/upgrade functions by default
   and require an authenticated session (or at least a per-device shared secret) for any remote file
   write; apply the same header+checksum check on all NOS-side entry points (fix the signed-byte sum).
3. Add a minimum-version check in the bootstrap to prevent rollback to unsigned releases.

## Verification notes

* Re-verified from the real file: zip members and hashes, the 32-byte header of both members, the
  additive sum (both members match), the zlib offsets (NOS 0x21, bootstrap 0x4311), the bootstrap
  checksum routine, its call site and the decompressor, the five magic constants of the NOS, the
  callers of `0x8073C890` / `0x8088AD68` / `0x8049EA10`, and the extended-OAM CLI strings.
* **Corrections to the batch report (verdict NO_VERIFY — confirmed):**
  1. At `0x804A1994..0x804A1A70`, `beq $v1, 2, 0x804a1a3c` skips `extOamFileCrcCheck` only for `type == 2` (`STARTUP` config), while `type != 2` (`SYSBOOT=1`, `BOOTSTARP=4`) calls `extOamFileCrcCheck` (signed-byte sum, which disagrees with the Bootstrap unsigned-byte sum unless high-bit byte counts align modulo 2^24).
  2. The OAM entry is not open on every port: the administrator must have configured
     `extended-oam start <port-list> active|passive`; 802.3ah OAM frames are not forwarded, so the
     attacker must be on that link.
  3. The header's type/version/product fields are one 32-bit word each (`0x0C`, `0x10`, `0x08`); the
     report's byte-wise reading of `0x0C` ("01,02 / 05,00") matches the words `0x01000002` / `0x05000000`.
* Not re-traced here (quoted from the batch report): the Web login requirement, the "no check at
  all" on the CLI download path, the DHCP auto-upgrade callback and the extOam upgrade routine's
  flash write (`0x80BE9224`).

## References

- Firmware URL: https://data.nag.wiki/Orion%20Networks/Firmwares/A28F/NOS_4.15.1584.A28F-WEB.002.20190227.zip
- Firmware ID: B10-27 (batch report: `state/batch_10_reports/B10-27/report.md`, verdict `NO_VERIFY`)
- IEEE 802.3ah clause 57 (Ethernet OAM) — the link-layer protocol that carries the vendor's "extended OAM" file transfer
- PoC and emulation scripts: `poc/` (see `poc/README.md`), Codex full-system record: `emulation_evidence/`
