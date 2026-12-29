# Lorex LNR300 Series NVR — Firmware update has no signature verification (XOR-obfuscated header + additive checksums only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); related: CWE-354 (Improper Validation of Integrity Check Value), CWE-798 (hard-coded FTP credentials), CWE-319 (cleartext FTP download) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (FTP path, see Impact for the other paths) |
| Affected firmware | `LNR300_SERIES_FIRMWARE_4CH_8CH_V2.2.7.zip` → `digicap.dav` (V2.2.7 build 131218, LNR340/LNR380; `Version` entry `2.2.7.9`) |
| SHA-256 | zip `07218fcaf3adf6d20d67f2a09f050732793a5da28f1c79e935d8c51978e2ed4c`; `digicap.dav` `7245377c52cce8148f5af95c9402fe506327dcacfb7eb7102dc1e784c2df9a66` |
| Vendor | Lorex Technology |
| Firmware ID | B08-07 |
| Report date | 2026-12-29 |

## Summary

The NVR accepts a firmware update package (`digicap.dav`) after checking only a fixed magic, two plain byte-sum
"checksums" stored inside the package, a few compatibility bytes and the vendor string `"Lorex"`. There is no digital
signature, MAC or secret anywhere in the chain. The 1076-byte header is "protected" by XOR with a 16-byte key that is
stored in cleartext in the updater itself (`hicore`). An attacker who can supply the image — an on-path attacker
substituting the plaintext FTP download (the device logs in with hard-coded credentials), or a user with the upgrade
privilege — can therefore install arbitrarily modified firmware, which the device activates at the next boot.

## Vulnerability Details

**Component**: `/home/app/hicore` (9 458 180 bytes, ARMv7 EABI5, uClibc, stripped, sha256 `59a72a95…22871`), upgrade
module `system/upgrade/upgrade.c` (log tag). The device runs Linux 2.6.37 on a TI DaVinci board.

**Container format** (`poc/dav.py` decodes and re-computes everything):

| Offset | Size | Content of the vendor image |
|---|---|---|
| 0x00 | 4 | magic `SWKH` (`0x484B5753`) |
| 0x04 | 4 | `header_check_sum` = sum of bytes `[0x0C,0x434)` = `0xBDA2` |
| 0x08 / 0x0C | 4 / 4 | `header_length` = 1076 / file count = 23 |
| 0x10 / 0x14 | 4 / 4 | language 1 / device_class 0x10 (must equal the device table) |
| 0x18 … 0x2B | 20 | oemCode and compatibility bytes, `0xFF` = wildcard (this image: all `0xFF`) |
| 0x31 | 5+ | `devDes` = `"Lorex"` |
| 0x40 | 23 × 0x2C | per file: `name[36]`, `size` (u32 at +0x24), `checkSum` (u32 at +0x28 = byte sum of the file) |
| 0x434 | 13 709 624 | the 23 files (`hicore.tar.gz`, `uImage`, `app.tar.gz`, `rootfs.img`, `start.sh`, …) |

The whole header is XOR-ed with the 16 bytes at `hicore` `.rodata` 0x6D49F4
(`ba cd bc fe d6 ca dd d3 ba b9 a3 ab bf cb b5 be`), byte *i* with `key[(i % 16 + i / 16) % 16]` (`convertFirmHeader` @0xF4AC0).
All 23 stored file sums and the header sum re-compute correctly for the vendor image.

**Verification chain** (unmodified vendor code; listing in `poc/static/`):

1. `readFirmHeader` @0xF87A8 reads 0x40 bytes, decodes them and reads the 23 entries.
2. `checkFirmware` @0xF83B0 decodes the header in place, sums the bytes, compares the magic, `header_length`, the
   stored sum, the language / device_class / oemCode fields against the device table at 0xFC90BC and finally runs
   `memcmp(header+0x31, "Lorex", 5)`. Returns 0 = accepted, 3 = rejected.
