# Linksys LGS328C / LGS352C — Firmware update has no signature verification: a fixed magic and two key-less CRC32 values are the only checks on an uploaded image

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-353 (Missing Integrity Check), CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (upload by an authenticated management user on the LAN); 7.5 `CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` for a man-in-the-middle on the image-fetch paths that use plaintext HTTP / TFTP |
| Affected firmware | `LGS328C-LGS352C_1.00.01.02.imag` (1.00.01.02, header date 2020-12-03, Realtek SDK 3.2.0, RTL930X/931X) |
| SHA-256 | `062d5c89f2645585f1ee2af3b198e1ab980065dacd9185c2555c49cf5dd04fa8` |
| Vendor | Linksys (Belkin International) |
| Firmware ID | B08-04 |
| Report date | 2026-12-29 |

## Summary

Firmware 1.00.01.02 of the Linksys LGS328C / LGS352C managed switches (MIPS32 BE, uClibc) installs upgrade containers without any cryptographic
signature check. The only device-side gate for an uploaded file is `CreateImage -g '07600001' -d <file> -o /tmp/upgrade`, which compares the header
magic with a public constant and two CRC32 values that it recomputes itself; nothing is signed and no secret is involved. The model check that follows
(`./iss_imagecheck.sh`) is a script *taken from the uploaded package*, as is the flasher script, and `series_vmlinux.bix` is written to NAND with
`nandwrite` without any further check. Anyone who can supply an image — an attacker holding management credentials (web / REST upload), or a
man-in-the-middle on the plaintext REST `upgradeURL` / CLI `tftp://` fetch paths — therefore installs arbitrary firmware, and the scripts inside the
container already run as root while the "check" is still in progress. In QEMU the vendor `CreateImage` accepted a tampered container after
re-computing its 8 CRC bytes with zlib's `crc32()`, the replayed vendor command sequence extracted it and executed its replaced `iss_imagecheck.sh`
as uid 0, while the same container with the original CRC bytes was rejected.

## Vulnerability Details

**Container format** (`poc/unpack.py`): a 64-byte big-endian header — `0x00` magic `0x07600001`, `0x04` header CRC, `0x08` date, `0x0c` payload size,
`0x10` company `belkin`, `0x18` data CRC, `0x1c` version, `0x20` module `IMG-1.00.01.02` — followed by a POSIX tar with `image/series_vmlinux.bix`
(64-byte header + LZMA kernel with the initramfs), `image/iss_imagecheck.sh`, `image/iss_nand_imageupgrade.sh` (+ NOR / rescue variants) and
`image/supportlist.txt`.

**The gate.** `SNUpgradeFileCheck` (`bin/Mercury.snos` 0x1bcb930) runs its command strings through `execmd_return` (popen; returns -1 on a non-zero
exit status). It is called from `HttpHandleUpgradeFromMSR` (web upload), `IssFirmwareUpgrade` (CLI `firmware upgrade tftp://…`),
`CliIssCopyToStartupFile` and `SN_RESTful_System_Config_Restore_Post`; the REST / cloud task `SN_RESTful_FW_Uprade_Process` uses the `…InBackground`
twin described below.

| Step | Command string (`.rodata` address) | What it establishes |
|---|---|---|
| 2 | `CreateImage -g '07600001' -d '/tmp/upgrade/%s' -o /tmp/upgrade 2> /dev/null` (0x026297fc) | magic + CRC check, decapsulation; exit 0 = accepted |
| 4 | `cd /tmp/upgrade; tar -xf BKS-RTL93xx.image; rm BKS-RTL93xx.image` (0x0262991c) | untar in the staging directory |
| 5 | `if [ -e /tmp/upgrade/current_config ];then echo 3 ;else if [ -e /tmp/upgrade/image ];then echo 1 ;else echo 2 ;fi;fi;` (0x02629960) | 1 = firmware, 3 = config restore |
| 6 | `cd /tmp/upgrade/image;./iss_imagecheck.sh %s` (0x026299d8) | "supports this board?" |

(Step 1 at 0x02629708 stages the upload with `rm -r /tmp/upgrade; … mkdir /tmp/upgrade; mv '%s' /tmp/upgrade;`;
step 3 at 0x02629868 reads the `magic number` line of `file_info.txt` back.)

![image](image/2.png)

