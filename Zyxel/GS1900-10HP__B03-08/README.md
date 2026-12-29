# Zyxel GS1900-10HP — Firmware update has no signature verification (fixed magic + CRC32 + plain-text model/version trailer only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); related: CWE-354 (Improper Validation of Integrity Check Value) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `GS1900-10HP_2.90(AAZI.4)C0.zip` → `runtime-GS1900-10HPv2-V2.90(AAZI.4).bix` (V2.90(AAZI.4)C0, model code `AAZI`) |
| SHA-256 | zip `15d276515977f950aeef5b0c6b89a25000624dc40ca58e4d60b37e2e7d1b1b4e`; .bix `de7de7e2e1e4e59f84e4f6b38d9c9071d782b2da3981ccf11d3359df21210e94` |
| Vendor | Zyxel Communications Corp. |
| Firmware ID | B03-08 |
| Report date | 2026-12-29 |

## Summary

The GS1900-10HP firmware image (`*.bix`) is accepted by the device's update chain after only three checks: a fixed 32-bit "signature" magic (`0x83800000`, returned by a two-instruction function), two plain CRC-32 values stored inside the image itself, and a plain-text `VERS` trailer that names the supported model codes and version. No digital signature, MAC or key is involved anywhere in the web-upload (`/cgi-bin/httpupload.cgi`) or TFTP (`copy tftp`, web upgrade page) paths. An attacker who can supply an image — an authenticated management user over HTTP, or anyone on the path of an unauthenticated TFTP download — can therefore flash arbitrary kernel/initramfs content that passes every check and obtains persistent code execution on the switch.

## Vulnerability Details

**Image format** (all fields big-endian; see `poc/imageforge.py`):

| Offset | Size | Content of the vendor image |
|---|---|---|
| 0x00 | 4 | magic `0x83800000` — the only "signature" the device knows |
| 0x04 | 4 | header CRC-32 (`zlib.crc32` over bytes 0x00–0x3F with this field zeroed) = `0xc2816058` |
| 0x08 / 0x0C | 4 / 4 | time stamp / data length = 6088281 (file size − 64, i.e. everything after the header) |
| 0x10 / 0x14 | 4 / 4 | load address `0x80000000` / entry point `0x8026f000` |
| 0x18 | 4 | data CRC-32 (`zlib.crc32` over bytes 0x40 … 0x40+len, trailer included) = `0x50f9da01` |
| 0x1C / 0x20 | 4 / 32 | OS=5, CPU=5, type=2, compression=1 (gzip) / image name `V2.90.4` |
| 0x40 | 6 088 281 | gzip'ed kernel with built-in initramfs, followed by the 545-byte trailer `VERS\nV2.90(<model>.n) | <date>\n…` |

**Where the checks live** (MIPS32 BE, uClibc 0.9.28; annotated listings in `poc/dis/`):

- `/sqfs/lib/libfds.so.0.0` `fds_sys_firmwareMagicNumber_ret` @0x58c0 — `jr $ra; lui $v0, 0x8380`: a hard-coded constant, not a key.
- `/sqfs/lib/libsal.so.0.0` `sal_sys_fwImageCrc32_check(path)` @0x2c288 — reads the 64-byte header, compares word 0 with the magic (mismatch → `0x2d`), recomputes the header CRC-32 with field 0x04 zeroed (`0x2c`), then CRCs the `hdr[0x0C]` data bytes in 64 KiB blocks and compares with `hdr[0x18]` (`0x2c`); `0` means *valid*.
- `/sqfs/lib/libsal.so.0.0` `sal_sys_fwImageVer_check(path)` @0x2bdb8 — magic + header CRC again, then reads the last 4 KiB of the image, locates `VERS\n`, finds the trailer line whose model code (line[6..10), here `AAZI`) equals the device's and compares its version string with the running firmware version from the board table (`sal_sys_boardConf_get`); `0x30` on mismatch.

![image](image/1.png)

