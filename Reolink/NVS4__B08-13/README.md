# Reolink NVS4 — Firmware images are accepted on CRC32 alone (no signature) and the USB boot-time auto-upgrade is unauthenticated

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (primary); CWE-345 insufficient authenticity verification; secondary: CWE-78 OS Command Injection (static only) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (USB path demonstrated below; the same unsigned container is also accepted from the admin web upload and the cloud OTA path) |
| Affected firmware | `NVS4_v3.6.4.473_26021144.zip` containing `NVS4.473_26021144.paks` (v3.6.4.473 build 26021144, board `NVR_NNT3NA54P`, Novatek NT98331 / NA51103, 128 MB SPI-NAND) |
| SHA-256 | zip `b270dda696110a6503c4b6e67a0c031fb62d159746682240d567ebfadad1a46c`; `.paks` `613ce97bf8cf09dd360a9431b140997d86e647d78e994cc628cbbe5409db1507` |
| Vendor | Reolink |
| Firmware ID | B08-13 |
| Report date | 2026-12-29 |

## Summary
The Reolink NVS4 NVR installs firmware from a custom `.paks` container whose only integrity
values are plain CRC32 sums: one over the whole container, one over the board header and one per
image (`loader`, `fdt`, `uboot`, `kernel`, `fs`, `app`, `logo`). The vendor flasher
`/mnt/app/update` compares those CRC32 values and then erases and writes the corresponding NAND
partitions; there is no signature, MAC or key material anywhere in the container or in the
update chain. Anyone who can recompute a CRC32 can therefore install arbitrary firmware.
One delivery path needs no credentials at all: on every boot `do_before_app` looks for
`/mnt/usb/upgrade/descriptor` plus `*.paks` on a USB mass-storage device, compares only a
version string and the board name, and runs the flasher. The whole flow was reproduced in QEMU:
a package with an attacker-modified image and recomputed CRC32 values was accepted by the
unmodified vendor boot flow and written to the (simulated) NAND; identical packages whose CRC32
values were not recomputed were rejected.

## Vulnerability Details

### 1. The flasher checks CRC32 only (`/mnt/app/update`, app partition, sha256 `7613c7dd…254a`)
Container layout (little-endian, tags spelled backwards), reproduced by `poc/paks_tool.py`:
`SKAP` header (0x14 B: `head_crc`, `total_len`, board count), `DIDB` board header (0x54 B:
`bdid_crc`, board[32], version[32], payload length, image count) and 7 `SGMI` image records
(0x58 B header + payload: `crc32`, name[32], version[32], `size`, `file_offset`, `dst_addr`).
There is no signature field and not a single byte after the last payload.

`paks_parser::parse()` in `update` (source path `new_update/file_parse.h`) performs three checks:
- `update+0x17264..0x172b0`: `bc_gen_crc(0, file+8, size-8)` must equal `head_crc`, otherwise
  "paks crc check failed, crc_value(0x%x), head_crc(0x%x)" (string at `update+0x1a7ec`).
- `update+0x173c0..0x173ec`: the same over the board header (`DIDB+4`, covers `file[0x1c:]`).
- `update+0x17430..0x175a8`: for every image record, magic `SGMI`, then
  `bc_gen_crc(0, record+0x58+file_offset, size)` must equal the stored `crc32`
  (`bl 0x128d0` at `update+0x174a8`, `cmp r3, r0` at `update+0x174b0`), otherwise
  "img:%s crc:0x%x not match:0x%x" (`update+0x1a8aa`).

`bc_gen_crc(unsigned long, const char*, unsigned long)` at `update+0x182dc` is the ordinary
reflected CRC-32 (`tbl[(b^crc)&0xff]^(crc>>8)`, standard 0x04C11DB7 table at `update+0x1af00`)
with initial value 0 and no final XOR. Images that pass are written to the NAND offsets in
`dst_addr` ("update %s succ") and the device reboots. The imported symbols of `update` contain
no cryptographic primitive at all (dynamic symbols: `bc_gen_crc`, `Md5_encode_string`); the
RSA code in `cloud`/`device`/`netserver` belongs to the login protocol and the MD5 calls in
`upgrade` belong to the cloud-download path (string evidence in the batch report).

![image](image/1.png)

### 2. Unauthenticated USB boot-time upgrade (`/mnt/app/do_before_app`, sha256 `f47d89e1…489b`)
`/etc/init.d/S99_Sysctl` runs `cd /mnt/app; ./do_before_app` at every boot. The function at
`do_before_app+0x1191c` checks that `/dev/usb/usbhd1` exists, mounts it (`blkid`,
`mount -t vfat /dev/usb/usbhd1 /mnt/usb` via `popen`), reads `/mnt/usb/upgrade/descriptor`
(`dst_ver="…"`, `board="…"`, `model="…"`), and compares: `strncmp(descriptor.board,
sc_get_board_type_string(), …)` (`+0x11e7c`) and `strstr(dst_ver, /mnt/app/version_file)`
(`+0x11eac`; only "same version" is refused). No user interaction or credential is involved. It
then runs `system("touch /mnt/tmp/will_upgrade")` (`+0x11ee0`) and
`system("/mnt/app/update 0 /mnt/usb/upgrade/*.paks fac_new %d %d  %s")` (`snprintf` at
`+0x11f44`, `system` at `+0x11f60`, format at `+0x1466f`). `S99_Sysctl` then prints
"Auto upgrading by USB Storage Device." and skips the normal services.

