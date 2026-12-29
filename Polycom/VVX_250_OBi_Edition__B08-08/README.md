# Polycom VVX 250 OBi Edition — Unsigned firmware package manifest allows re-targeting signed sections to other flash partitions (persistent denial of service)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 5.9 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:N/A:H` |
| Affected firmware | OBi_Edition-6-4-3-10072.fw (6.4.3.10072) |
| SHA-256 | bf102ca89feab5b83aaf6808004aac7f93ceb0fc52850e2dadbd8ed1dda7f2fe |
| Vendor | Polycom |
| Firmware ID | B08-08 |
| Report date | 2026-12-28 |

## Summary

The firmware update engine in `root/obi/obiapp` verifies a real asymmetric signature over every section body of a `Skyline_FW_PKG0` package before anything is written to flash, but the package manifest — the 0x400-byte header and the 0x40-byte section entries whose `type` byte selects the destination partition — is not covered by any signature. It is protected only by an MD5 whose salt is a hard-coded string in the binary, so anyone holding the firmware can recompute it. An attacker who can intercept and replace the package on an unencrypted provisioning download path (plain HTTP or TFTP; `AC:H`) or who controls the provisioning / TR-069 ACS server can therefore re-type a genuinely signed section without changing a single signed byte: declaring the signed application image as type 5 directs the installer's raw MTD writer (`0x6ac00`) to erase and overwrite the 32 MiB BootROM partition with 37.8 MB of application data, and declaring the signed BootRom/kernel image as type 3 directs the UBI writer (`0x69dc8`) to write a kernel image into the application UBI volume. Because every section body remains unmodified, the body signature still verifies, leading to persistent denial of service (corrupted BootROM or application volume) rather than arbitrary code execution.

## Vulnerability Details

### Package layout and update flow

A `Skyline_FW_PKG0` package starts with a 0x400-byte header: magic, a 16-byte digest at 0x28, a salt length/selector word at 0x3c, the version string at 0x40, the section count at 0x80, the package length at 0x84 and 0x40-byte section entries from 0xc0 (`type`, `flags[1]` = zlib, `flags[2]`, `flags[3]` = install flag set by the pre-check, `offset`, `flash_dst`, `size`, plain MD5 of the body at +0x10). Each section begins with a 0x40-byte preamble (body MD5 at +0x10, salted section digest at +0x20, and at `+0x30..+0x3f` an exact copy of the first 16 bytes of the manifest entry — `type`, `flags[1..3]`, `offset`, `flash_dst`, and total section `size` at `+0x3c`) followed by the body at `+0x40`. The body carries the signed image: a 600-byte text header (`Application`/`BootRom`, version, `Checksum=...;SigMax=4;Sig_4=<64 bytes>`) and the payload at +0x258 (a `Linux-2.6.27.18` uImage, or the application root filesystem); when `flags[1] == 1`, the body in the package consists of a 4-byte uncompressed-length field followed by a zlib stream that decompresses into that signed image.

Provisioning (PROV, HTTP/HTTPS/TFTP) and TR-069 downloads converge on `obiapp` 0x706f8 (callers 0x72c10, 0x73fc4), which runs the pre-check 0x6fcd0 and then the installer 0x700bc. All addresses below are virtual addresses in `root/obi/obiapp` (6,657,900 bytes, ARM EABI5, stripped).

### The manifest is protected only by a salted MD5 with a hard-coded salt

`hdr_check` at 0x6c574, called as `hdr_check(0x28, header, 1024)` from 0x6fd6c, computes

```
MD5( "Goodbye! Reboot Now"                      # .data 0x5754e8, strlen() = 19
   || header[0:1024] with the digest @0x28 zeroed
   || SBOX[sel : sel + sb] )                    # .rodata 0x2d7e6f + sel, AES S-box
        sb = header[0x3c] & 0x7f,  sel = (header[0x3c] >> 1) & 0x80
```

and compares it with the stored digest (returning 1 on match, 0 on mismatch). The per-section check `sec_check` at 0x6c6cc (called from 0x6fdc8) requires the manifest entry `size` to equal `*(u32*)(preamble + 0x3c)` and then calls `0x6c574(0x20, section, size)` to verify `MD5("Goodbye! Reboot Now" || section[0:size] with digest @0x20 zeroed)` against `preamble + 0x20`. Both checks fail closed (`header error ...`, `FW: Pack CheckSum Error@ %d`), but neither uses an asymmetric key or any device-specific secret: the first salt is a constant string in `.data` and the second salt is a slice of a public constant table in `.rodata`. Both digests of the official package were reproduced bit-exactly offline and confirmed by executing `obiapp`'s unmodified ARM routines dynamically (see Proof of Concept and Emulation Verification).

