# XtendLan NVR-801J — Firmware update chain has no integrity verification: an upgrade package flashes attacker-chosen regions (incl. u-boot) and runs root shell commands

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); also CWE-345 (Insufficient Verification of Data Authenticity), CWE-78 (OS Command Injection via upgrade descriptor) |
| CVSS 3.1 | 8.0 `CVSS:3.1/AV:A/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` (PR reflects "a valid DVRIP/web user"; the required privilege level was not determined — see Emulation Verification) |
| Affected firmware | `FW-NVR-801J__V4.02.R11.20150429.zip` (V4.02.R11, build 2015-04-29; Xiongmai OEM board `MBD6304T`) |
| SHA-256 | `0a50c04d99c181b22f51f8257795af77d23fe4ee8a7de5ae3e49288909c5b4f0` (inner `.bin` `8d48aff3d3e15c631b0ec254bd0ff4708d86e22860347200a7dd874271a92ba6`) |
| Vendor | XtendLan (device software by Xiongmai: `/var/Sofia`, DVRIP, uc-httpd 1.0.0) |
| Firmware ID | B16-11 |
| Report date | 2026-12-29 |

## Summary

The NVR-801J firmware is updated from a plain zip archive containing a clear-text `InstallDesc` (JSON) and
several partition images. The vendor upgrader (`CUpgrader` inside the main application `/var/Sofia`,
ELF32 ARM, static, stripped, sha256 `d0840365…6ac56`) never authenticates such a package: there is no
signature, MAC or checksum, the uImage header CRCs are never read, and the flash destination is taken
verbatim from the attacker-supplied uImage header (`ih_load`/`ih_size`) — so the boot-loader partition
(`0x0–0x80000`) can be overwritten. `InstallDesc` additionally implements a `"Shell"` command whose
`"Script"` string is passed to `system()` as root. Anyone who can deliver an upgrade package to the
device (DVRIP `OPSystemUpgrade` on TCP/34567, the web upload, a shell on the device) therefore gains
persistent root code execution. Both facts were re-derived from the binary and reproduced in full-system
QEMU with the unmodified firmware.

## Vulnerability Details

**Package format.** `FW-NVR-801J__V4.02.R11.20150429.bin` is a zip with `InstallDesc` plus five
uImage-capped CramFS images (`custom/romfs/user/web/logo-x.cramfs.img`). Stock `InstallDesc`:
`{"UpgradeCommand":[{"Command":"Burn","FileName":"custom-x.cramfs.img"}, …], "Hardware":"MBD6304T",
"Vendor":"General","CompatibleVersion":1}`. All fields are under the attacker's control.

**Upgrade flow.** Every entry point converges on `CUpgrader::upgrade(this, zipdir, force)` at `0x6840f8`
(`CUpgrader::upgrade file list:` 0x92fd6c): open the zip, find `InstallDesc` (0x92fd8a, reference at
0x6844f0), read 0x400 bytes, parse JSON, run compatibility checks, then iterate `UpgradeCommand`
(0x684d44…). Dispatched commands include `Burn`, `BurnAll`, `RemoveFile`, `RemoveDir`, `SetHWMac`, `Shell`,
and callbacks registered for `Script`. Network upload (`OPSystemUpgrade` 0x8dbd26, landing file
`/var/getZipData_info.zip` 0x8dbe03) and the CLI both feed `CUpgrader::putBuffer()` and then call the
same `onUpgrade` → `upgrade` routine; there is no separately protected path.

**1. No integrity check at all.** Between the header read and the flash erase in
`CUpgrader::burnPartion` (0x683848) there is no CRC/hash/signature call: the 64-byte uImage header is
read at 0x6838bc–0x6838c4, `ih_load` (0x683994) and `ih_size` (0x6839b4) are byte-swapped, the end
address is formed at 0x6839e8, and the write pointer is initialised with `ih_load` at 0x683c00.
The only size gate (0x6839f8–0x683a24) rejects a declared size smaller than the zip entry and, for
`ih_load == 0`, exactly 8/16/32 MiB; `BurnAll` skips even that (0x6839f4 → 0x683bf0). The flash layer
(`flash/flash.c`, `FlashInit` 0x80b978) only refuses addresses above 0x1000000 ("Invalid Addr"), so every
partition, including `boot`, is a valid target.

![image](image/1.png)

**2. Only self-declared compatibility checks.** `Hardware`, `Vendor`, `Version` are compared for string
equality with the board's `ProductDefinition`, `CompatibleVersion` as an integer. A non-zero third argument
prints `upgrader force upgrade!` and skips all of them, and a package field holding the magic string
`"SkipCheck"` disables the corresponding comparison — none of this is a security check.

