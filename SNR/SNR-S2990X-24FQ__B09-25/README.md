# SNR SNR-S2990X-24FQ — Firmware update images are never verified: the only gate compares a magic string, a product marker and a length field

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary: CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` — attacker who supplies the file of an administrator-initiated upgrade (TFTP/FTP server, on-path, download host) |
| Affected firmware | `SNR-S2990X-24FQ_7.5.3.2(R0010.0185).zip` (7.5.3.2 R0010.0185; images `..._R1.0_...img` sha256 `7ee4ad2c…011f1` and `..._R2.0_...img` sha256 `9a6e4ec6…91b66`) |
| SHA-256 | `8ad62e9deeabc4c2d5048d68a533e1edc3b86193030bdb1bd2e28592eb3757c9` (ZIP) |
| Vendor | SNR (NAG); NOS by DCN "Ivy 7.5" on Broadcom Helix 4 (BCM56170 family) |
| Firmware ID | B09-25 |
| Report date | 2026-12-29 |

## Summary
The switch firmware of SNR-S2990X-24FQ carries no code that verifies the authenticity or integrity of a
firmware update. The CLI `copy` command, the Web/HTTP update handler and (per the analysis report) SNMP write
the downloaded file through `writeLocalFile` → `fs_write_file` → `fsImplWrite`, whose only gate
`fsFileValidCheck` checks, for a `*.img` file, the 7-byte magic `nos.img`, a 10-byte product marker copied
from the official image and a big-endian length field (plus a CRC32 only for `pkg` containers). Nothing
computes a digest and no key exists in the image. An attacker who controls the file served for an upgrade, or
the device's stack-distribution TFTP service, can therefore install an image whose kernel and initramfs are
entirely attacker-controlled.

## Vulnerability Details

### 1. Update chain and its only gate
`nos` (`/nos.lzma` in the initramfs, ARM BE8 ELF with symbols, sha256 `f664fa65…a5183`) writes every downloaded
file with `writeLocalFile` (0x00A7B2F8; called by `writeTftp` from `tftp_recvFile`, by the web handler
`httpUpdate`, by `clusterv2MemberWriteImg`, …) → `fs_write_file` (0x00B198BC) → `fsFuncWrite` (0x00EAF1E8) →
`fsImplWrite` (0x00EB34FC). The CLI setter `switchFileCopy_set` and the HTTP handler `respon_tftp_client`
start the copy (`out_run_tftp_copy` → `tftp_recvFile`). `fsImplWrite` calls
`fsFileValidCheck(flags, fmt, &buf, &len)` at 0x00EB360C and aborts on a non-zero result. The check flags are
`fmt->flags` when the caller's write flags contain bit 2, otherwise 0 (0x00EB35B4–0x00EB35D8).

![image](image/1.png)

`writeLocalFile` passes `0xFFFFFFFF` for a new file and `0xFFFFFFFB` (bit 2 clear) when it overwrites an
existing file; `loadWriteFiletoFlash` (0x009CB96C) passes the same `0xFFFFFFFB`.

### 2. What the gate checks for a `*.img` file
The format record comes from the vendor table `optRuleTbl[7]` (0x02A64608, `.data`): type 0, flags `0x13`,
magic `nos.img`. For such a file `fsFileValidCheck` (0x00EB2CA8) does exactly this:
- `isImgPkg`: big-endian u32 at +4 equal to `pkg\0`? If so `fsImgPkgCheck` (entry-length sum plus a CRC32,
  `sysCrc32Get` at 0x00EB60E4); otherwise
- `fsSinglePkgCheck`: `len >= BE32(hdr+0xC) + 16` (0x00EB6B1C–0x00EB6B38), else −42;
- check flag 1: `strncmp(buf, "nos.img", 7) != 0` → −33 (0x00EB2F1C–0x00EB2F60);
- check flag 2: `strncmp(buf + 0x60, *0x02A62CB0, 10) != 0` → −31 (0x00EB3218–0x00EB3244). The marker is the
  board's product tag (`rcEC@@arXY` for R1, `rcEC@@arZZ` for R2), selected by `drvOsInit` at 0x00E934BC.

![image](image/2.png)

The bytes the gate reads from an image are offsets 0–6, 4–7, 12–15 and 96–105 — nothing else. The unknown
header fields at 0x10 and 0x84–0xA8, the FIT hashes (plain CRC32, all matching the shipped data) and the
44,775 bytes after the FIT are never looked at.

### 3. No cryptographic verification anywhere in the image path
A byte scan of all `bl` instructions in `.text` finds `RSA_verify`, `RSA_public_decrypt` and `ECDSA_verify`
called only from libssh, OpenSSL internals and `_dcn_atem_license_decrypt` (licence files). The 26 `MD5_Init`
call sites belong to password hashing, RADIUS, 802.1X, NTP, SNMP and HTTP-digest code; no SHA or HMAC call in
the update chain. The stack transfer between members uses a plain CRC32 (`loadCheckCrc`, 0x009CC12C).
`poc/emu/evidence/static_checks.txt` holds the re-run outputs.

### 4. Activation and limits
The installed file is made bootable by **name** only: `imi_set_img_file` (0x005B6D40; called by the CLI
`imi_set_img_cli`, `snmpSetBootImg`, the Web forms `SetBootFiles…` and `loadWriteFiletoFlash`) →
`sysBootImgSet` (0x00E96088) → `_RawBootImgSet` (0x00E97450), which stores the file name in the
`[primaryimg]`/`[backupimg]` section of the raw `MTD_BOARDINFO` block (callers and addresses confirmed; the
internals of `_RawBootImgSet` as described in the analysis report). The bootloader is not part of the release,
so a vendor check there cannot be excluded.

### 5. Secondary finding: unauthenticated services of the stack-distribution scripts
`/etc/server.sh` (stack "server" boot) sets `tftpd_path="/"` (line 11, when `/imgs/status` is not `1`) and runs
`udpsvd -vE 0.0.0.0 69 tftpd -c $tftpd_path` (line 22): an unauthenticated TFTP server that can create files
anywhere, including `/mnt/flash`, where the boot images live (line 13, `boot_file /mnt/flash/$boot_img`).
`/etc/slave.sh:30-31` starts `telnetd -l sh` (root shell, no login) and `/etc/inittab:2` respawns a root shell
on the console (in the emulated boot that shell answers `id` with `uid=0`; on a device the NOS console agent
that `/etc/profile` starts is expected to occupy it). In `server.sh:29` the test `ps | grep "telnetd"` matches
its own `grep`, so that script never starts telnetd itself. No file in the rootfs or in `nos` references
`server.sh`/`slave.sh`: they are started from outside the image (ODM/stack boot flow), and a default boot does
not run them.

## Proof of Concept
Scripts in `poc/` (Python standard library plus pyelftools/capstone/unicorn from the iotverify environment):

```sh
PY=~/.conda/envs/iotverify/bin/python; cd <report_dir>; mkdir -p _work/forger/fw/poc
ZIP='/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_09/snr/SNR-S2990X-24FQ_7.5.3.2(R0010.0185).zip'
REL='SNR-S2990X-24FQ_7.5.3.2(R0010.0185)'                              # directory inside the ZIP
$PY -I poc/unpack_fw.py --zip "$ZIP" --work _work                      # ZIP -> nos.img -> initramfs -> nos
$PY -I poc/forge_image.py --stock "_work/fw/$REL/SNR-S2990X-24FQ_R1.0_7.5.3.2(R0010.0185).img" \
      --out _work/forger/fw/poc/SNR-S2990X-24FQ_R1.0_forged.img       # forged image, same size as the original