![image](image/1.png)

### The destination partition comes from the unsigned `type` byte

The installer reads `type`, `offset`, `size` and `flash_dst` from the manifest entry (0x70190-0x701bc, setting `(r7, r8) = (pkg + offset + 0x40, size - 0x40)`) and dispatches on `type`: 5 -> `BootROM1-nand`/`BootROM2-nand` (partition lookup at 0x703c8, raw MTD write 0x6ac00 at 0x70528), 3 -> `ubi-app1`/`ubi-app2` (partition lookup at 0x7045c, UBI volume write 0x69dc8 at 0x70574, skipping `*(u32*)(img+8)` = 0x258 header bytes), 2 -> `uboot-config-nand` (mtd index 0, treated as "not found"), anything else -> lookup of `all` fails; only types 5 and 3 reach a write. Before verifying the signature, the installer checks `flags[1]` (0x701f4-0x701fc and 0x70400-0x70414): for uncompressed sections (`flags[1] == 0`, section 0) `(r7, r8)` stays `(pkg + offset + 0x40, size - 0x40)`; for zlib-compressed sections (`flags[1] == 1`, section 1) execution branches to `0x70418..0x704c8`, where `0x70010` decompresses those `size - 0x40` (`34,027,593`) compressed bytes into the `37,839,448`-byte image and replaces `(r7, r8)` with `(decompressed_buf, decompressed_len)`. The asymmetric signature is verified at a single call site, 0x702a8 (`0x21350` -> `hwSigVerify` 0x1d738), over `(r7, r8)` — i.e., over the `37,839,448`-byte decompressed image (or `size - 0x40` raw body bytes when uncompressed) — and never over the outer `0x400`-byte manifest or `0x40`-byte section entry. On failure it logs `[PROV] Invalid signature!!!!` and aborts without writing. The partition table at `.data` 0x5754fc lists `BootROM1-nand` (mtd1, 0x00800000, 32 MiB), `BootROM2-nand` (mtd2, 0x02800000, 32 MiB), `ubi-app1` (mtd4, 0x04800000, 60 MiB) and `ubi-app2` (mtd5, 0x08400000, 60 MiB).

![image](image/2.png)

![image](image/3.png)

Because the signature covers only the section image (`(r7, r8)`) and nothing outside it, the signer authorises "these image bytes", while the installer writes them to the partition selected by an attacker-forgeable manifest field. On the raw MTD path (`0x6ac00`), the writer erases the target partition (`0x6a234`, size taken from the partition table) and writes erase-block by erase-block until the partition end (`0x6a8c4`), so an oversized image fills all 32 MiB and returns `-99` with data left over. On the UBI path (`0x69dc8`), the writer attaches the UBI volume and writes the payload without checking whether it is an application filesystem or a kernel image.

### What is and is not attacker-controlled

* `type` (and `flash_dst`) in the outer 0x400-byte header is freely chosen: `sec_check` (`0x6c6cc`) reads the section preamble at `pkg + offset` rather than cross-checking `entry.type` against `preamble[0x30]`, so re-typing a signed section in the 0x400-byte header requires updating only the header MD5 at `0x28`.
* `size` cannot be changed: `0x6c6cc` enforces `size == *(u32*)(preamble + 0x3c)`, and `size - 0x40` feeds either `0x70010` (zlib decompression) or `0x702a8` (`0x21350`) directly, so truncation ("partial overwrite") and extension are both rejected.
* `offset` must satisfy `offset + size <= package length` (0x6fd98-0x6fda8).
* Section selection and order are free, and "new package" detection is only a 16-byte MD5 identity compare against the last installed header (0x6c4ec), so older signed sections can be re-packaged (component downgrade; lower severity, not the subject of this report).

## Proof of Concept

Scripts in `poc/` verify the digest construction offline and dynamically execute `obiapp`'s unmodified ARM verification routines without touching a real phone or network:

1. `python3 poc/verify_digests.py OBi_Edition-6-4-3-10072.fw` — recomputes the header and section digests with the recovered salt and shows that they match the stored values, and that `Sig_4` lives inside the decompressed section image only.
2. `python3 poc/forge_manifest.py OBi_Edition-6-4-3-10072.fw [--out forged.fw]` — changes the application section's `type` from 3 to 5 (and `flash_dst` to 0x00800000) in the 0x400-byte manifest, recomputes the header digest at `0x28`, and verifies that all section digests remain valid with 0 bytes modified outside `header[0:0x400]`.
3. `python3 poc/verify_manifest_emu.py <extracted_obiapp> OBi_Edition-6-4-3-10072.fw` — loads the unmodified `obiapp` ELF segments into Unicorn (ARM32 LE) and executes `hdr_check` (`0x6c574`) and `sec_check` (`0x6c6cc`) directly on the original, un-restamped, forged, and truncated headers/sections.

