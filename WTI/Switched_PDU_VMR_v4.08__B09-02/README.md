# WTI Switched PDU (VMR) v4.08 — No firmware signature verification: a self-computed MD5 trailer authenticates arbitrary firmware, and "incremental" packages install files to any path as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `uimage_3352_128512_vmr_v4.08.img` (VMR firmware v4.08, TI AM3352) |
| SHA-256 | `afab933f6cf503909afff5e76d2f7b8a2216c6f0a39fb6d4e2af77b82cf13658` |
| Vendor | WTI (Western Telematic, Inc.) |
| Firmware ID | B09-02 |
| Report date | 2026-12-29 |

## Summary

The firmware update of WTI Switched PDU (VMR) v4.08 has **no signature verification**. The only check applied
to an uploaded file is `/bin/brmd5`, which compares the file with an MD5 digest that is stored **inside the file
itself** and reads the unit type, version and flash-compatibility flags from the same trailer. Whoever can
supply an update file can therefore recompute the digest and pass every check. After the check the device
flashes the file as its new boot image (cron → `/etc/firm.sh` → `nandwrite /dev/mtd8` → `bootm`), so the
attacker's rootfs, with its cron jobs and binaries, runs as root on the next boot. A second, smaller door uses
the same check: a package that contains an `install.xml` is treated as an "incremental upgrade", and `/bin/server`
copies the packaged files to the paths named in that XML and writes `/flash2/updates/precopy.sh` — arbitrary
file write and root code execution without reflashing. Entry points are the Web/CLI/REST firmware upload
(authenticated), and, per the strings of `/bin/server`, the Zero-Touch-Provisioning download (`curl … -k`);
all of them converge on `brmd5`.

## Vulnerability Details

**Image format.** The file is a U-Boot multi-file uImage (zImage, 256 MB ext2 ramdisk, DTB; keyless CRC32s)
followed by a 112-byte trailer of seven 16-byte fields. The last 32 bytes are the MD5 of everything before
them and the unit-type string:

![image](image/1.png)

**Root cause — `/bin/brmd5`** (sha256 `ada67240…`, 13,904 bytes; `vaddr = file offset + 0x8000`). `main()` at
`0x8768` calls `parse()` at `0x8c9c` with the uploaded file as the only argument:

* `0x8e34–0x8e9c`: the last 16 bytes are saved to `/tmp/unittypeextract.txt` and cut off (`lseek -16`, `read`,
  `ftruncate`); `0x8ea0` repeats this for the 16-byte MD5 field.
* `0x90c0–0x9114`: MD5 over the remaining bytes (`MD5Init 0x94bc`, `MD5Update 0x9fbc`, `MD5Final 0x9f08`).
* `0x917c–0x91a0`: the stored 16 bytes are compared with the computed digest; any difference returns `-1`.
* `0x8f44–0x9147`: unit-type/version/flash-flag gates, all fed by trailer strings (`VMR***********1A`,
  `v4.08***`, `UARTINTEL*******` …) and `/etc/WTI.unit`, which only holds the unit's own identity.
* `0x87b0–0x87c0`: return value 0 → `touch /tmp/parseOK.txt`, anything else → `touch /tmp/parseFAIL.txt`.

No key, certificate or vendor secret takes part; the binary imports only libc (`open/read/lseek/ftruncate/
system/strcmp/strtol/…`). The anti-rollback gate is equally self-referential: the version string is a trailer
field, `vX.XX***********` disables it (`0x9080`), and `/tmp/versionBYPASS.txt` sets a global bypass (`0x8774`).

![image](image/2.png)

**Update flow.** Every entry point ends in `/bin/server` (sha256 `1e08b312…`) running
`system("/bin/brmd5 /tmp/ramdisk1/name.binary")` (string at `0x3d88c8`, used at `0x145fe0`; second copy
`0x44c1cc`/`0x3383e8`). A failed check leaves `/tmp/parseFAIL.txt` and the daemon aborts with "File failed MD5
unpacking, aborting." (strings `0x437564`, `0x437592`), i.e. the check is enforced — it just proves nothing about
who built the file. On success: `mv … image.binary1` (`0x3d8914`), `Writefirmdotsh()` writes `/etc/firm.sh`
(template `0x445b1c`), and the root crontab entry `* * * * * root /etc/firm.sh` runs it within a minute:
`eraseall /dev/mtd0; cp image.binary1 /dev/mtd0; flash_erase /dev/mtd8 0 0; nandwrite -q -b 1 -m /dev/mtd8 -p
/tmp/ramdisk1/image.binary1; fw_setenv bootcmd "nand read 90000000 00200000 …; bootm 0x90000000"; init 6`.