**Web upload path** — `/sqfs/home/web/cgi-bin/httpupload.cgi` (sha256 `240c4dbd…84f5b`), `main` @0x4082dc. After the session check (`web_util_sessionFileName_get` / `web_util_sessionInfo_get`, privilege ≥ 15 required) and the multipart upload to `/tmp/upload/tmp_vmlinux.bix`, the image is validated by exactly these calls. On success the CGI creates its control files (`/tmp/http_write2partition`, `/tmp/http_write2filename`, `/tmp/cnc_img_write`) and `/sqfs/bin/polld` `handleUpgradeFw` @0x406560 runs `system("handler -f fwupgrade 1> /dev/null 2> /dev/null &")` (0x406570).

![image](image/2.png)

- 0x4087ac `sal_sys_fwImageCrc32_check` → 0x4087c0 `bnez` error page; 0x4087f0 `fread` of the 64-byte header; 0x408828 `truncate(path, hdr[0x0C] + 0x40)`; 0x408840 second `sal_sys_fwImageCrc32_check`; 0x40885c `sal_sys_fwImageVer_check`; 0x408870 `beqz $v0, 0x4089e8` = accepted.
- The user-facing messages are misleading: return `0x2d` is printed as *"Firmware Validation Error<p>Invalid image signature"* (0x408948) although it only means "word 0 != 0x83800000"; `0x2c` prints *"Invalid CRC check"*; `0x30` prints *"Device only can support firmware from %s and later version"*.
- The same two functions gate the TFTP paths inside `sal_tftp_fwImage_download` @0x45f1c (checks at 0x460c0 / 0x460dc, failure → `sal_sys_fwImageLock_give` + `unlink`).
- The accepted file is then copied byte for byte to flash: `/sqfs/bin/handler` `handleUpgradeFw` @0x406078 reads `/tmp/http_write2partition` + `/tmp/http_write2filename` and calls `sal_sys_fwImage_write("/tmp/upload/tmp_vmlinux.bix", …)` (0x4061d8/0x4061f8; `open`/`ioctl`/`write` on `/dev/mtdcharN`), then `sal_sys_dualImage_sel` (0x406248) and reboot.
- No cryptographic primitive is used by any of these functions: the verifier functions import only `fopen/fread/fclose/fseek/malloc/free/memchr/strlen/memcmp/strncmp/memset`, `sal_util_crc32_ret` and `fds_sys_firmwareMagicNumber_ret`; `sal_sys_fwImage_write` imports `open/ioctl/write/…`. (`libsal.so.0.0` does link OpenSSL EVP/PEM/MD5/SHA symbols, but only for its HTTPS certificate and hashing helpers, not for `sal_*fwImage*`.)
- **Version floor (not an authenticity check).** `sal_sys_fwImageVer_check` does contain an anti-downgrade comparison (0x2c1c0–0x2c254): a trailer version lower than the running one is rejected with `0x30`. It protects nothing, because the trailer line is plain text covered only by the CRC-32 — rewriting it to e.g. `V9.99(AAZI.9)` passes (confirmed below).

![image](image/5.png)

## Proof of Concept

Everything below runs offline on the server against the real image (scripts in `poc/`, steps in `poc/README.md`):

1. Unpack the release (`poc/unpack.py`): ZIP → `.bix` → gzip kernel → inner gzip @0x28A000 → CPIO initramfs → `sqfs.img` (SquashFS 3.1 with the magic changed from `sqsh` to `qshs`; restored on a copy, unpacked with an LZMA-aware `unsquashfs` shim).
2. Forge images with `poc/imageforge.py`: flip one payload bit, then recompute the two CRC-32 fields — no secret is needed (`restamp(vendor) == vendor` byte for byte).
3. Drive the device's own checker: `poc/make_l2_harness.py` replaces `main` of a scratch copy of `httpupload.cgi` with a loop that prints `sal_sys_fwImageCrc32_check(argv[i])` and `sal_sys_fwImageVer_check(argv[i])`; the two library functions stay as shipped.
4. `poc/run_l2.sh <rootfs> <harness> <imgdir>` runs it under `qemu-mips` inside a read-only `bwrap` jail (`--unshare-all`, `/lib` materialised from the firmware, no network).