`bin/CreateImage` (not stripped, sha256 `585a3035…2b9b7fc`) is the whole verification. Its `-d` handler in `main()` calls `check_file_crc32()` at
0x401504 unless `-s` ("extract header skip crc check") was given — the device does not pass `-s`. `check_file_crc32` (0x403860) performs exactly three
comparisons: header word 0 == the magic given with `-g` (0x4039c4-0x4039e4), `hdr[0x18]` == CRC32 of the payload (0x403a5c-0x403abc) and `hdr[0x04]`
== CRC32 of the 64-byte header with that field zeroed (0x403b0c-0x403b48). `decapsulate()` then only requires a regular file of `filesize + 64` bytes
(0x402df8, 0x402f7c-0x402f90) and writes `BKS-RTL93xx.image` + `file_info.txt`. A failure gives exit code 1 and `strerror:Invalid argument`.

![image](image/1.png)

The CRC is the standard CRC-32 table (polynomial 0xEDB88320, table at 0x415210), but `crc32`/`update_crc32` (0x403530 / 0x4035dc) start the register
at 0 and skip the final complement, i.e. `zlib.crc32(buf, 0xffffffff) ^ 0xffffffff`. The same tool builds valid containers in `-e` (encapsulate) mode,
which the device itself uses for configuration backups (`CreateImage -e -f Config.tar.bz2 -g %s …`, 0x0262a510).

**After the gate nothing is verified.** `iss_imagecheck.sh:4` greps the model name in `supportlist.txt` — a file that ships inside the same package.
`SNUpgradeFile` (0x1bcc07c) then executes the flasher from the package as root: `cd /tmp/upgrade/image;./iss_nand_imageupgrade.sh %d %s %s %s`
(0x02629a94), which runs `flash_eraseall $2` and `nandwrite -p $2 ./series_vmlinux.bix` (lines 47-49) on the requested partition; the NOR and rescue
scripts are equivalent. Both `iss_imageupgrade.sh` and `iss_nand_imageupgrade.sh` contain a block (lines 10-41, write at line 34) that writes
`<series>_u-boot.bin` to `/dev/mtd0` if the package carries such a file. Neither the check functions nor the scripts compare versions, so downgrades
are not prevented.

![image](image/3.png)

**Background variant.** `SNUpgradeFileCheckInBackground` (0x1bccaa8, called only by `SN_RESTful_FW_Uprade_Process`) issues the same gate, the untar
and the model check as `( … ) &` (0x02629f2c, 0x02629fec, 0x0262a034). The return values of the detached commands are never tested and the function
always returns 1 unless its last foreground output is `1` (0x1bcce5c-0x1bccec8), so there even the CRC result is unused.

**Config restore shares the pipeline.** A package of type 3 makes `SNUpgradeFile` run `sed -i '1i root::0:0:root:/:/bin/sh' current_config/passwd_j`
(0x02629c90) and then install the package's `SNCSR.conf`, `users`, `privil` and `passwd_j` (as `passwd_jwt`) under
`/mnt/data/iss_config/current_config` (0x02629d08). At the next boot `/etc/rc:222-226` copies `passwd_jwt` over `/etc/passwd`, and `/etc/rc:217-220`
starts `telnetd -p 8088`. The shipped `/etc/passwd` is already `root::0:0:root:/:/bin/sh` (empty password) and `/etc/inittab:2` respawns a root shell
on `ttyS0`.

## Proof of Concept

Everything below was run on the server against the unmodified firmware file; scripts are in `poc/`.

```sh
FW=~/FirmwareUpdateAudit/downloads/batch_08/linksys/LGS328C-LGS352C_1.00.01.02.imag
D=<report_dir>/_work/poc; mkdir -p $D/u $D/imgs
python3 -I poc/unpack.py $FW $D/u                              # header.txt, pkg/, root.cpio, rootfs/
python3 -I poc/forge.py $FW $D/forge                           # tampered*.imag, wrongmagic.imag
cp $D/forge/*.imag $D/imgs/ && cp $FW $D/imgs/orig.imag
bash poc/gate_qemu_user.sh $D/u/rootfs $D/imgs $D/l2          # level 2: vendor CreateImage under qemu-mips
python3 -I poc/emu/run_vm.py $D/u/root.cpio ~/datasets/kernels/mipseb $D/imgs $D/vm $D/l1   # level 1
python3 -I poc/make_shots.py --rootfs $D/u/rootfs --pkg $D/u/pkg --evidence emulation_evidence --images image
```

