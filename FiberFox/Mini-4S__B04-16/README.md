# FiberFox Mini-4S — Firmware update installs an attacker-modified update container without any signature or integrity check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345 (Insufficient Verification of Data Authenticity); also CWE-494 (Download of Code Without Integrity Check), CWE-22 via the BusyBox `unzip -o` call |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `Update v.1.59.zip` (`F9_sw_D19.bin`: boot 1.053, image 1.13, appmain 1.59, Default.par 1.130, f9chip 0.231, linuxcom 1.031) |
| Platform | Atmel AT91SAM9G45 (ARMv5), AT91Bootstrap 3.4, Linux 2.6.30 initramfs, glibc 2.5, BusyBox 1.23.2 |
| SHA-256 | ZIP `35a886a6d3d920b3b19c354ce94116c8f9a56a860a5e2445176496c784a7d4b9`; `F9_sw_D19.bin` `b54c375c85fdd42ef94f797c26fef1edf90e9b95b82d1245ce20b416fc7b9af0` |
| Vendor | FiberFox |
| Firmware ID | B04-16 |
| Report date | 2026-12-29 |

## Summary
The Mini-4S fusion splicer (Atmel AT91SAM9G45, ARMv5) is updated from a USB stick: the maintenance menu
unzips `Update.zip` onto the vfat boot partition (`/mnt`) and the application `appmain` copies the six
sections of `F9_sw_D19.bin` — AT91Bootstrap, kernel+initramfs uImage, FPGA bitstream, `linuxcom`, `appmain`,
`Default.par` — into that partition, then reboots. The updater only compares the machine-type string
(`MINI4S`) and the plain version strings in the header; no section is ever authenticated or checksummed
(the only uImage CRCs are never verified either). Anyone who can hand the device an update package
(a physically present attacker, a tampered download, a compromised distribution channel) therefore
installs arbitrary code as the bootstrap, the kernel and every user-space daemon.

## Vulnerability Details
**Container format** (`poc/unpack_fw.py info`): 0x38-byte header = six 8-byte version strings + `MINI4S`,
then six sections `[u32 total][payload (total-12)][u32 payload_len][8-byte version]` in the order
boot.bin @0x38, image.bin @0x3DF1, f9chip.bin @0xBC11A1, linuxcom @0xC84C67, appmain @0xD0A79F,
Default.par @0x102A2AB (end = file size 0x103173B).

**Update path** — all offsets are virtual addresses in `appmain` (5th section, file offset 0xD0A7A3 in
`F9_sw_D19.bin`, ELF32 LE ARM, unstripped, base 0x8000; `CreateUpdateFile` is at container offset 0xD7619F):
1. `btnConfirm_Click` 0x7196C (maintenance menu *Update* → *Confirm*): `mount("/dev/sda1","/media","vfat")`
   0x71BCC, `mount("ramfs","/tmp","ramfs")` 0x71BF4, `system("unzip -o /media/Update.zip -d /mnt/")` 0x71DF8,
   `CreateUpdateFile()` 0x71E00, six `open()` calls on `/tmp/*` that only test existence (0x71E18-0x71F38).
2. `CreateUpdateFile` 0x739FC: `open("/mnt/F9_sw_D19.bin")` 0x73A10, `read()` of the 0x38-byte header,
   `strcmp(header+0x30,"MINI4S")` 0x73A7C (the only check that can stop an update), `GetCurrentVersion()`
   0x73DDC (reads the version trailers of the files on the writable partition `/mnt/boot.bin`, `/mnt/image.bin`,
   `/mnt/appmain`, `/mnt/usr/Default.par`, `/mnt/f9chip.bin`, `/mnt/linuxcom`), `strcmp(header+0x10, current+0x10)`
   0x73E24 for the *appmain version only*, `bge 0x74D6C` 0x73E38 → install stage. No hash, MAC or signature
   is computed anywhere: `appmain` imports only libc/libm/libpthread/librt (no crypto library).