![image](image/3.png)

**3. Root command execution from the descriptor.** For `{"Command":"Shell","Script":"…"}` the loop
fetches `UpgradeCommand[i]["Script"]` and passes it to uClibc `system()` (`bl 0x14214`, a stack-protector
stub that ends in `b 0x14158`; `0x14158` uses the `system(NULL)` default string `"exit 0"` at 0x8c06b3).
`/var/Sofia` runs as root (`/etc/init.d/rcS` line 59 starts it via `dvrHelper`).

![image](image/2.png)

## Proof of Concept

Tools are in `poc/` (see `poc/emu/README.md`); packages are ordinary zips, no key or secret is needed.

1. Build the packages: `~/.conda/envs/iotverify/bin/python -I poc/mkpoc.py /tmp/poc`
   (`poc_shell.zip`, `poc_burn_uboot.zip`, `poc_burnall_zero.zip`, `poc_badcrc.zip`,
   `poc_skipcheck.zip`, and the negative control `poc_wronghw.zip`).
2. Deliver one of them to the device: firmware-upgrade page of the web UI, DVRIP `OPSystemUpgrade`
   (TCP/34567), or, with a shell, `/var/Sofia --upgrade '"/mnt/usb/poc_shell.zip"'` (the CLI strips the
   first and last character of `argv[2]`, hence the literal quotes).
3. `poc_shell.zip` → `Script` runs as root. `poc_burn_uboot.zip` → uImage header with
   `ih_load=0x10000`, `ih_size=0x1000` → flash range `[0x10000,0x11000)` inside the 512 KiB boot partition.
   `poc_badcrc.zip` differs only by corrupted `ih_hcrc`/`ih_dcrc` and is accepted the same way.

The same steps were executed against the unmodified binary in QEMU (commands and real output below):

![image](image/5_emulation.png)

## Emulation Verification

**Level 1 — full-system QEMU, armel, unmodified vendor rootfs** (`qemu-system-arm -M virt,highmem=off
-cpu cortex-a15 -m 512M -accel tcg -kernel vmlinuz-6.1.0-50-armmp -initrd <initramfs> -append
'console=ttyAMA0,115200 rdinit=/init'`; script `poc/emu/run_vm.sh <firmware.zip> <scratch>`; reference
transcript `poc/emu/console.log`). The rootfs was assembled as `rcS` mounts it, `/var/Sofia` extracted
from `usr/bin/Sofia.tar.lzma` by the vendor `tar`, and each package was fed with `/var/Sofia --upgrade`:

| test (`poc/emu/console.log` lines) | observed output of the unmodified `/var/Sofia` |
|---|---|
| `shell` (111–263) | `CUpgrade::onUpgrade  cmd:Shell  progress:100`, `upgrade success!`; marker file created, owner `root`, `Uid: 0 0 0 0` |
| `burn_uboot` (265–412) | `BurnPartion 'boot-poc.img' to [00010000, 00011000]`, `start:10000,length:10000` |
| `burnall_zero` (414–561) | `BurnALL 'boot0-poc.img' to [00000000, 0007f000]`, `start:0,length:10000` |
| `badcrc` (563–710) | identical to `burn_uboot` — corrupted CRCs accepted |
| `skipcheck` (712–860) | no `check failed`, `BurnPartion 'boot-poc.img' to [00010000, 00011000]` |
| `wronghw` (862–1008) | `Upgrade check failed! Hardware:MBD6304T BOGUS-BOARD`, script not run |
| `stock` (1010–1169, control) | `BurnPartion 'custom-x.cramfs.img' to [00b80000, 00e73000]` |

![image](image/4_emulation.png)

**What this proves:** the vendor upgrader accepts an unsigned package, ignores the uImage CRCs, derives
the erase/write range solely from the package header (also for offset 0 of the boot partition), and
executes the `Shell` script as root. Static vs. dynamic results agree; additionally observed: a failed
check or burn is not propagated (the CLI still prints `upgrade success!`, exit code 0), and after the first
failed `Burn` no further command runs (stock package: only `custom` attempted).