| image (`poc/forge_output.txt`) | difference to the vendor image | `Crc32_check` | `Ver_check` |
|---|---|---|---|
| 01_vendor.bix | none | 0x0 | 0x0 |
| 02_bitflip_nocrc.bix | 1 payload bit (0x2040), CRC fields untouched | 0x2c | 0x0 |
| **03_forged.bix** | **1 payload bit + both CRC-32 fields recomputed** | **0x0 (accepted)** | **0x0 (accepted)** |
| 04_forged_hdrwrong.bix | forged, header CRC left stale | 0x2c | 0x2c |
| 05_badmagic.bix | magic `0x83800001`, CRCs recomputed | 0x2d | 0x2d |
| 06_version_spoof.bix | bit flip + trailer line `V9.99(AAZI.9)` | 0x0 | 0x0 |
| 07_downgrade.bix | payload untouched, trailer line `V2.90(AAZI.3)` | 0x0 | 0x30 |
| 08_model_spoof.bix | payload untouched, trailer model `ZZZZ` | 0x0 | 0x30 |

`03_forged.bix` (sha256 `4e076407046a2a9a7337ca6cffa2eeab4b80b633ae99e2543c4cc7a4f83c1542`, 9 bytes different from the vendor file) differs from a real attack only in *what* is changed: an attacker repacks the gzip'ed kernel/initramfs with a backdoor and re-stamps the same two fields.

## Emulation Verification

**Level 1 — full-system QEMU (earlier run recorded in `emulation_evidence/`, 2026-12-28; re-verified, not repeated).** `qemu-system-mips -M malta -cpu 24Kf` with the Debian `vmlinux-4.19.0-21-4kc-malta` kernel and the firmware's own initramfs (original CPIO + `pcnet32`/`mii` + a small helper that configures the NIC and execs the vendor `/sbin/init`). The vendor `/etc/rc` runs unmodified, but its `boa … -d` invocation fails in the VM, so the vendor binary was started by hand as `/bin/boa -c /etc`; `curl http://127.0.0.1:50675/` (hostfwd → 192.168.1.254:80) returns `HTTP/1.1 200 OK`, `Server: Hydra/0.1.8`, and a body byte-identical to `/sqfs/home/web/index.html` (sha256 `fc427a36…8ad`); `GET /cgi-bin/dispatcher.cgi?cmd=0` returns the 5162-byte login page. This proves the management web server of this image is live in emulation, but it did **not** exercise the upgrade: the emulated switch has no MTD, the vendor 2.6.19 kernel modules do not load under 4.19, and `initd`/`cli` segfault, so no configuration database exists and no login or upload was attempted. `SHA256SUMS` over the evidence files: 64/64 OK.

![image](image/4_emulation.png)

**Level 2 — qemu-user, the device's own verifier (run for this report).** Real `qemu-mips` 10.2.1, `bwrap` jail, `poc/run_l2.sh`; raw output in `poc/l2_run_A_as_shipped.txt` and `poc/l2_run_B_boardconf_standin.txt` (the result lines of a second run from a clean scratch directory are identical).

![image](image/3_emulation.png)

- With the libraries exactly as shipped, `sal_sys_fwImageCrc32_check` already accepts the forged image (`03_forged.bix → 0x00000000`) and rejects the un-restamped one (`0x2c`) and the wrong magic (`0x2d`). `sal_sys_fwImageVer_check` returns `-1` for every image because its first step, `sal_sys_boardConf_get`, needs the flash-backed configuration database (SysV shared memory `/cfgshm`) which user mode cannot provide (`[SHM] shm open fail error=Invalid argument`).
- Second run with `L2_LIBSAL=<scratch copy>` (`poc/make_boardconf_shim.py`): the 64-byte body of `sal_sys_boardConf_get` is replaced by *strcpy(buf+0x48, "V2.90(AAZI.4)"); return 0* — the identity of a GS1900-10HP running this very firmware (model code = `version+6` = `AAZI`). Every other byte of `libsal.so.0.0`, including both verifier functions, is unchanged. `sal_sys_fwImageVer_check` then executes its full logic and gives the table above: forged image accepted, lowered trailer rejected (`0x30`), spoofed higher trailer accepted.

