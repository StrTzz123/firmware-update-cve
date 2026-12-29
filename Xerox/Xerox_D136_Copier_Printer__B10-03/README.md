# Xerox D136 Copier/Printer — Firmware update has no signature verification: the boot ROM starts an attacker-modified `dlID` (downLoad.bin) stage after a tag test and a zlib inflate, and every downLdr checksum is a plaintext additive sum

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `D136CP_XC_350221_171006.bin` in `Xerox_D136_CopierPrinterSW_35_02_21.zip` (software 35.02.21, Controller ROM 1.200.15) |
| SHA-256 | zip `1c25b33d4e59dfd82cfde2378a2a53018ddc81504277776dfee0ecbc83e33811`; `.bin` `e169106434a2523ff817c94dd96c131b1af7238a172a1c27cb0bb907ad0128cd` |
| Vendor | Xerox (Fuji Xerox "WengeXC" platform: VxWorks 6.3 on 32-bit big-endian PowerPC, no Linux rootfs) |
| Firmware ID | B10-03 |
| Report date | 2026-12-29 |

## Summary
The software package for the Xerox D136 Copier/Printer (35.02.21) carries no digital signature on any of its
components, and the update code owns no verification key. The stage the boot ROM ("MiniOS") runs when a
download record is present — the `dlID` record that holds the `downLoad.bin` updater — is started after a
4-byte tag comparison and a zlib inflate (Adler-32) only; the record's "CheckSum" is an additive sum that the
boot ROM does not even compare on that path. The `downLdr` updater then protects the remaining components with
plaintext 32-bit additive sums. Whoever can feed a package to an update entry point (by the vendor's own
procedure an administrator of the web interface; also a USB stick or the hard-disk `remote.bin` path) can
replace the boot-stage downloader with arbitrary code. Running the unmodified boot-ROM instructions in Unicorn
showed a forged `dlID` record being inflated to 0x00010000 and started exactly like the genuine one.

## Vulnerability Details

### 1. Package layout (`poc/unpack.py`, Python standard library only)
`D136CP_XC_350221_171006.bin` (101,428,399 bytes) begins as a PJL job (`@PJL SET JOBATTR="@SWDL"`) and continues
with a chain of ten `DOWNLOAD DATA` components. The controller component (`CNT WEN XC ST`) carries an address
table in its header (file 0x314) with (flash address, size, file offset): the controller image, the `dlID` block
(file 0x3FC), resources, and two 0x80000-byte boot-ROM images (file 0x51D4F0 → 0xFFE80000, file 0x59D4F0 →
0xFFF00000). The header, the table and the component headers hold only tags, sizes and offsets — no digest or
signature field.

![image](image/3.png)

The `dlID` record is 16 bytes followed by the payload: tag `dlID`, data offset 0x20, Size 0x11D0D2, CheckSum
0x7F2A231F, 16 zero bytes, byte 0x08, then a zlib stream at file 0x41D (3,101,088 inflated bytes = `downLoad.bin`,
VxWorks 6.3, sha256 `f470f097…50d450`). Its Adler-32 value is computed by the compressor, so it authenticates
nothing.

### 2. Boot-ROM gate for the download record (MiniOS at 0xFFF00000)
At boot the MiniOS fetches the download-record address (`osGetNvramInfo(0x100)`: 4 bytes at 0xE0000008, read
through 0xFFF18608), prints `[DOWNLOAD MODE] -> downLoad.bin (0x%x)` and continues at 0xFFF0558C:

- `lwz r11,0(r29)`, `lis r0,0x646c` / `ori r0,r0,0x4944`, `cmpw cr7,r11,r0`: the first word must be `dlID`.
- `add r29,r9,r29` (r9 = record+4 = 0x20), then `bl 0xfff4d488` with r4 = 0x00010000 and r5 = record+8 (Size):
  inflate the payload to 0x00010000.
- `cmpwi cr7,r3,-1` / `bne cr7,0xfff055bc`: any other result is accepted. `lis r31,1` and, because r30 is 0,
  `mtlr r31 ; blrl` at 0xFFF05698–0xFFF056A0 starts the inflated image. There is no call to any comparison,
  hash or key operation between the tag test and the jump.

![image](image/1.png)