3. Install stage, same code six times (boot.bin 0x74D6C-0x74E70, image.bin 0x74E9C, f9chip.bin 0x74FD4,
   linuxcom 0x7510C, **appmain 0x75244 unconditionally, with no version comparison at all**, Default.par 0x75320):
   `read(fd,&len,4)`, then `read()/write()` of 0x60-byte chunks into `/tmp/<name>`; a section is skipped only
   when its version string equals the installed one.
4. Copy stage in `btnConfirm_Click`: `msystem("killall usbkey linuxcom")` 0x72164, `msystem("cp -f /tmp/appmain /mnt/")`
   0x72180, `CopyFile()` 0x9760 for boot.bin 0x721B4, image.bin 0x721E0, Default.par→`/mnt/usr/Default.par`
   0x7220C, f9chip.bin 0x72350, linuxcom 0x7237C, `msystem("unzip -o /mnt/res.zip -d /mnt")` 0x72390, `reboot()` 0x7295C.
5. Boot consumers (no verification either): AT91Bootstrap 3.4 loads `image.bin`, `f9chip.bin`, `logo.bmp`
   from the FAT partition (strings `Reading file %s from SD Card to %d`, `Image magic: %d is found.`,
   `Fpga config...`; no `crc`/`verify`/`sign` string in `boot.bin`), and `/etc/init.d/rcS` runs
   `cd /mnt; ./appmain &; ./usbkey &; ./linuxcom &`.

![image](image/1.png)

![image](image/2.png)

![image](image/3.png)

**Related weaknesses in the same path** (static, addresses in `appmain`):
- Version gate is attacker-controlled: the header strings are compared with strings stored on the writable
  partition, so any value (e.g. `9.999`) selects the unattended install branch; for a *lower* version a
  non-"encrypted" machine only shows `May crash by %s, press 'O' to continue.` and continues on key 3 (0x7449C),
  and the block for "encrypted" machines (`%s encrypted.Can't get to lower version!`) is bypassed by pressing
  key 9 five times then key 3 (counter 0x74600, `cmp r3,#5` 0x74320). No effective rollback protection.
- `res.zip` is unpacked with `unzip -o` too (0x72390) and contains executables (`usbkey`, `mplayer`) and
  touch-controller firmware (`usr/Tsone.bin`, `usr/Tstwo.bin`); `rcS` starts `/mnt/usbkey` at every boot.
- Touch-controller firmware update `mnuUpdateTS_Click` 0x10824C copies `/mnt/usr/Tsone.bin`/`Tstwo.bin`
  into `/sys/bus/i2c/devices/2-0048/update` without any check.
- `system("unzip -o /media/Update.zip -d /mnt/")` uses BusyBox 1.23.2 `unzip`, which does not sanitise `..`
  members: archive entries escape the `-d` directory and overwrite files outside `/mnt` (confirmed in emulation).

## Proof of Concept
Reproduce on the server (Python stdlib + clang + QEMU, about 2.5 minutes, scratch in `_work/`):
```sh
cd ~/FirmwareUpdateAudit/cve_reports/FiberFox/Mini-4S__B04-16
bash poc/run_all.sh "$HOME/FirmwareUpdateAudit/downloads/batch_04/fiberfox/Update v.1.59.zip"  # -> poc/emu/emu_output.txt
rm -rf _work
```
1. `poc/forge_update.py forge` builds variant A from the vendor container: every version string set to
   `9.999`, a marker inside the bootstrap banner, the dormant "execute cmd from u disk shell" block of the
   embedded `/etc/init.d/rcS` switched on (mount the USB stick and run its `usr.sh` as root at boot), one byte
   of the FPGA bitstream padding flipped, `create appmain` → `hacked appmain` in `appmain`. All edits keep
   their length, so the file size and every offset stay those of the vendor file (63 bytes differ).
   The uImage data CRC of the modified kernel is deliberately left stale — and is never checked.
2. `poc/forge_update.py forge-appmain-only` builds variant B, which differs from the vendor file in only
   6 bytes (the `hacked appmain` string); header and all version strings are the vendor's.