**Second door — "incremental upgrade" packages (first hit of this firmware ID).** `brmd5` accepts a unit-type
field of `INCUPDATE1******` ("detected incremental update"), and the first lines of the generated `firm.sh`
read:

```
# All the incremental upgrades are a tar file AND have an install.xml file
tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml
if [ $? -eq 0 ]; then
    /bin/wtinwcon incrementalupgrade
    exit 0
```

`wtinwcon` only signals the daemon (SysV semaphore); the work is done in `/bin/server`, handler
`0x2b70f0–0x2b7d40`: `system("tar -jxvf /tmp/ramdisk1/image.binary1 -C /tmp/")`, then for every
`<install>…</install>` block of the attacker's `/tmp/install.xml`: `snprintf(cmd, 0x50000, "cp -af /tmp/%s
/%s%s", filename, filepath, filename)` → `system(cmd)`, then `mkdir -p /flash2/updates/<title>`, the same copy
into `/flash2/updates/<filepath><filename>`, and one line `cp -af /flash2/updates/%s%s /%s%s` appended to
`/flash2/updates/precopy.sh` (`chmod 0744`). The only conditions are a `versionincrement` higher than the one
recorded in `/flash2/updates/update.status` (`-1` when none is recorded) and the keyless MD5. `filename` and
`filepath` are not validated at all (no `/` or `..` check), so `/bin/`, `/etc/…` or a shell metacharacter in
either value gives root code execution at once, without reflashing (the daemon then logs `REBOOT NEEDED !`).
`/etc/init.d/wtifsmount.sh:129-130` executes `precopy.sh` again at every boot.

![image](image/3.png)

## Proof of Concept

All files are built with Python's standard library plus `debugfs` (`poc/forge_image.py`, `poc/forge_incremental.py`);
the vendor files are never modified.

```sh
FW=~/FirmwareUpdateAudit/downloads/batch_09/wti/uimage_3352_128512_vmr_v4.08.img          # read-only
python3 -I poc/unpack.py $FW <work>/u                 # split the uImage, debugfs rdump of the ext2 ramdisk
cp <work>/u/rootfs/etc/crontab <work>/crontab
echo '* * * * * root /bin/sh /bin/wti_lab_marker.sh' >> <work>/crontab   # one added cron job (root)
python3 -I poc/forge_image.py $FW forged.img --put <work>/crontab:etc/crontab \
         --put poc/payload/wti_lab_marker.sh:bin/wti_lab_marker.sh      # re-packs the ramdisk, CRC32s, MD5 trailer
python3 -I poc/forge_image.py $FW forged_stale.img --put ... --keep-md5 # same content, vendor digest left in place
python3 -I poc/forge_incremental.py $FW inc.pkg poc/payload/install.xml poc/payload/wti_lab_marker.sh
```

| file | size | sha256 | trailer |
|---|---|---|---|
| `forged.img` | 39,861,703 | `5f190234ef03df5cafa64e0d578a8efdf677b013479c0cdb92dffcb08e9c819a` | vendor tags, MD5 `2e8caa15…` recomputed |
| `forged_stale.img` | 39,861,703 | `a9b2ef286d73a6e3bfc4e6d685a0c4b3a1bfe4fbf2b059b16c8d4071106871eb` | vendor digest `83ddd78e…` (control) |
| `inc.pkg` | 545 | `dc3c999f5086d884a2378e3eba94e96389a100609a12bf1406f9e92ca1e4922b` | tags + `INCUPDATE1******` |