![image](image/4.png)

![image](image/5.png)

## Emulation Verification

* **Level 1 — Full-system QEMU (`emulation_evidence/`, `README_run.md`).** `emu_boot_probe.py` classifies the merged rootfs (kernel CPIO + UBIFS `/usr/local`) as `armel/glibc`, `outcome=NoWebDaemon`. The vendor `Linux-2.6.27.18` BCMRING kernel produces no serial output on QEMU `-M virt`. Booting under `qemu-system-arm -M virt -cpu cortex-a15 -m 768M` with `Linux 6.1.0-50-armmp`, the unmodified vendor `/sbin/init`, `polylauncher`, `polyupdater`, `obid`, and `obiapp` start; `obiapp` logs `[SL] HW Board Dectected VVXEM50` and `[SL]  App Version: 6.4.3.10072`, but exits with `SIGSEGV` (`status=139`) after `NAND flash identification failed` and missing board-specific MTD/UBI/hwdesc devices (`/dev/ubi_ctrl`, `/dev/mtd1`, `/dev/mtd2`, `/ffs0/hwdesc.bak`). Consequently, end-to-end HTTP/TFTP provisioning and NAND/UBI flash writes cannot be completed in full-system QEMU.
* **Level 2 — Function-level ARM execution of unmodified `obiapp` (`poc/verify_manifest_emu.py`, output in `emulation_evidence/l2_unicorn_manifest_check.txt`).** Loading `obiapp`'s unmodified `PT_LOAD` segments (`.text`, `.rodata` S-box at `0x2d7e6f`, `.data` salt `"Goodbye! Reboot Now"` at `0x5754e8`, and internal MD5 functions `0x1b90cc`/`0x1b9c84`/`0x1b9d50`) into Unicorn ARM32 and calling `hdr_check(0x28, hdr, 1024)` (`0x6c574`) and `sec_check(sec, size)` (`0x6c6cc`) confirms:
  * Original header (`section 1 type=3, dst=0x08400000`): `hdr_check` returns **`1` (ACCEPTED)**.
  * Re-typed header (`section 1 type=3->5`, digest at `0x28` untouched): `hdr_check` returns **`0` (REJECTED)**.
  * Forged header (`section 1 type=3->5, dst=0x00800000`, salted MD5 at `0x28` recomputed): `hdr_check` returns **`1` (ACCEPTED)**, and `sec_check` on both untouched sections returns **`1` (ACCEPTED)**.
  * Truncated-size control (`declared_size=0x1000 != preamble+0x3c`): `sec_check` returns **`0` (REJECTED)**.

![image](image/6_emulation.png)

| Claim | Static evidence | Dynamic result |
|---|---|---|
| `obiapp` 6.4.3.10072 userspace boots; NAND/UBI absence blocks live provisioning | `obi.sh` -> `obiapp`, `/dev/mtd*` & `/dev/ubi_ctrl` opens | **Confirmed** in L1 QEMU (`App Version: 6.4.3.10072`, `status=139` after missing NAND/UBI) |
| Manifest `hdr_check` (`0x6c574`) accepts re-typed section (`type 3->5`) once salted MD5 is recomputed | `.data` salt `0x5754e8` + `.rodata` S-box `0x2d7e6f` | **Confirmed** in L2 ARM execution (`orig=1`, `tampered=0`, `forged=1`) |
| `sec_check` (`0x6c6cc`) passes untouched sections and rejects `size` truncation | `cmp r5, r4` at `0x6c6f0` | **Confirmed** in L2 ARM execution (`sec0=1`, `sec1=1`, `trunc=0`) |
| Decompressed body passes `hwSigVerify` (`0x702a8`) and `type 5` erases/overwrites `BootROM1/2-nand` (`0x6ac00`) | Disassembly of `0x70190..0x70574` and `0x6a234`/`0x6a8c4` | **Static only** (no BCMRING NAND/hwdesc keys or bootloader A/B fallback in QEMU) |

## Impact

Expected device behaviour from the verified installer flow (`0x700bc`), causing persistent denial of service without forging any asymmetric signature:

* **BootROM variant (`type 3 -> 5`):** `0x70418` decompresses the untouched 37,839,448-byte application image, `0x702a8` verifies its vendor signature, and `type 5` dispatches to `0x6ac00`, which erases the 32 MiB `BootROM1-nand` (or `BootROM2-nand`) partition and writes application bytes until partition end (`-99`). The BootRom switch helper `0x6fb90` (`PROV_switch_bootrom`, called at `0x703a8`) can also mark the new slot active; exact hardware bootloader A/B fallback behaviour lies outside this firmware image and was not dynamically tested.
* **Application variant (`type 5 -> 3`):** writes the 10.4 MB signed kernel image into `ubi-app1`/`ubi-app2` via `0x69dc8`, leaving that application UBI slot unbootable.

There is no arbitrary code execution and no confidentiality loss because every written byte remains vendor-signed. CVSS 3.1 is scored at **5.9** (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:N/A:H`) for network man-in-the-middle replacement over unencrypted HTTP/TFTP provisioning (`HTTP` at `0x2d6354`, `TFTP` at `0x2d634c`); if the attacker is limited to an adjacent Layer-2 segment (ARP/DHCP spoofing), the score is **5.3** (`AV:A/AC:H`), whereas if the provisioning or TR-069 ACS server itself is compromised/attacker-controlled, `AC:L` yields **7.5** (`AV:N/AC:L`).

## Suggested Remediation

1. Sign the manifest: verify an asymmetric signature over the 0x400-byte header and all section entries (`type`, flags, `offset`, `size`, `flash_dst`) together with the bodies before any flash erase/write, or cryptographically bind each signed image header to its permitted destination partition type.
2. Cross-check `entry.type` against both `preamble[0x30]` and the signed inner 600-byte image header (`Application` vs `BootRom`) before dispatching to `0x6ac00` or `0x69dc8`.
3. Enforce TLS with certificate validation for remote provisioning and add a monotonic anti-rollback counter inside the signed metadata.

## Verification notes

Re-verified from the real firmware (`sha256 bf102ca8...7f2fe`): package header/section table; zlib-decompressed application image (`37,839,448` bytes) and UBIFS extraction (`root/obi/obiapp`, `obicmd`, `cwmpd_min`, `repart.sh`, `auto_mount.sh`); `obiapp` disassembly (`llvm-objdump -d`, virtual addresses; file offset = `vaddr - 0x8000` for `.text`/`.rodata`, `vaddr - 0x10000` for `.data`); single signature call site `0x702a8` (after optional zlib decompression at `0x70418` -> `0x70010`); `0x6ac00` and `0x69dc8` called only from the installer; `hdr_check`/`sec_check` reproduced bit-exactly and executed dynamically under Unicorn ARM32.

Differences from the initial static triage report (`analysis_batch_08/runs/B08-08/report.md`):

1. **Salt.** The triage report read `.rodata` bytes `81 0E` using the wrong segment offset for `.data` `0x5754e8` and stated the digests could not be reproduced. The true salt at `.data` `0x5754e8` is `"Goodbye! Reboot Now"` (19 bytes); combined with the `.rodata` AES S-box slice (`0x2d7e6f + 128`, 85 bytes), the header and section digests reproduce bit-exactly.
2. **Truncated `size` ("partial overwrite") is not possible.** `0x6c6cc` requires `size == *(u32*)(preamble + 0x3c)` (confirmed dynamically: truncated `size` returns `0`), and `size - 0x40` feeds decompression (`0x70010`) and signature verification (`0x702a8`), so any truncation or extension breaks verification.
3. **Unknown types do not write.** `0x6b200("all")` fails the partition lookup and aborts; type 2 (`uboot-config-nand`, mtd index 0) also aborts.
4. **Write paths & oversized write.** Raw-MTD helpers `0x6ac8c`/`0x6acd8` (`-> 0x6a8c4`) are used only by `0x6fb90` (`PROV_switch_bootrom`, called from installer `0x703a8`). Writing the 37.8 MB application image to a 32 MiB BootROM partition erases and fills all 32 MiB before `0x6a8c4` returns `-99`.

Not dynamically verified: `hwSigVerify` with on-device `/ffs0/hwdesc` keys, actual NAND/UBI flash erasure, and hardware bootloader A/B fallback.

## References

- Firmware URL: https://downloads.polycom.com/voice/obi/6-4-3-1/OBi_Edition-6-4-3-10072.fw
- Firmware ID: B08-08
- Previous analysis: `analysis_batch_08/runs/B08-08/report.md` (verdict `VERIFY_DATA_MISMATCH`)
- Emulation & PoC evidence: `emulation_evidence/README_run.md`, `emulation_evidence/l2_unicorn_manifest_check.txt`, `poc/`