$PY -I poc/unpack_fw.py --img _work/forger/fw/poc/SNR-S2990X-24FQ_R1.0_forged.img --work _work/forger --rev R1
$PY -I poc/emu/emu_gate.py --work _work --forged-bootable _work/forger/fw/poc/SNR-S2990X-24FQ_R1.0_forged.img
$PY -I poc/emu/vm_poc.py --work _work/forger --rev R1 --scenario forged   # one QEMU VM, unshare -Urn
$PY -I poc/emu/vm_poc.py --work _work --rev R1 --scenario stack          # one QEMU VM, unshare -Urn
$PY -I poc/unpack_fw.py --zip "$ZIP" --work _work/verify               # second extraction, hashes compared
$PY -I poc/static_checks.py --work _work --out _work/static_checks.txt
$PY -I poc/emu/collect_evidence.py --work _work --forged-work _work/forger   # -> poc/emu/evidence/
$PY -I poc/make_shots.py --work _work                                  # -> image/*.png
```
`forge_image.py` keeps the 256-byte vendor header and the exact file size and patches the built-in initramfs
in place: `/etc/inittab` line 3 becomes `::once:/etc/slave.sh` and `/etc/slave.sh` becomes an attacker script
that prints a marker and runs `telnetd -l sh -p 2323`. The gzip stream is recompressed and zero-padded to its
old length; the FIT CRC of `kernel@1` is refreshed (0x34108EEA). Forged image: 21,142,951 bytes, sha256
`1ea86495d26b102ed126291f46c4e9e07ad9d298f2fab0d27460ca2dd0b97d2e`; only those two initramfs files differ
from the stock image.

## Emulation Verification
**Environment.** `emu_boot_probe.py` refuses the rootfs (`UnsupportedArch`, `arch: armeb`, see
`emulation_evidence/boot.json`), and the vendor zImage prints nothing on QEMU `virt` (no Broadcom board
support), so the Codex pass built a Linux 6.12 BE8 kernel (`emulation_evidence/virt-be.zImage`) and booted the
vendor initramfs with it (`qemu-system-arm -M virt -cpu cortex-a15 -accel tcg -m 768M … -kernel virt-be.zImage
-initrd <initramfs> -append 'console=ttyAMA0 … mtdparts="mtdram test device:…" rdinit=/lab/start'`). In that
VM the vendor `/init`, `/etc/init.sh` and `/etc/profile` run unmodified, but the Broadcom kernel modules are
rejected (`invalid module format`) and the NOS daemon dies: `cpld init fail:-1!`, `bsp interrupt init
fail:-1!`, `recv signal 11`. The CLI/Web/SNMP copy path can therefore not be driven end to end.

**Level 2 — the vendor gate itself** (`poc/emu/emu_gate.py`, Unicorn, `nos` mapped unpatched, CPSR.E=1 for
BE8). `fsFileValidCheck` is called with the vendor format record and the write flags of `writeLocalFile`:

![image](image/3_emulation.png)

Stock image → accepted; stock image truncated by one byte → `rejected (-42)`; **vendor header + 196,352
attacker bytes → `accepted (0)`**; **the bootable forged image → `accepted (0)`**; magic or marker damaged →
rejected (−33 / −31), which shows that these two strings are all that stands between an attacker and success.
With the overwrite flags (`0xFFFFFFFB`) 512 bytes without any vendor header are accepted once the length field
is zeroed.

**Level 1 — the forged image boots** (`vm_poc.py --scenario forged`). The initramfs carried by the forged
image boots with the vendor `/init`; init runs the attacker's inittab line, the script prints its marker and
its telnet daemon hands out a root shell without any login:

![image](image/4_emulation.png)

**Level 1 — the stack-distribution scripts** (`vm_poc.py --scenario stack`, stock R1.0 initramfs plus a
`/lab/poc.sh` observer). After the plain vendor boot there is no listener. Running the unmodified
`/etc/server.sh` opens `udp 0.0.0.0:69` (`udpsvd … tftpd -c /`); the host then writes a new file and
**overwrites the existing `/mnt/flash/nos.img`** through TFTP without any credential (identical md5 in the
guest). Running the unmodified `/etc/slave.sh` opens `tcp :::23`; a telnet client gets `uid=0` with zero login
prompts, as does the serial console:

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Gate reads only magic, marker, length field of a `*.img` | Read hook: offsets 0–6, 4–7, 12–15, 96–105; forged and bootable-forged images accepted |
| No digest/signature on the update path | Forged image accepted by the unmodified vendor code |
| `server.sh` starts a writable TFTP server on `/` | `udp 0.0.0.0:69`, file created and existing file overwritten, no credential |
| `slave.sh` starts `telnetd -l sh`; console shell | `uid=0` over telnet and on the console, no login prompt |
| `server.sh` starts telnetd (analysis report) | Not observed: its `grep` matches itself (transcript, LAB B) |

Not verified: the authenticated CLI/Web/SNMP copy on a running NOS, the BOARDINFO activation and reboot, the
bootloader, a real device, and whether `server.sh`/`slave.sh` are ever started in the field.

## Impact
An attacker who can serve or alter the file of a firmware upgrade — the TFTP/FTP/HTTP server named in the
`copy` command or the Web update URL, or an on-path host — installs an image with full control over kernel,
initramfs and NOS: persistent code execution with the device's highest privileges, configuration and
credential theft, and a permanent brick. The strings that are checked are public values of the official
image. Where the stack-distribution service is running, no user interaction is needed at all: the boot image
in `/mnt/flash` is overwritten through TFTP, or a root shell is available over telnet (`AV:A/AC:L/PR:N/UI:N` =
8.8). In the emulated boot the serial console itself is a root shell as well.

## Suggested Remediation
1. Sign every release image (for example an RSA/ECDSA signature over the FIT in a dedicated FIT node or in
   the `nos.img` header) and verify it in `fsFileValidCheck` against a public key stored in the device before
   any write or activation; reject unsigned images.
2. Have the bootloader verify the same signature before loading an image, and bind the `BOARDINFO` entry to a
   digest of the image, not only to its name.
3. Remove `tftpd -c /`, `telnetd -l sh` and the respawning console shell from `server.sh`, `slave.sh` and
   `inittab`; authenticate the stack-distribution service.

## Verification notes
- Re-extracted the release with a standard-library unpacker (`poc/unpack_fw.py`); ZIP, both images, both
  `root.cpio` (R1 `7e867717…`, R2 `d32b2042…`) and both `nos` hashes match the Codex record and a second
  independent extraction.
- **Correction to the analysis report:** `fsFuncWrite` is at 0x00EAF1E8 (0x00EAF158 is `fsFuncOperStart`);
  the gate also compares a 10-byte product marker at 0x60 that the report does not mention; for `*.img` the
  pkg/length dispatch always runs, while the magic and marker tests depend on the caller's write flags.
- `server.sh:29-30` does not start telnetd in practice (the `grep` matches itself); the telnet root shell
  comes from `slave.sh`. `/bin/unmakepkg`, used by `/etc/unmakepkg.sh`, is not in the image.
- The draft Level-2 transcript of the interrupted first attempt used a hand-built format record without flag
  `0x10` and reported "no check at all" for overwrite writes; with the vendor record the length check does run
  (truncated image → −42). The evidence in this report was re-captured with the vendor record.
- All outputs in `poc/emu/evidence/` (SHA256SUMS) were produced by the scripts above on 2026-12-29 on the
  Tsinghua server itself (`ssh Tsinghua` has no alias there). The whole chain was then re-run once more from
  an empty scratch directory with these commands: every step exited 0, the Level-2 transcript was byte-identical,
  the forged image had the same sha256, and both VM runs gave the same verdict lines.

## References
- Firmware URL: https://data.nag.wiki/SNR%20Switches/Firmware/SNR-S2990X-24FQ/recommended/SNR-S2990X-24FQ_7.5.3.2%28R0010.0185%29.zip
- Firmware ID: B09-25 (analysis: `analysis_batch_09/runs/B09-25/`, verdict `NO_VERIFY`)
- Codex emulation record: `emulation_evidence/README_run.md`; PoC evidence: `poc/emu/evidence/`