3. `poc/emu/` puts the genuine `appmain` into a guest built from the firmware's own initramfs and runs
   `CreateUpdateFile()`, `CopyFile()` and `msystem()` on the forged containers (details below).
On a real device the same packages would be placed as `Update.zip` (`F9_sw_D19.bin` + `res.zip`) in the root
of a USB stick and confirmed under the maintenance menu's *Update* dialog; the splicer then reboots into the
attacker's bootstrap/kernel/software. Nothing in this report was run against real hardware.

## Emulation Verification
- **Level: full_system QEMU (Level 1)** — `qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a15 -m 1024
  -kernel vmlinuz-6.1.0-50-armmp -initrd <lab cpio> -append "console=ttyAMA0,115200 rdinit=/init"` (TCG, no
  network; full argv in `poc/emu/qemu.argv`). The cpio is the firmware's own initramfs rootfs (`/init`,
  `/etc/inittab`, `/etc/init.d/rcS`, glibc 2.5, BusyBox 1.23.2) plus lab files: `/mnt` = boot-partition
  stand-in holding the six installed files and the genuine `F9_sw_D19.bin`, `/media/Update.zip` = USB-stick
  stand-in holding variant A + `res.zip`, `/lab/hook.so`.
- The vendor kernel (2.6.30, AT91SAM9G45-EKES) does not start on any QEMU machine and the GUI needs the
  splicer's `/dev/plat*`, `/dev/fb0`, `/dev/event0` devices, so `appmain` dies right after `rcS` starts it
  (Codex baseline in `emulation_evidence/`: `appmain exit=139`, `linuxcom exit=255`, no listener, harness
  verdict `BootFail`). The PoC therefore calls the vendor update code directly: `lab_hook.c` is an
  `LD_PRELOAD` constructor that calls `CreateUpdateFile()` @0x739fc (and, with `install`, the vendor
  `CopyFile()`/`msystem()` calls of the copy stage) and exits before the GUI `main()`.
  The `appmain` under test is the unpatched vendor binary.
- Command (inside the guest, from the serial shell): `sh /lab/poc.sh`; driver `poc/emu/run_vm.py`
  (boot 13.7 s, PoC 84 s, QEMU exit 0, 2026-12-29 04:07 CST).
- Observed (`poc/emu/emu_output.txt`, raw console in `poc/emu/console_boot.log`):

| Step | Input | Vendor code result |
|---|---|---|
| B control | genuine container | version table `1.053---1.053 …`, only `create appmain`, return 1 |
| C | `unzip -o /media/Update.zip -d /mnt/` (vendor BusyBox) | `/mnt/F9_sw_D19.bin` = forged file `639cb595…` |
| D variant A | all sections tampered, versions 9.999, stale uImage CRC | `create boot.bin/image.bin/f9chip.bin/linuxcom/appmain/Default.par`, return 1; `/tmp/*` SHA-256 = forged sections (`892aacba…` for `/tmp/appmain`) |
| D2 variant B | 6 bytes changed, vendor header | version table shows no difference, still `create appmain`, `/tmp/appmain` = `f0da9155…` ≠ vendor `59adbc59…` |
| E copy stage | vendor `msystem`/`CopyFile` | `cp -f /tmp/appmain /mnt/` → 0, all `CopyFile` → 1, `unzip -o /mnt/res.zip -d /mnt` → 0 (installs `usbkey`, `mplayer`, `usr/Ts*.bin`) |
| F | run `/mnt/appmain` | prints `hacked appmain`: the attacker's program is the one `/etc/init.d/rcS` starts |
| G | BusyBox `unzip -o slip.zip -d /mnt/`, member `../../lab/ZIPSLIP_PROBE` | file created at `/lab/ZIPSLIP_PROBE`, outside `/mnt` |
| H | BusyBox `cp -f` over a running executable | succeeds (exit 0), so the self-replacement at 0x72180 works while `appmain` runs |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Not exercised: the bootstrap/kernel boot of the tampered `image.bin` (no AT91SAM9G45 model in QEMU), the
touch-driven body of `btnConfirm_Click` (its calls were issued by the lab hook instead), the real FAT
partition, `reboot()`, and `ReadDefault()/FormatDefaultParameterEx()` (calibration-parameter formatting).
`qemu-arm` user mode cannot run `appmain` on this host: its first segment loads at 0x8000, below
`vm.mmap_min_addr` (65536), so `ld-linux.so.3` fails with "failed to map segment … Operation not permitted".