![image](image/2.png)

### 3. Secondary finding, static only: unquoted shell command in `upgrade` (sha256 `fef059dd…e34`)
The removable-media path of the upgrade daemon (`upgrade+0x313f0`) builds
`snprintf(cmd, 0x100, "cp -rf %s %s", src, "/mnt/usb/upgrade/<basename of src>")`
(`upgrade+0x31470..0x314b0`, string at `+0x7a4a8`) and executes it with `pip_system()`
(`bl 0x15440`, `pip_system@plt`) at `+0x314b8`. `src` is a path taken from the medium
(callers `upgrade+0x32a78`, `+0x34d74`), so a file name containing shell metacharacters would be
interpreted by `/bin/sh` as root. This was not exercised dynamically and the origin of `src`
was not traced to the directory scan; it is reported here as a candidate for a separate CVE.

## Proof of Concept
`poc/paks_tool.py` (Python standard library only) parses, forges and restamps the container:

```sh
python3 -I poc/paks_tool.py info NVS4.473_26021144.paks          # all 9 CRC32 values reproduce
python3 -I poc/paks_tool.py forge NVS4.473_26021144.paks forged.paks \
        --patch logo=0x26:50574e44        # 'Exif' -> 'PWND' in the logo JPEG, then CRC32 restamped
# negative controls
python3 -I poc/paks_tool.py forge NVS4.473_26021144.paks tampered2.paks --patch logo=0x26:50574e44 --keep-img-crc
```
`forge` recomputes the image CRC32, the board-header CRC32 and finally the container CRC32 (the
order matters: the board-header value lies inside the container range — the device rejected a
first build in which it was written last). The same tool forges any other record, including
`app` (all binaries, 21.6 MB UBI/SquashFS, limit 32 MB) or `kernel`, because the flasher treats
every record identically. `forged.paks` has sha256
`530c48296aa554d4695dcf678420e552bc557ac4fbaecce65b721e3fbc96bca7`.

![image](image/3.png)

USB delivery: format a USB stick as FAT32 and copy `forged.paks` and a `descriptor` with
`dst_ver="999_00000000"`, `board="NVR_NNT3NA54P"`, `model="NVS4"` into `upgrade/`, then power the
NVR on (or reboot it). Nothing else is required; the flasher runs as root from the boot script.

## Emulation Verification
- Level: **full-system QEMU** (`qemu-system-arm -M virt,highmem=off -cpu max -smp 2 -m 1024M
  -accel tcg,thread=multi`, QEMU 10.2.1), armhf. Commands and scripts: `poc/emu/`
  (`build_boot.sh`, `run_vm_poc.sh <work> <tag> <pak>`, guest scripts `guest_start.sh`,
  `guest_prepare.sh`, `usb_mount_shim.sh`); raw logs: `emulation_evidence/glm_poc/`.
- Guest: Debian `vmlinuz-6.1.0-50-armmp` + the complete vendor rootfs (`/`) and app partition
  (`/mnt/app`) as initramfs. The vendor `/init` → `rcS` → `S00…S99_Sysctl` → `do_before_app` →
  `update` chain ran unmodified; no vendor ELF or init script was patched. The vendor 4.19.148
  kernel produces no serial output on `virt` (Codex pass, `emulation_evidence/README_run.md`).