`inc.pkg` = bzip2 tar (`./install.xml`, `./wti_lab_marker.sh`) + the five vendor tag fields + MD5 + `INCUPDATE1******`;
`install.xml` names `bin/` and `wti_lab_marker.sh`. On a device, `forged.img` or `inc.pkg` is uploaded the same
way as WTI's own file (Firmware Upgrade page `POST /cgi-bin/getfile`, CLI "Upload Firmware (MD5 Image File)",
REST API). The emulator runs below replay exactly the commands the device runs afterwards.

## Emulation Verification

**Level 1 — full-system QEMU 10.2.1** (`qemu-system-arm -M virt -cpu cortex-a15 -m 1024M -smp 2 -accel tcg`,
Debian `vmlinuz-6.1.0-50-armmp` in place of the vendor AM335x kernel, which has no QEMU machine model). The
vendor rootfs (debugfs `rdump`, owners/modes from the ext2 listing) is the initramfs; a lab init mounts
`proc/sys/devpts`, tmpfs on `/flash` and `/flash2`, a zero-filled stand-in for `/dev/mem`, loads the virtio
modules and `exec`s the **unmodified vendor `/sbin/init`**. The vendor scripts reach run level 3 and start
`/bin/server` (pid 845, "VMR Version 4.08"). A lab script then runs as root on the serial console.
Command: `bash poc/emu/run_poc.sh <report_dir> [firmware.img] [verify|forged-boot|both]` (≈4 min per VM;
logs in `poc/emu/logs/`).

Observed in the VM (`/bin/brmd5` in the guest has the same sha256 `ada67240…` as in the image):

| test | `/bin/brmd5 /tmp/ramdisk1/name.binary` | flag file |
|---|---|---|
| official image (control) | exit code 0 | `/tmp/parseOK.txt` |
| **`forged.img`, recomputed MD5** | **exit code 0** | **`/tmp/parseOK.txt`** |
| `forged_stale.img`, vendor MD5 left in place | exit code 1 | `/tmp/parseFAIL.txt` |
| **`inc.pkg` (545 bytes)** | **exit code 0**, unit type `INCUPDATE1******` | **`/tmp/parseOK.txt`** |

![image](image/4_emulation.png)

Continuing with `inc.pkg` exactly as `firm.sh` does (`tar -jtf … | grep -w install.xml` →
`/bin/wtinwcon incrementalupgrade`), the running vendor `/bin/server` unpacked the package, logged
`iVersionIncExisting: (-1)` → `Software Installed = [lab]` → `REBOOT NEEDED !`, and had installed
`/bin/wti_lab_marker.sh` (root, 755), `/flash2/updates/bin/wti_lab_marker.sh` and
`/flash2/updates/precopy.sh` containing `cp -af /flash2/updates/bin/wti_lab_marker.sh /bin/wti_lab_marker.sh`;
the lab observer script then deleted `/bin/wti_lab_marker.sh` and manually ran `/bin/sh /flash2/updates/precopy.sh` and `/bin/sh /bin/wti_lab_marker.sh` to verify that `precopy.sh` restores the binary and that the installed script executes cleanly as **uid=0** (on a real device without manual invocation, `precopy.sh` runs on boot via `/etc/init.d/wtifsmount.sh:129-130`, while immediate pre-reboot execution would occur either by overwriting a periodic cron target such as `/etc/firm.sh` or via shell metacharacters in `<filename>`/`<filepath>` passed to `system("cp -af ...")`, the latter inferred statically).

In a second VM booted from the rootfs **unpacked from `forged.img`**, the vendor cron ran the added job:
`B09-02 PoC payload ran as uid=0 on WTISITENAME` (`poc/emu/logs/run-forged-boot.console.log`).

![image](image/5_emulation.png)

**Level 2 — qemu-arm user mode.** `poc/emu/l2_jail_build.sh` + `l2_run.sh` run the unmodified vendor binaries in
a chroot jail (vendor `brmd5`, `brmd5_dbg`, `sh`, coreutils through a qemu-arm trampoline): same verdicts
(0 / 0 / 1 / 93), and the shipped debug build `/bin/brmd5_dbg` prints `md5sum tag 2e8caa15… = md5sum cal …`
`upgrade file … pass` for the forged image and `Error (-1)` for the control (`poc/emu/logs/l2-brmd5.txt`).
The vendor busybox `tar -jtf | grep -w install.xml` and `tar -jxvf` accept the package (`poc/emu/l2_tar_check.sh`, `l2-vendor-tar.txt`).