The record's CheckSum field is nevertheless a plain additive sum: running the ROM's own routine
`0xFFF1A794(base, size, unit=4)` on `record+0x20` for `Size` bytes returns 0x7F2A231F, the stored value
(sum of big-endian 32-bit words, the last partial word included). The routine has five call sites in the ROM;
the only one on the download path is 0xFFF058FC, on the inflate-failure branch, where the value is merely
printed (`[OS] CheckSum = 0x%x`). The other four belong to the boot-time Program ROM CheckSum
(`Std Program (Image1) CheckSum is ERROR`), which is additive as well (`poc/evidence_gate_context.txt`).

### 3. The updater `downLdr`: additive sums only
`downLoad.bin` contains the `downLdr`/`downFunc` downloader (481 `downLdr:`/`downFunc:` strings). None of them
mentions a signature, hash, RSA, PKI or certificate; the crypto names in the image (`CCI_HASH_SHA256_native`,
`ccip_rsa_verify`, `cciPKIVerifyMessage`) belong to the Adobe CCI provider and IPsec stacks, not to the update
code (`poc/evidence_static_strings.txt`). What the updater does compare is shown by `downLdrSumCheckForOuter`
at 0x000DC7E0–0x000DC8F0 (file offset 0xCC7E0 of the inflated image):

- bytes are summed (`lbzx` / `add r8,r8,r0`), or, when `hdr[0x10]==0 && hdr[0x49]==1`, little-endian 16-bit words
  (`add r8,r8,r0` at 0xDC894);
- `cmpw cr7,r7,r8` compares the sum with the expected value assembled from header bytes 0x54–0x57;
- on mismatch: `check sum(0x%x - 0x%x) is ERROR`, a call to the error-state routine 0x000DBC88, return −1;
  otherwise `check sum is OK` and return 0.

![image](image/2.png)

The same pattern is named by the other checks: `downLdr:<SumCheck>`, `downLdr:<EssSumCheck>`,
`downFunc:csum = %08X` (engine, panel and finisher modules), and plaintext attribute tests
(`<DataCheck>product id miss match`, `modelName check done.`). `flashVerify` only proves that flash holds the
bytes that were just written (`downFunc:ess flash verify now...`, `rom image[%d] mismatch.`; strings only). The
entry points that lead here are named in the same image: USB memory
(`USBMC0/:0/dwld/`, `downLdr:<ReadPart>open  bin file[%s].`), hard disk (`/ide0p/dwld/remote.bin`,
`RemoteDownload Mode!!!`), `parallel port`, `usb port` and `usb2.0 port`, plus the CentreWare web upload that
the shipped release note describes. Strings also show that the remaining checks can be switched off
(`<ReadPart>VersionCheck Disabled`, `<DataCheck>productId no check mode`, `downFunc:DON'T CHECK VERSION !!`).

## Proof of Concept
No device was touched; steps 1–3 run on the host only (`poc/README.md`, `poc/repro.sh`).

1. Unpack: `python3 -I poc/unpack.py Xerox_D136_CopierPrinterSW_35_02_21.zip <work>` prints the hashes above.
2. Forge: `python3 -I poc/forge_package.py <work>/D136CP_XC_350221_171006.bin <work>/forged.bin` replaces one
   27-byte `downLdr` string (`downLdr:force download mode` at downLoad.bin+0x29175C) with the marker
   `B10-03 FORGED downLoad.bin.`, deflates the payload again (new Adler-32) and rewrites Size (0x11D0D2 →
   0x11B960) and CheckSum (0x7F2A231F → 0x4AB0E7B2). The package keeps its length (101,428,399 bytes, sha256
   `10e5323c…2a8d9c`); every byte outside the `dlID` block is the vendor's.
3. Emulate the vendor gate on both packages:
   `~/.conda/envs/iotverify/bin/python -I poc/emu_minios_dlid.py <file>.bin` (output in the next section).
4. Attacker's step (not executed): deliver the package through an update entry point, for example the vendor's
   documented web procedure — CentreWare Internet Services, Properties > Services > Machine Software > Upgrades
   (Enabled) > Manual Upgrade > Browse (.bin) > Install Software — or a USB stick; the device reboots and the
   boot ROM starts the modified `downLoad.bin`.

## Emulation Verification