- Lab substitutes for hardware QEMU `virt` lacks: `nandsim` (128 KiB erase blocks, `parts=` from
  the firmware device tree so that `mtd0`…`mtd12` carry the device numbering, `/proc/mtd`
  replaced by a bind-mounted file with the device's partition names), `softdog` as watchdog
  (`update` gives up without one), and the USB stick: a directory `/lab/usb` bind-mounted by a
  lab `mount` installed at `/usr/local/bin/mount` (the guest kernel could not mount vfat),
  `/dev/usb/usbhd1` pointing to an `mkfs.vfat`-ed virtio disk so that vendor `blkid` reports
  `TYPE="vfat"`. The kernel cmdline selects the package: `LAB_PAK=forged.paks`.
- Observed, run `forged7` (guest rebooted by itself after 55 s, QEMU exit 0): `do_before_app`
  logs `cur version:473_26021144`, `dst version:999_00000000`, `board type:NVR_NNT3NA54P`,
  `==========cmd:/mnt/app/update 0 /mnt/usb/upgrade/*.paks fac_new 2 1  NVR_NNT3NA54P`;
  `update` reports `flash type:nand flash, dev_name /dev/mtd12, size 0x8000000`, lists all 7
  records including `id logo … crc0x30177647, dst_addr 0x3f00000` (the forged CRC32, vendor
  value 0x1b44c3c2), then `update loader succ … update logo succ`, `update img count 7`,
  `img name logo … dst addr 0x3f00000` and reboots.

![image](image/4_emulation.png)

- Negative controls, same VM, only the package on the stick changed: `tampered.paks` (payload
  patched, CRC32 values untouched) → `paks crc check failed, crc_value(0x766bba8f),
  head_crc(0x5d380f0a)`, `parser parse failed`; `tampered2.paks` (container CRC32 values
  restamped, image CRC32 left as is) → `img:logo crc:0x30177647 not match:0x1b44c3c2`,
  `parser parse failed`. No image was written in either run. The CRC32 printed by the device for
  the modified payload (0x30177647) equals the value computed by `poc/paks_tool.py`.

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| CRC32 only, no signature (flasher `update`) | Confirmed: forged CRC32 accepted, image written |
| USB boot-time path needs no authentication | Confirmed: triggered by the vendor boot script |
| Rejected when CRC32 is not recomputed | Confirmed (two controls) |
| `cp -rf %s %s` injection in `upgrade` | Not tested |
| Boot of the flashed image, U-Boot secure boot | Not testable: `virt` cannot boot from `nandsim`; efuse state unknown |
| Web upload / cloud OTA paths | Not tested (earlier pass only fetched the login page) |

A qemu-user run of `update` (Level 2) was attempted first but stops at `flash init failed`
because the host has no `/dev/mtd`; it only showed that `update` ends with `system("reboot")`.

## Impact
An attacker with brief physical access to the NVR (a USB stick, one reboot or power cycle)
installs persistent firmware of their choice as root: modified `app` partition (web server,
camera credentials, cloud client), kernel or boot loader. The same unsigned container is
accepted through the authenticated web upload (`Upgrade` API, admin session required) and the
cloud OTA path, where MD5/TLS are the only protections, so a compromised update server or a
malicious administrator image cannot be detected by the device. The integrity check provides
no origin authentication at all.

## Suggested Remediation
1. Sign the `.paks` container (e.g. Ed25519/ECDSA over a canonical hash of all image records)
   and verify the signature against a public key stored in the device (fuse/RO partition)
   inside `update` before any erase; reject unsigned containers on production builds.
2. Verify signatures per image in the boot chain as well (U-Boot `nvt_boot` secure boot with
   efuse key, dm-verity or an IMA-like check for `rootfs`/`app`), so downgrades and
   `uenv`/`fdt` tampering are also blocked.
3. Require an explicit user confirmation on the device (physical button or admin login) before
   acting on removable-media upgrade files, and quote/escape file names in every `system()` /
   `popen()` command (`cp -rf %s %s` in `upgrade`).

## Verification notes
Re-verified against the real zip (read-only): container parsed, all CRC32 values recomputed,
`app` SquashFS and `fs` UBIFS extracted, `update`, `do_before_app` and `upgrade` disassembled
(`poc/armx.py`, text in `emulation_evidence/glm_poc/*_disasm.txt`). Corrections to the batch
analysis report `state/batch_08_reports/B08-13/report.md`:
- The report calls the stored values a "custom CRC that does not match zlib". They are plain
  CRC-32 (initial value 0, no final XOR; equals `zlib.crc32(data, 0xffffffff) ^ 0xffffffff`) and
  all nine values of the vendor container were reproduced.
- The report missed the two container-level CRC32 checks (`SKAP+4` over `file[8:]`, `DIDB+4` over
  `file[0x1c:]`) that `paks_parser::parse()` runs before the per-image loop.
- In `upgrade` the `cp -rf %s %s` command goes to `pip_system@plt` (`+0x15440`), not `system@plt`
  (`+0x15930`); the image compare is `ldr r3,[r7,#-4]` / `cmp r3,r0` at `update+0x174ac/0x174b0`.
- Record field `+0x4c` is `file_offset` (relative to the record payload) and `+0x50` is the NAND
  offset `dst_addr`; the flasher opens the whole-chip partition `all` (`/dev/mtd12`) and writes
  at `dst_addr`.
The Codex emulation evidence (earlier pass) was read and cross-checked: it shows the vendor
userland booting on the replacement kernel, `./upgrade` (PID 225) and `cgiserver.cgi`
(FastCGI 127.0.0.1:9527) running and the vendor `nginx` serving the login page (`HTTP 200`,
41,845 bytes) once started with a lab configuration; it did not exercise the update path.

## References
- Firmware URL: https://home-cdn.reolink.us/wp-content%2Fuploads%2F2026%2F03%2F27063726e547d9a861c23efc.zip
- Firmware ID: B08-13
- Raw emulation records: `emulation_evidence/README_run.md` (boot pass), `emulation_evidence/glm_poc/` (update PoC runs)