| static claim | emulation result |
|---|---|
| magic is a constant, CRC-32 are the only integrity values | `03_forged.bix` → `Crc32_check=0`, `Ver_check=0`; stale CRC → `0x2c`, wrong magic → `0x2d` |
| trailer model code is a white-list | `08_model_spoof.bix` → `Ver_check=0x30` |
| version floor exists but is unauthenticated | `07_downgrade.bix` → `0x30`, `06_version_spoof.bix` → `0x0` |

Not verified dynamically: the HTTP upload itself (needs a management session, hence the config database), the `polld`/`handler` hand-off, the flash write and the boot of a forged image.

## Verification notes

Re-verified on a fresh extraction with `llvm-objdump`, the GOT-annotated listings (`poc/mips_annot.py`) and the two emulation runs. The NO_VERIFY conclusion of `analysis_batch_03/runs/B03-08/report.md` stands; corrections to that report:

1. File names: the library called *libfw.so* is `/sqfs/lib/libsal.so.0.0` (no `libfw.so` exists in the image); *binA.bin* is `/sqfs/home/web/cgi-bin/httpupload.cgi`; *cand_03ff2c.bin* is `/sqfs/bin/handler`; `handler -f fwupgrade` is issued by `/sqfs/bin/polld`, not by boa.
2. Header fields: the report's `word[0xC]` / `word[0x18]` are byte offsets 0x0C (length) and 0x18 (data CRC-32), i.e. word indexes 3 and 6; data is CRC'd in 0x10000-byte blocks, not 0x100000.
3. `sqfs.img` is not a "scrambled superblock": it is a standard big-endian SquashFS 3.1 whose 4 magic bytes were changed to `qshs` and whose blocks mix LZMA-alone and zlib; with the magic restored on a copy the complete tree (404 + 45 files) unpacks, so all addresses above come from the real files rather than from a stream-by-stream reconstruction.
4. Issue #2 (*"no version ordering"*) is wrong in its premise: a version floor exists at 0x2c1c0–0x2c254. The conclusion that downgrade protection is ineffective is nevertheless right, for a different reason — the trailer it reads is attacker-controlled (shown in emulation).
5. `sal_sys_fwImageVer_check` does not check the data CRC-32 (only magic, header CRC and trailer); image 02 shows `Ver_check=0` with a corrupted payload.

## Impact

An attacker with a management account (default deployments use HTTP, so credentials can also be sniffed) — or an on-path attacker during a `copy tftp` / TFTP-page upgrade, which needs no credentials at all — can install an arbitrary firmware: persistent root code execution that survives reboots and configuration resets, a backdoor in the kernel or initramfs, or simply a bricked switch. Integrity of every other control on the device (HTTPS, AAA, 802.1X) is void once the image is attacker-controlled.

CVSS: `PR:H` because the web upload path requires an authenticated management session with privilege level ≥ 15 (`httpupload.cgi` 0x4084bc–0x408574: missing session file → `Not authorized`, session privilege `< 0xf` → `Insufficient privileges to complete the operation.`); the on-path TFTP variant would be `AV:N/AC:H/PR:N/UI:R`, same impact.

## Suggested Remediation

1. Sign the `.bix` payload (e.g. an ECDSA/RSA signature over the full image in a new header or trailer field) and verify it in `sal_sys_fwImageCrc32_check` / `sal_tftp_fwImage_download` with a public key stored in the bootloader or a read-only partition, *before* any file is written to flash.
2. Replace CRC-32 with a cryptographic digest and keep the version floor, but compute it over signed metadata instead of the plain-text trailer.
3. Drop or authenticate the plaintext TFTP upgrade path (prefer HTTPS with certificate validation).

## References

- Firmware URL: https://download.zyxel.com/GS1900-10HP/firmware/GS1900-10HP_2.90(AAZI.4)C0.zip
- Firmware ID: B03-08
- Original analysis: `analysis_batch_03/runs/B03-08/report.md` (verdict NO_VERIFY)
- Emulation evidence: `emulation_evidence/README_run.md` (full-system boot), `poc/l2_run_*.txt` (qemu-user verifier runs)