- **Level:** `user_mode` fallback of `tools/emu/EMULATION_GUIDE.md`: function-level emulation with Unicorn 2.1.4
  (PPC32 big-endian) of the unmodified vendor bytes. Stage 1 maps the MiniOS ROM image at 0xFFF00000 and the
  `dlID` block at 0xF8000000 (the address field of the package table) and starts at 0xFFF0558C with r29 = record
  pointer and r30 = 0, the state the ROM has after `osGetNvramInfo(0x100)`. Stage 2 maps the inflated
  `downLoad.bin` at 0x00010000 and calls 0x000DC7E0. Stubbed: the print routine 0xFFF0B87C, three cache/init
  helpers before the jump, the inflate wrapper 0xFFF4D488 (host zlib, strict Adler-32), the fatal handler
  0xFFF283A0 and the error-state routine 0x000DBC88. Tag test, field parsing, branches, both sum loops and the
  comparisons are the vendor's own instructions; the verdict is taken from the `blrl` hook.
- **Full-system QEMU (Level 1):** not feasible for this firmware. The record in `emulation_evidence/` shows
  `emu_boot_probe.py` returning `UnsupportedArch` (`boot.json`) and 26 hand-built `qemu-system-ppc` 10.2.1
  launches (TCG, `sam460ex` and others): the VxWorks kernel starts (`0x00010000 -> 0x02c0a3f0: kernel`,
  task `tRootTask`) and then faults with data storage interrupts (`kernel.log`, `edr.txt`); no network, no
  HTTP (`curl` exit 28). qemu-user does not apply either: there is no ELF process, only a bare image.
- **Commands:** `bash poc/repro.sh Xerox_D136_CopierPrinterSW_35_02_21.zip <work>` (about 8 s; unpacks, rebuilds
  every evidence file and compares it byte for byte), or directly the two command lines of step 3.
- **Observed** (`poc/evidence_emulation.txt`, `poc/evidence_forged.txt`):

| # | `dlID` record given to the vendor code | Vendor code behaviour | Result |
|---|---|---|---|
| 1 | shipped | `inflate(src=0xf8000020, dst=0x00010000, len=0x11d0d2) -> OK, 3101088 bytes` → `blrl` to r31 = 0x00010000 | started (control) |
| 2 | patched payload, original CheckSum 0x7F2A231F left in place | inflate OK → `blrl` to 0x00010000; loaded image sha256 `ffaf3c96…`, marker at 0x002A175C | **started** (CheckSum never compared) |
| 3 | patched payload, CheckSum recomputed 0x4AB0E7B2 | as #2 | **started** |
| 4 | one byte of the zlib stream flipped | `[OS] inflate error`, `[OS] CheckSum = 0x7ee0231f`, `[OS] download ID = …`, `[OS] downLoad.bin ERROR (116, 317)`, fatal handler | rejected (Adler-32 only) |
| 5 | tag changed to `dlXd` | `blrl` to r31 = 0xFFF80000 (normal boot image) | record ignored |

![image](image/4_emulation.png)

The ROM's checksum routine returns 0x7F2A231F for the shipped payload (line 3), equal to the stored field, and
0x4AB0E7B2 for the forged one. Stage 2, `downLdrSumCheckForOuter(0x00400000, 0x100, 0x10000)` on the first
64 KiB of the controller image (package file 0x1D41CE4) with a synthetic 0x60-byte header:

| Header | Vendor output | Return |
|---|---|---|
| byte mode, expected = sum of bytes 0x008AA0F7 | `check sum is OK. sum(0x8aa0f7 - 0x8aa0f7)` | 0 |
| 16-bit mode (`hdr[0x10]=0`, `hdr[0x49]=1`), expected 0x45B244E6 | `check sum is OK. sum(0x45b244e6 - 0x45b244e6)` | 0 |
| one byte flipped, expected left at 0x45B244E6 | `check sum(0x45b244c0 - 0x45b244e6) is ERROR`, routine 0x000DBC88 called | −1 |
| same flipped data, expected recomputed 0x45B244C0 | `check sum is OK. sum(0x45b244c0 - 0x45b244c0)` | 0 |

![image](image/5_emulation.png)

- **Not verified:** how a package reaches flash on a real device (the `downLdr`/`downFunc` receive, DataCheck and
  write phases, the flash driver and the real reboot), the authentication and confirmation behaviour of the web
  and print entry points, the callers of `downLdrSumCheckForOuter` after a −1, and the other `downLdr` sums
  (`<SumCheck>`, `<EssSumCheck>`), which rest on strings only. The state before 0xFFF0558C (two diagnostic step
  calls and 0xFFF1BC14) and the value the NVRAM word holds on a device were not emulated.