1. **Forge** (`poc/forge.py`): re-create the tar with an added line in `image/supportlist.txt`
   (`PWN-BOARD MagicNumber 0x00000000 930X …`), a replaced `image/iss_imagecheck.sh` (writes
   `/tmp/forged_marker.txt`, prints `0`) and a new `image/FORGED.txt`; `series_vmlinux.bix` stays byte-identical
   (sha256 `82ab699e…eb9c4`). Then re-stamp 8 bytes — the complete "signature" the device demands:

   ```python
   def vcrc(b): return zlib.crc32(b, 0xffffffff) ^ 0xffffffff     # CreateImage crc32()/update_crc32()
   struct.pack_into('>I', b, 0x18, vcrc(b[64:]))                  # data CRC
   b[4:8] = b'\0' * 4; struct.pack_into('>I', b, 4, vcrc(b[:64])) # header CRC
   ```

   Result: `tampered.imag`, data CRC `0x347be292`, header CRC `0x26d9c3c5`, sha256
   `261080b888e3f46ca981b0ef4f7435f2daa5855865c1f949277db8c8565fd163`. The control `tampered_stale_crc.imag`
   (same tar, CRC fields untouched) has sha256 `87e5310e1fcf72b3f24f6b0e54e0a55e77d19b1e0b1e5cd57e6f13e657ff7867`.
2. **Vendor gate under qemu-mips** (`poc/gate_qemu_user.sh`): the forged container is decapsulated exactly like
   the vendor image; only the untouched-CRC control and a wrong magic are refused.
   ![image](image/4_emulation.png)
3. **Inside the emulated device** (`poc/emu/guest_gate.sh`): the vendor command strings are replayed with the
   forged file as the upload. `CreateImage` exits 0, `tar -xf` unpacks the replaced script, the model check now
   answers `0` for a board that is in no Linksys list, and the script runs as uid 0.
   ![image](image/5_emulation.png)

## Emulation Verification

Dynamic confirmation in QEMU (see `tools/emu/EMULATION_GUIDE.md`); raw logs are in `emulation_evidence/` (Codex base record) and
`emulation_evidence/report_run_2026-12-29/` (this run).

- **Level 1 — full-system QEMU (mipseb).** `qemu-system-mips -M malta -cpu 24Kf -m 512M -accel tcg -kernel
  ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd boot.cpio.gz -append "console=ttyS0,115200
  rdinit=/lab/init panic=-1" -netdev user,restrict=on,hostfwd=tcp:127.0.0.1:<p1>-192.168.0.15:8000,
  hostfwd=tcp:127.0.0.1:<p2>-192.168.0.15:8088 -device pcnet`. `boot.cpio.gz` is the vendor initramfs CPIO,
  byte for byte, plus a small lab CPIO (substitute `mii.ko`/`pcnet32.ko`, the PoC, the three containers). The
  firmware's own `/init` → `/etc/inittab` → `/etc/rc` ran: `uhttpd` :8000 answered `HTTP/1.1 200 OK` to `GET /`
  and `telnetd` :8088 accepted `root` with an empty password (`Uid: 0 0 0 0`). QEMU was terminated afterwards.
- **Level 2 — qemu-user.** `qemu-mips -L <rootfs> bin/CreateImage -g 07600001 -d <file> -o <dir>`, six cases.

| Claim (static) | Level 2 (qemu-mips) | Level 1 (full system) |
|---|---|---|
| magic must equal the `-g` value | vendor image with `-g 07600002` → exit 1; wrong-magic container with `-g 07600002` → exit 0 | not run |
| data CRC / header CRC are verified | `tampered_stale_crc.imag` → exit 1, `strerror:Invalid argument`, no output | same: exit 1, `file_info.txt` missing |
| CRC is key-less: re-stamped container passes | `tampered.imag` → exit 0, `BKS-RTL93xx.image` + `file_info.txt` written | exit 0, header crc `0x26d9c3c5`, data crc `0x347be292` |
| package contents are attacker-controlled | — | type 1; `FORGED.txt` present, `iss_imagecheck.sh` 225 bytes, `PWN-BOARD` line in `supportlist.txt` |
| model check uses the package's own files | — | vendor script: `NOT-A-LINKSYS-BOARD` → 1; forged script → 0 and `forged iss_imagecheck.sh ran as uid 0` |
| `telnetd -p 8088` + `root::` account file | — | root login with empty password over TCP 8088 |

Not verified in emulation: the HTTP/REST upload handlers themselves. `Mercury.snos`, which hosts them, exits with status 139 right after `NP_BOARD
[SnBoardMagicNumberGet(1422)]: Fail` (the Realtek switch driver `rtcore.ko`, built for the vendor kernel 3.18.24, cannot load on the Malta board), so
the PoC replays the handlers' exact command strings instead of sending an HTTP request and their authentication was not re-verified. The NAND write
(no MTD in QEMU) and any check by U-Boot (not part of the image) were not exercised either.