3. `sys_upg_write_flash_one_file` @0xF6350 (and `sys_upg_write_flash_files` @0xF69C0, loop 0xF6B6C–0xF6B7C) opens
   the destination (`fopen64`, mode `"wb"` in the one-file function), sums the file bytes and compares the result with
   `checkSum` from the entry; if equal the same buffer is written. Mismatch logs
   `iChkSum=0x%x,pFileHead[%d].checkSum=0x%x error!!!` (upgrade.c line 1371).

Neither function contains any cryptographic operation: the only data operations are XOR with a hard-coded key, byte
addition and `memcmp` (the complete bodies are in `poc/static/checkFirmware_disasm.txt` and
`poc/static/write_one_file_disasm.txt`). The first analysis additionally reports that the RSA code embedded in
`hicore` (CyaSSL) is never called from the upgrade module; I did not re-check that part.

![image](image/1.png)

![image](image/2.png)

**Delivery paths** (per the first analysis; I confirmed the strings and the code references, not each handler):
Web/PSIA `remoteUpgrade` / `sysUpgradeBasic`, NetSDK `NETCMD_UPGRADE` (TCP 37777), local GUI upgrade, and an FTP
download. The FTP path is the only one that needs no device credentials: `sys_upg_net` @0xF8CDC,
`sys_upg_ftp_check_version_ex` @0xF96D8 and the function at 0xF9F18 load `"hikvision"`, `"HV2013vis@n"` and
`"RETR %s"` from `.rodata`; the default server `72.167.183.48` is referenced at 0xF9F0C and by the GUI code.

![image](image/3.png)

## Proof of Concept

`poc/forge.py` builds `forged.dav` from the vendor image without any secret: one line of the boot script `start.sh`
is replaced by `chmod 4777 /bin/busybox` (same length), the byte sum of that entry and the header sum are recomputed
and the header is re-XORed. `tampered_stale_sum.dav` has the same modification but keeps the old entry sum.

```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
cd poc && python3 -I build.py LNR300_SERIES_FIRMWARE_4CH_8CH_V2.2.7.zip ../_work   # unpack, forge, build harness
python3 -I matrix.py . ../_work/l2                      # Level 2 (qemu-arm + bwrap jail)  -> l2_log.txt
mkdir -p ../_work/fs && python3 -I fs_run.py build ../_work/rootfs/fs ../_work/l2 ../_work/fs
python3 -I fs_run.py run ../_work/fs                    # full system, in-guest run       -> console.log
```

| Image | `checkFirmware` | `sys_upg_write_flash_one_file(start.sh)` |
|---|---|---|
| `orig.dav` | 0 | 0, file written == vendor `start.sh` |
| `forged.dav` (recomputed sums) | **0** | **0, file written == modified `start.sh`** |
| `tampered_stale_sum.dav` (old entry sum) | 0 | 3, `iChkSum=0x13eeb … checkSum=0x13f1e error!!!`, 0-byte file |
| `badmagic.dav` (`SWKX`, sums fixed) | 3 | — |
| `baddevdes.dav` (`LoreX`, sums fixed) | 3 | — |

## Emulation Verification

**Level 1 (full system)** — the Codex record in `emulation_evidence/` and my re-run (`poc/fs_run.py`,
`poc/emu/fs_console.log`): the vendor initramfs boots on `qemu-system-arm -M virt,highmem=off -cpu cortex-a15`
(Debian `vmlinuz-6.1.0-50-armmp`, vendor BusyBox init → inittab → rcS → `/home/hik/start.sh`). The vendor kernel
(TI8148, 2.6.37) has no QEMU machine model, and `hicore` stops during start-up (`failed to open watchdog`, errno 6,
then SIGSEGV / exit 139), so the web and FTP interfaces never come up: `GET /` is reset and only inetd (21, 23)
listens. `emu_boot_probe.py` reports `NoWebDaemon`. The HTTP/FTP/SDK upload path therefore could not be driven.

**Level 2 (qemu-user) and in-guest re-run** — to execute the real checks anyway, `poc/make_harness.py` copies
`hicore` and replaces only `main()` with a stub (entry point, loader and libraries untouched; 1131 bytes differ, all
inside `main`, see `poc/emu/patch_diff.txt`). The stub reads an image and calls the unmodified vendor functions:

```sh
bwrap --unshare-all --die-with-parent --ro-bind /usr/bin/qemu-arm /usr/bin/qemu-arm --ro-bind <l2>/jail/lib /lib \
  --ro-bind <l2>/images /images --ro-bind <l2>/hicore_stub /hicore_stub --bind <l2>/rw/home_hik /home/hik \
  --tmpfs /tmp --dev /dev -- /usr/bin/qemu-arm -L / /hicore_stub /images/forged.dav 9
```

Observed (exit code = return value of the last vendor call): `forged.dav` → `checkFirmware … returned 0`,
`sys_upg_write_flash_one_file() returned 0`, exit 0, and the backdoor line is in the file the vendor code wrote to
`/home/hik//start.sh`; `tampered_stale_sum.dav` → header 0, then `[CRIT][system/upgrade/upgrade.c #1371]:
iChkSum=0x13eeb,pFileHead[9].checkSum=0x13f1e error!!!`, returned 3; `badmagic.dav` / `baddevdes.dav` → 3.
The same three images give the same results when the stub runs natively inside the full-system VM on the vendor
rootfs (`[lab] written /home/hik/start.sh == start.sh payload of forged.dav`).

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Lab deviations: (1) the device capability table at 0xFC90BC is filled by `hicore`'s start-up code, which does not run
in the harness, so the stub sets language = 1 and device_class = 0x10 — the values of the vendor header, which must
match the real device for the vendor's own update to pass; (2) `/home/hik` in the jail / VM is a scratch directory, on
the device it is the JFFS2 partition that `start.sh` unpacks at boot. Not exercised: delivery over HTTP/FTP/SDK, the
`/dev/hikio` erase path, reboot and activation of the forged image.

## Verification notes

Re-verified against the ZIP (hash above): header decode, all 23 file sums, the `hicore` disassembly, string
references, and the dynamic runs (Level 2 three times, full system twice; the last of each from a clean scratch
directory with the packaged `poc/` scripts). The NO_VERIFY
verdict of `state/batch_08_reports/B08-07/` holds; there is no recheck report. Corrections to the first analysis:
the `"Lorex"` comparison is `memcmp` (PLT 0xD29C), not `strncmp`; `checkFirmware` has one caller (`readFirmHeader`
@0xF87A8, call at 0xF8A74), which also decodes the 0x40-byte header prefix and bounds the file count to 1–32; the
upgrade-module log lines are 1360 (`fopen`) and 1371 (checksum). The entry-point handlers, the "no rollback
protection" and the "RSA code unreferenced" statements were taken from the first analysis and not re-derived.

## Impact

An accepted image is unpacked and executed as root at the next boot, giving persistent code execution and full
control of the NVR (recorded video, credentials, the cameras managed by it). Paths: on-path substitution of the
plaintext FTP download with hard-coded credentials — `AV:N/AC:H/PR:N/UI:R` (7.5, the score above) if the operator
starts the FTP upgrade from the menu, `UI:N` (8.1) if an automatic check exists, which I did not find; an
authenticated account with the upgrade right through Web/SDK upload — `AV:N/AC:L/PR:L/UI:N` (8.8, or 7.2 with `PR:H`
if only administrators may upgrade; the permission model was not re-derived).

## Suggested Remediation

1. Sign the update package (e.g. RSA/ECDSA over a hash of header and all files) and verify the signature against a
   vendor public key stored on the device before anything is written; reject unsigned images.
2. Replace the byte sums and the XOR obfuscation by a cryptographic hash covered by the signature.
3. Fetch updates over TLS with per-device or rotated credentials, and enforce a minimum firmware version.

## References

- Firmware URL: https://www.lorextechnology.com/downloads/security-nvr/LNR300-Series/LNR300_SERIES_FIRMWARE_4CH_8CH_V2.2.7.zip
- Firmware ID: B08-07
- Evidence: `poc/` (scripts, `poc/static/`, `poc/emu/`), `emulation_evidence/` (full-system boot record)