**Static vs. dynamic.** Self-referential MD5 and tag stripping — confirmed (exit 0 vs 1, L1 and L2); unit-type
gate — confirmed (Level 2: exit 93 with the factory list in `/etc/WTI.unit`); incremental handler — confirmed
end to end with the vendor daemon running. **Not exercised:** the authenticated upload itself (the Web server
answered `401` to `GET /` and `POST /cgi-bin/getfile`; no credentials were tried), the ZTP/DHCP download, the
NAND erase/write and the reboot (no MTD device in the VM), U-Boot, and the real hardware's `/dev/mem` accesses.

### Verification notes

* Re-verified on the real file: uImage layout, the 112-byte trailer and `MD5(file[:-32]) == 83ddd78e…`; all
  `brmd5` offsets quoted above; the `server` offsets (vaddr = file offset + 0x8000, as in the batch report).
* `/etc/WTI.unit` in the ramdisk is the factory TSM/RSM list (`TSM Version 6.59`, …); the running `/bin/server`
  rewrites it with the VMR identity (`FLASH8BIT*******`, `VMR Version 4.08`, `VMR***********1A`,
  `UARTINTEL*******`; seen 36 s after boot in `run1-verify-wti-unit.console.log`). The lab script installs the
  same four lines when the list is still the factory one.
* Corrections to the batch report: (1) the incremental handler does **not** execute `precopy.sh` — it creates it;
  `/etc/init.d/wtifsmount.sh:130` runs it at boot. (2) `install.xml` needs `<versionpart>`/`<versionincrement>`
  (otherwise "SAME VERSION DONT BOTHER") and `<filename>`/`<filepath>` **inside** the `<install>` block; with
  a flat XML nothing is installed (`run3-verify-flat-install-xml.console.log`). (3) `wtinwcon incrementalupgrade`
  is only the trigger; the logic is in `/bin/server` at `0x2b70f0–0x2b7d40`. (4) Additions: unit tag
  `INCUPDATE1******`; debug build `/bin/brmd5_dbg` shipped in the firmware; `curl … -k` string at `0x44c0f0`.
* The Codex record `emulation_evidence/README_run.md` only reached the login prompt and a manual Apache (401);
  `emu_boot_probe.py` reports `NoWebDaemon` for this rootfs (`boot.json`). The lab VM here needed a stand-in
  `/dev/mem` and five serial ports without backends for the vendor start script to launch `/bin/server`
  (without them `/bin/detectsw` returns 0 and the boot stops at `/bin/login`).

## Impact

An attacker who can deliver an update file gets persistent root code execution on the PDU: full control of the
operating system of a power-distribution device (outlet switching, hidden state, a pivot to the machines it
powers), plus downgrade/replay to any version because the anti-rollback gate is a trailer field. The incremental
path writes arbitrary root-owned files (and persists them across reboots via `/flash2/updates/precopy.sh`) with a 545-byte package without NAND reflashing (and, by overwriting a cron-executed script or injecting shell metacharacters into `install.xml`'s unvalidated `system("cp -af ...")` arguments, can also achieve pre-reboot execution without an MD5 collision).

## Suggested Remediation

1. Verify a vendor signature (e.g. an ECDSA/RSA signature over the whole image and over `install.xml` and every
   packaged file) in `brmd5` with a public key stored outside the update file, and refuse unsigned packages.
2. Validate `install.xml`: allow-list target directories, reject absolute paths, `..` and shell metacharacters,
   and stop passing file names through `system()`.
3. Require the signature again immediately before `nandwrite`/`cp` (close the cron window on the world-writable
   `/tmp/ramdisk1`), and do not download firmware with `curl -k`.

## References

- Firmware URL: https://ftp.wti.com/pub/TechSupport/Firmware_ARM/Power/v4.08/uimage_3352_128512_vmr_v4.08.md5
- Firmware ID: B09-02
- Evidence: `poc/emu/logs/` (QEMU command lines, serial consoles, Level 2 transcript), `emulation_evidence/`
  (earlier boot record)