**Limits.** (a) The generic kernel has no SPI-NOR/MTD driver: `/proc/mtd` was a stand-in file with the
board layout and `/dev/mtd0..6` regular files, so the physical erase fails with
`LIBDVR : FILE -> flash/flash.c, LINE -> 206: Mem Erase Failed` and the bytes are not written in the
emulator; everything before that ioctl is genuine. (b) The network entry points were **not** exercised:
booting the firmware the normal way (vendor `rcS`, earlier run recorded in `emulation_evidence/`) ends
with `Sofia` receiving SIGSEGV 3 s after start because the HI3520D video/display hardware is missing —
only `telnetd :23`, `dvrHelper :9527` and `macGuarder :9530` listen, `GET /` is reset (curl 56), and
`emu_boot_probe.py` returns `NoWebDaemon`. The required session privilege for `OPSystemUpgrade`/web
upload therefore remains undetermined; the emulated delivery used the CLI uploader, which shares the
`putBuffer`/`onUpgrade` pipeline with the network upload. (c) `emulation_evidence/` (86 files, SHA256SUMS
all OK) lacks the scripts it cites (`runvm.py`, `prepare.sh`, `probe.sh`, `virt-init.sh`) and
`verification.txt`; its run logs and console captures were read and cross-checked, not re-run.

## Impact

An attacker on the LAN (or with any DVRIP/web account, e.g. a low-privileged one) can flash arbitrary
content to any flash region — including a modified root file system or the boot loader — and run
arbitrary commands as root during the "upgrade". This yields full, persistent control of the recorder:
firmware implants, disabled authentication, brute-force/botnet enrolment, or a bricked device. No secret
from the vendor is required.

## Suggested Remediation

1. Sign every upgrade package (e.g. RSA-3072/Ed25519 over the digest of `InstallDesc` + all images) and
   verify the signature with a public key stored in the boot loader / read-only rootfs **before** executing
   any `UpgradeCommand`; fail closed.
2. Drop the `Shell`/`Script` commands from `InstallDesc` (or restrict them to a fixed, signed command
   list), verify the uImage header CRCs, and allow `Burn` targets only inside the partition table — never
   the `boot` partition unless the boot image itself is signed.
3. Add an anti-rollback counter, propagate upgrade failures to the caller, and stop starting `telnetd`
   unconditionally with a hard-coded root hash (`/etc/passwd`: `root:absxcfbgXtb3o`).

## Verification notes

Everything below was re-checked against the firmware file itself (read-only unpack, `poc/unpack.py`,
`poc/dis.py`); stock uImage header/data CRCs are valid (so the vendor could check them but does not).
Corrections to `analysis_batch_16/runs/B16-11/report.md`:

- **`SkipCheck`:** not a package key that triggers force mode. `upgrader force upgrade!` comes from the
  third argument of `CUpgrader::upgrade` (caller-supplied, 0x6846d8–0x6846e4); `"SkipCheck"` is a magic
  *value* of the package's `Hardware`/`Vendor`/`Version` fields that disables the respective equality
  check (0x6847a4, 0x6848dc, 0x684910). Confirmed dynamically (`skipcheck` vs `wronghw`).
- **Size gate (0x6839f8–0x683a28):** the 8/16/32 MiB exclusion applies only when `ih_load == 0`, and
  `BurnAll` bypasses the gate completely; the report did not mention either condition. Shown with
  `burnall_zero` (`[00000000, 0007f000]` accepted).
- **CLI entry:** `Sofia --upgrade` is not a separate path — it streams the file to `putBuffer()` and
  reuses the network-upload handler (0x282b10–0x282be0); it also strips the first/last character of
  `argv[2]`. The report listed it as an independent entry with unspecified checks.
- **`system()` chain:** `0x14214` is a stack-protector stub, the actual callee is `0x14158` reached by
  `b` at 0x1424c (identified as `system()` by its `"exit 0"` NULL default); the report's shorthand
  "0x14214 → 0x14158" is correct in substance.
- **Crypto strings:** the binary does contain RSA/MD5/SHA-1 code and a PEM header — in the peersec SSL
  stack (`Source/NetCommunicate/ssl/src/…`, `-----BEGIN RSA PRIVATE KEY-----` 0x92aaf0) used for
  HTTPS/ONVIF, not in the upgrader. The report's "no RSA/… strings in the binary" is too broad; the
  conclusion (none on the upgrade path) stands and is confirmed by the `badcrc` test.
- Not verified here (unchanged from the report): privilege level of `OPSystemUpgrade`, web-upload
  authentication, plaintext of the telnet root hash, the `Script` callback registrant, and the
  MCU/`XM-IPCALM` CRC-only sub-chain. `telnetd &` (rcS line 37), `/etc/passwd` and the root auto-login
  `getty` line in `inittab` were confirmed as stated.

## References

- Firmware URL: https://ftp.asm.cz/XtendLan/NVR-801J/firmware/FW-NVR-801J__V4.02.R11.20150429.zip
- Firmware ID: B16-11 (analysis: `analysis_batch_16/runs/B16-11/report.md`; earlier emulation run: `emulation_evidence/README_run.md`)
- Static-analysis work sheet: `analysis_batch_16/runs/B16-11/report.md` (original report)