## Verification notes
Re-verified against the real files (read-only): the zip and member SHA-256, the component chain, the address
table, the `dlID` record, the inflated `downLoad.bin`, both boot-ROM images, every address and string quoted
above, and all call sites of the checksum routine. Differences from `state/batch_10_reports/B10-03/report.md`
and its `verdict.json`:

1. `downLoad.bin` is loaded at 0x00010000 (`lis r4,1` / `lis r31,1` in the ROM; string references in the image,
   e.g. 0x2A0308), not at 0x00040000. The report's "offsets in the decompressed body" in its section 3
   (0x2D0308, 0x2D15C4, 0x2D1A80, 0x2D1CB8, 0x2D00C4, 0x2D25B4, 0x2D0C1C) are neither file offsets nor
   addresses: they equal file offset + 0x40000 (file offset 0x290308 = address 0x2A0308).
2. The `dlID` CheckSum, reported as UNKNOWN, is the sum of big-endian 32-bit words over `Size` bytes from
   record+0x20 (ROM routine 0xFFF1A794, unit 4) and reproduces 0x7F2A231F.
3. Not in the report: the boot ROM does not compare that field on the path that starts `downLoad.bin`; its only
   download-path use is the diagnostic print after a failed inflate. Confirmed by emulation (row 2).
4. The MiniOS is not found at "file 0x58FC35 and 0x60FC3D, about 8 MB apart": those offsets lie inside byte
   tables of two 0x80000-byte (512 KiB) ROM images that start at file 0x51D4F0 and 0x59D4F0 and are 0x80000 apart.
5. The report's missing instruction-level confirmation now exists for the boot gate and for
   `downLdrSumCheckForOuter` (0x000DC7E0–0x000DC8F0). The USB string is `downLdr:<ReadPart>open  bin file[%s].`
   (two spaces, file offset 0x290A60); the report quoted it with one space and no offset.
6. Confirmed as stated: the entry-point strings (the report's offsets for them are file offsets), the additive
   `SumCheck`/`csum` strings, the crypto stack being present but outside the updater, and the release-note
   procedure. The verdict `NO_VERIFY` stands; the enforcement of the other checks is still open.
7. CVSS assumptions: the web Manual Upgrade is an administrator function (PR:H), forging needs no special
   position (AC:L). The USB-stick variant scores 6.9 (`AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`). If the print
   channel accepted an `@SWDL` job from any network client, the score would be higher; this was not verified.
8. Environment: the job ran on the Tsinghua server itself; Unicorn only, no QEMU process started by this pass.

## Impact
An attacker who can supply an update package gets code execution on the controller at the next boot, before any
service starts and with kernel privileges, through a stage that is trusted by design: the fake `downLoad.bin`
can in turn write whatever it likes to the controller flash (`downFunc:<EssWrite>now rom image1 update...`) and
to the engine, panel and finisher modules (`downFunc:csum = %08X`). This means full and persistent control of the
device: documents that are printed, scanned or faxed can be read or altered, the network can be reached from it,
and the device can be bricked. Old versions can be reinstalled just the same.

## Suggested Remediation
1. Sign the package (ideally each component and the `dlID` record) with a vendor private key and verify the
   signature in the boot ROM before the inflate and the jump, and in `downLdr` before every flash write, against
   a public key (or its hash) stored in the controller; refuse unsigned images.
2. Keep a monotonic version counter in protected storage and reject packages below it, instead of the
   `VersionCheck Disabled` / `productId no check mode` service switches; remove those switches from production
   images.
3. Treat additive sums as what they are (transport integrity) and do not rely on zlib's Adler-32, the 4-byte
   tag or the post-write `flashVerify` for authenticity.

## References
- Firmware URL: https://download.support.xerox.com/pub/drivers/D136/firmware/_alloperatingsystems/pt_BR/Xerox_D136_CopierPrinterSW_35_02_21.zip
- Firmware ID: B10-03 (queue entry `cve_reports/_queue/B10-03.json`, verdict `NO_VERIFY`)
- Scripts and logs: `poc/` (`README.md`); full-system attempt record: `emulation_evidence/README_run.md`