## Verification notes
Everything above was re-derived from the firmware file with Python-stdlib parsers and capstone; the
disassembly in the screenshots is the real `appmain` code. Differences from the earlier analysis report:
1. The `appmain` section starts at container offset **0xD0A7A3** (the report's `0xD057A3` is a typo).
2. `len`/`total` includes the 12-byte trailer `[u32 payload_len][8-byte version]` (boot.bin 0x3DB5 =
   0x3DA9 + 12, Default.par 0x748C = 0x7480 + 12); the installed files keep that trailer, which is what
   `GetFileVersion` (lseek −12) reads.
3. `appmain` is copied with `msystem("cp -f /tmp/appmain /mnt/")` (0x72180), not with `CopyFile`;
   `CopyFile` is used for the other five files. `/tmp` is a fresh ramfs (0x71BF4) and the return value of
   `CreateUpdateFile` is checked (0x71E0C).
4. Header slot order (0x00 boot, 0x08 image, 0x10 appmain, 0x18 Default.par, 0x20 f9chip, 0x28 linuxcom)
   differs from the section order in the file; the header string that gates the install is the appmain slot 0x10.
5. The Zip Slip behaviour of BusyBox `unzip`, listed as untested in the report, is confirmed in emulation (G).
6. Everything else (function addresses 0x7196C/0x739FC/0x75458/0x75578/0x75648/0x9760/0x10824C, the
   `MINI4S` check, the missing crypto, the rollback weaknesses, the bootstrap strings) was confirmed.

## Impact
An attacker-supplied update package replaces the first-stage bootloader, kernel, initramfs, FPGA
configuration and all user-space programs of the splicer with no indication for the user: permanent
malicious code execution with full control over the device (calibration and splice data, stored records,
the USB sticks plugged into it), and the possibility to re-flash every other splicer updated from that copy.
Because the header versions decide what is written, an attacker can also pin or downgrade devices at will.
The CVSS vector assumes the attacker can operate the maintenance menu; `appmain` also contains a password
dialogue (`Wrong password, please check...`), and if that gates the *Update* form the vector becomes
`AV:P/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = 5.6.

## Suggested Remediation
1. Sign the update container (e.g. Ed25519/RSA-PSS over a digest of all six sections, with the public key
   stored in the bootstrap) and verify it in `CreateUpdateFile` before any section is written, and again in
   AT91Bootstrap before `image.bin`/`f9chip.bin` are loaded (also verify the uImage CRCs).
2. Stop installing by plain copy and `unzip -o`: replace the BusyBox 1.23.2 `unzip` calls with an extractor
   that rejects absolute and `..` member paths (or validate member names against an allow-list of expected
   paths), and treat `res.zip` and the touch-controller images as signed content.
3. Keep an anti-rollback counter outside the writable parameter area and do not derive the "installed
   version" from unauthenticated files on the data partition.

## References
- Firmware URL: https://data.nag.wiki/FiberFox/Update%20Mini-4S/Update%20v.1.59.zip
- Firmware ID: B04-16
- Earlier analysis: `analysis_batch_04/runs/B04-16/report.md` (verdict NO_VERIFY); baseline emulation notes: `emulation_evidence/README_run.md`
- Static tooling: `poc/static/arm_dis.py <appmain> <function|0xADDR>` (capstone disassembly with symbol/string/PLT annotation)
- PoC: `poc/run_all.sh`, `poc/unpack_fw.py`, `poc/forge_update.py`, `poc/emu/{lab_hook.c,poc.sh,build_cpio.py,run_vm.py}`;
  evidence: `poc/emu/{emu_output.txt,forge_output.txt,unpack_output.txt,console_boot.log,qemu.argv,events.log}`