## Impact

An attacker who can get a container to any update entry point (web upload, REST `upgradeURL`, cloud task, CLI `firmware upgrade tftp://…`, or config
restore) obtains full, persistent control of the switch: the container's scripts run as root during the check itself, an arbitrary
`series_vmlinux.bix` is written verbatim to the firmware partitions, the bootloader partition can be overwritten when a `<series>_u-boot.bin` is
included, older firmware can be re-installed, and a type-3 "restore" installs an attacker-chosen user database and configuration together with a
password-less `root` account that `telnetd` exposes on TCP 8088. A modified image is indistinguishable from a genuine one to the device, so transport
protection alone cannot prevent this.

## Suggested Remediation

1. Sign every release container (e.g. an Ed25519 / RSA-PSS signature over header and payload) with a vendor key
   and verify it with a public key stored in the device (rootfs and bootloader) before the container is unpacked
   or anything in it is executed; verify the same signature in U-Boot before booting a newly written image, and
   add an anti-rollback counter.
2. Stop running scripts from the archive: keep `iss_imagecheck.sh` and the flasher on the device, take the
   expected magic / model list from device data instead of the package, make the background path consume the
   gate's result, and remove `-s` and the `fac_fw` debug override from production builds.
3. Remove the password-less `root` account (hashed, per-device password; never force `root::` into restored
   configurations), disable `telnetd`, and serve the REST interface over the HTTPS setup commented out at `/etc/rc:214`.

## Verification notes

Re-verified against the firmware file (read-only): header fields and sizes, tar / bix / initramfs layout, `.dynsym` addresses of the handler symbols
and their callers, the `.rodata` strings and their addresses, the option dispatch of `CreateImage` (`main()` jump table at 0x40445c), every `jal` to
`check_file_crc32` / `check_magic_number`, and the quoted lines of `/etc/rc`, `/etc/inittab`, `/etc/passwd` and the package scripts
(`poc/static_evidence.py`, `poc/disasm_fn.py`; output kept in `emulation_evidence/report_run_2026-12-29/`). Differences from the original analysis
report and `verdict.json`:

- The report says the CRC32 code in `CreateImage` is dead on the device path (even the CRC is not executed) and
  that the `-g` magic is never compared. **Corrected:** the `-d` handler of `main()` calls `check_file_crc32` at
  0x401504 before `decapsulate()` (the upgrade command has no `-s`), and that function compares header word 0
  with the `-g` value (0x4039c4-0x4039e4); stale CRC values or a wrong magic give exit code 1. So the accurate
  description is "key-less CRC32 + constant magic", not "no check at all". The classification (no signature
  verification at all) stands — the forged container shows the CRC is no obstacle. The vendor CRC is *not* plain
  `zlib.crc32` (register starts at 0, no final complement). Only `check_magic_number` (0x400ddc) is `-a`-only.
- Line numbers: the active `uhttpd -p 8000` line is `/etc/rc:213` (`:214` is the commented-out HTTPS line);
  `cp … passwd_jwt /etc/passwd` is `/etc/rc:224` (block 222-226; `verdict.json` says 226);
  `CliIssCopyToStartupFile` starts at 0x1bb2550 (0x1bb27a0 lies inside it).
- The `<series>_u-boot.bin` write to `/dev/mtd0` was attributed to the NOR script only; it is in
  `iss_nand_imageupgrade.sh:10-41` as well (there the preceding `erase` receives an unexpanded `expr` string as
  its size, so only the `write` would be effective). Not exercised.
- The Codex record (`emulation_evidence/README_run.md`) only reached `GET /` on the emulated device; the gate,
  the package handling and the telnet login were added in this run.
- PoC note: `CreateImage` formats `<-o dir>/BKS-RTL93xx.image` into a 128-byte stack buffer (`decapsulate`,
  0x403058); with an `-o` path of 110 characters or more it corrupts its saved frame pointer and exits 139
  after writing the files (not reachable on the device, which passes `-o /tmp/upgrade`), so `poc/gate_qemu_user.sh`
  uses a relative output directory. The forged containers are reproducible (fixed tar time stamps).

## References

- Firmware URL: https://downloads.linksys.com/support/assets/firmware/LGS328C-LGS352C_1.00.01.02.imag
- Firmware ID: B08-04
- Analysis report: `analysis_batch_08/runs/B08-04/report.md` (verdict `NO_VERIFY`), `verdict.json`
- Emulation record: `emulation_evidence/README_run.md` (Codex), `emulation_evidence/report_run_2026-12-29/` (this run)
