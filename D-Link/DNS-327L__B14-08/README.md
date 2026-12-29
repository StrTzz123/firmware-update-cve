# D-Link DNS-327L — Firmware update has no signature verification: a forgeable 32-bit XOR is the only authenticity check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (on-path attacker replacing the image of an administrator-initiated upgrade over the default plain-HTTP web UI); 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated administrator) |
| Affected firmware | DNS-327L_FW_v1.10.zip → `DLINK_DNS327L.1.10b02(3.13.0319.2018)` (v1.10b02, 2018-03-19; `upload_firmware v1.02.20130409`) |
| SHA-256 | 76f57bc5bc09618fcb5fc57cc62aca0f43ea8d4bffdae6635b809468d8919845 (zip); d02c3a3ea5c0a38462e87f91d8254746f4c20287ab1d3329d62ebc1f02210d4e (inner image, 45,147,704 bytes) |
| Vendor | D-Link |
| Firmware ID | B14-08 |
| Report date | 2026-12-29 |

## Summary

The D-Link DNS-327L NAS accepts firmware images through `upload_firmware`, the tool behind the web UI
"Firmware Upgrade" page and `script/fw_upgrade`. Before erasing and rewriting the kernel, initrd and root
partitions (`/dev/mtd1..3`) the tool checks only three things taken from the image itself: a 12-byte magic
string, the product/custom/model ID bytes and **four 32-bit XOR "checksums"** that are stored in the same
unauthenticated 128-byte header. There is no key, hash or digital signature anywhere in the chain, so anyone
can modify an image and recompute the XOR words in seconds (the forgery used here differs from the official
image in exactly 2 bytes). An attacker who can supply an image — an administrator, or an unauthenticated
on-path attacker replacing the upload while the administrator upgrades over the default HTTP interface —
installs arbitrary kernel/rootfs code and, through the image's extension-file table, gets commands executed
as root already during the installation. The vendor updater was run under QEMU: the forged image passed
verification, was staged for `nandwrite` and its embedded script ran as uid 0.

## Vulnerability Details

### Update path

1. **Web UI** — `POST /cgi-bin/system_mgr.cgi` with `cmd=cgi_firmware_upload`. The dispatcher in
   `image.cfs` (`/dev/mtd3`, mounted at `/usr/local/modules`) → `cgi/system_mgr.cgi` first calls the session
   check (`bl 0x19494` at `0x18858`; not logged in → HTTP 404 `not found`) and then the handler at `0x15af8`,
   which saves the multipart field `file` as `/usr/local/upload/firmware` (`0x15b50`) and runs
   `system("upload_firmware -n firmware & >/dev/null")` (`0x15b7c`). `cmd=cgi_firmware_init_upload` (`0x160b0`)
   runs `touch /tmp/upload_fw; upload_firmware -c auto` (mounts a 47 MB tmpfs on `/usr/local/upload`).
2. **CLI** — `script/fw_upgrade <file>`: `upload_firmware -c auto; cp $1 /usr/local/upload/firmware; upload_firmware -n firmware; do_reboot`.
3. **Updater** — `/usr/local/modules/usrsbin/upload_firmware` (23,799 bytes, ELF32 ARM EABI5, stripped,
   SHA-256 `e511b526fabc2fe81b25cf337c158d4b47d9b1fa7df8f8b3a6532055c0c05ea7`) loads the whole file
   (`0x1165c`), compares the magic (`0x11760`), verifies it (`0x11e08`), writes the four segments to
   `/usr/local/upload/{uImage,uRamdisk,image.cfs,default.tar.gz}` (`0x12068–0x12104`), installs the
   extension files (`0x11a5c`) and calls `Write_NAND_Flash` (`0x125a8`): `system("flash_eraseall  /dev/mtd1")`
   … `mtd3` (`0x12604–0x1261c`) and `popen("nandwrite --markbad -p /dev/mtdN <file>&")`.

### What the image "signature" is

The 128-byte header holds four `(offset, length)` pairs, four "checksum" words at `+0x20..+0x2f`, the magic
`55 AA "DNS327L\0" 55 AA` at `+0x30`, the product/custom/model bytes `00 08 0D` at `+0x3c..+0x3e`, and the
offset of an extension table at `+0x7c`. The checksum routine at `0x11858` is a plain XOR over every 32-bit
word of a segment (`ldr ip,[r6],#4; eor r5,r5,ip` at `0x118b8–0x118bc`). The gate at `0x1201c–0x12048`
requires the four computed values to equal the four header words (otherwise `Checksum error!`, return -1);
the only other test compares the three ID bytes with constants written by the caller at `0x13744–0x13760`
(check at `0x1204c–0x12064`).

![image](image/1.png)

Re-computing the algorithm on the official image reproduces all four header words and the extension-file
word (`0x695f15f7 / 0x946c46b2 / 0x0267e000 / 0xfa633294`, ext `0x361af1e7`), which confirms the
reconstruction. Because the reference values travel in the same header as the data, they protect against
accidental corruption only: nothing binds the image to D-Link. `readelf -d` shows the updater needs only
`libshare.so`, `libmipc.so`, `libxmldbc.so`, `libgcc_s.so.1`, `libc.so.6`; no RSA/ECDSA, certificate or
public-key material exists in the update chain, and the boot-time `chk_image` (initrd `/etc/rc.sh:24`) uses
the same header word (`image len = %ld , image checksum = %lx`). There is no version comparison for the
main firmware (only the MCU firmware compares versions — debug lines 1173/1174), so old official images can be replayed.

### Install-time code execution from the image

The extension table (entries of 0x60 bytes: `dir[32]`, `name[32]`, `chmod` u16 at `0x40`, `exec` u8 at
`0x42`, `off/len/xor/next` at `0x50`; the official image carries one entry, `/tmp/uP.bin`, `exec=0`) is
processed after the checksum gate: each entry is XOR-checked, then `system("mkdir %s")` (`0x11d6c–0x11d7c`)
when the directory is missing, the file is written, `system("chmod %d %s/%s")` (`sprintf 0x11cc8`,
`system 0x11cdc`) is run and, when `exec != 0`, `system("%s/%s")` (`0x11d1c–0x11d28`) executes it **as
root, before the reboot**. `dir` and `name` are attacker-controlled strings placed in a shell command line
(a command-injection surface, CWE-78, not demonstrated here).

### Transport

`image.cfs:web/config/default_lighttpd.conf` (copied to `/etc/lighttpd/lighttpd.conf` by
`script/system_init:346`) configures `server.port = 80` with sockets `:80` and `[::]:80`. Nothing redirects
HTTP to HTTPS, and in the emulated device the login page is delivered over plain HTTP (see below), so an
on-path attacker can rewrite the multipart body of an upgrade request.

### Related weakness (not the subject of this report)

Add-on packages are "signed" by decrypting a file with a hard-coded Blowfish key: `usrlib/libapkg2.so`
contains `openssl bf-cbc -d -in "%s" -k "%s"` (`.rodata 0x1f48`) and the key `UGi1o.yn3fir6` (`0x1f6c`).

## Proof of Concept

`poc/emu/forge.py` (Python standard library only) edits the header; the forged image is then uploaded the
same way the web UI does it, or dropped in transit:

```sh
# 1. flip one byte of the rootfs segment (file offset 0x500000), checksums left stale  -> rejected
python3 -I forge.py flip 'DLINK_DNS327L.1.10b02(3.13.0319.2018)' tampered_stale.bin 0x00500000
# 2. recompute the four XOR words                                             -> accepted (2 bytes differ from the official image)
python3 -I forge.py fix tampered_stale.bin tampered_fixed.bin
# 3. optional: add an extension entry that is executed as root during installation
python3 -I forge.py addext tampered_fixed.bin tampered_fixed_ext.bin /tmp poc.sh 755 1 poc.sh
# 4. upload exactly as the web UI does (administrator session; an on-path attacker rewrites the body of a legitimate upload instead)
curl -b "sessionid=$SID" -F 'cmd=cgi_firmware_upload' -F 'file=@tampered_fixed_ext.bin' http://<nas>/cgi-bin/system_mgr.cgi
```

![image](image/2.png)

Only the offline steps and the updater itself were executed (see below); the HTTP upload was not sent to
any device. Step 4 is derived from the CGI strings and handler code cited above (`cmd`, `file`).

## Emulation Verification

Two levels were used (details and raw logs in `poc/emu/`):

* **Level 2 — qemu-arm user mode (the PoC).** The unmodified vendor `upload_firmware` and the firmware's own
  `/bin/busybox`, `/usr/bin/flash_eraseall`, `/usr/bin/nandwrite`, `/usr/bin/nanddump` run under
  `qemu-arm -L /` (10.2.1) inside a bubblewrap jail whose `/` is the initrd root (mtd2) plus the SquashFS at
  `/usr/local/modules`, as uid 0: `upload_firmware -D -n firmware` (`poc/emu/run_case.sh`, launcher
  `poc/emu/xh.c`, jail builder `poc/emu/jail_build.sh`). The jail has no `/dev/mtd*`, so the flash step can
  never write anything.
* **Level 1 — full-system QEMU (Codex record in `emulation_evidence/`).** `qemu-system-arm -M virt -cpu
  cortex-a15 -accel tcg` with the Debian `vmlinuz-6.1.0-50-armmp` kernel and an initramfs that ends in the
  firmware's own `/sbin/init`, `/etc/rc.sh` and `system_init`. The vendor `emu_boot_probe.py` harness cannot
  boot this image (`MicroVM boot failed: Guest command timed out`), and the vendor kernel (Marvell Armada-370
  board) produces no serial output on `virt`.

Observed results (vendor debug log, `-D`):

| Case (`/usr/local/upload/firmware`) | Vendor `upload_firmware` output | Result |
|---|---|---|
| official image | `CH checksum 3 = 267E000` = `calculate checksum_3`, `OK: id the the same`, 4× `write … ok!` | accepted (baseline) |
| `tampered_stale.bin` — one rootfs byte flipped, header unchanged | `CH checksum 3 = 267E000` vs `calculate checksum_3 = 267E0FF`, `error3`, `Checksum error!` | rejected |
| `tampered_fixed.bin` — same byte, XOR words recomputed | `CH checksum 3 = 267E0FF` = `calculate checksum_3 = 267E0FF`, `OK: id the the same`, `write image.cfs ok!`; then `flash_eraseall /dev/mtd1..3`, `nandwrite --markbad -p /dev/mtd3 /usr/local/upload/image.cfs` | **accepted** |
| `tampered_fixed_ext.bin` — as above plus entry `/tmp/poc.sh`, `exec=1` | `create /tmp/poc.sh`, `chmod 755 /tmp/poc.sh`, `execute /tmp/poc.sh`; payload wrote `poc: uid=0(root) … argv0=/tmp/poc.sh` | **accepted + root code execution** |

![image](image/3_emulation.png)

The file the updater staged for `/dev/mtd3` was captured from the jail and is byte-identical to the tampered
segment (SHA-256 `58e6da61…`), i.e. the modified rootfs — not the official one (`7b298e66…`) — is what
`nandwrite` would write.

![image](image/4_emulation.png)

The full-system boot confirms the attack surface: the firmware's own init brings up lighttpd, which answers
`GET /` on TCP port 80 with the firmware's `web/pages/login.html` (HTTP 200, `Server: lighttpd/1.4.28`,
SHA-256 identical to the file in `image.cfs`). lighttpd also listens on 443 (`lighty_ssl`,
`system_init:619`), but HTTP stays enabled.

![image](image/5_emulation.png)

Scope limits, stated plainly: no NAND exists in the jail, so `flash_eraseall`/`nandwrite` failed with
`No such file or directory` and the updater's post-flash read-back loop (`nanddump`) never returned — each
accepted case was ended by the harness timeout (`bwrap exit: 124`) after all decisive lines had been
printed. The vendor loader's `__lxstat()` fails on files kept on the host's CephFS (`can not find
firmware`), so the image was copied into the tmpfs first. In this firmware `chmod`, `mv`, `uname`, `id`,
`date` are not busybox applets; they reach the guest through launcher shims, and the
`date: Exec format error` line of the payload is that harness limitation (`busybox id` worked). The exit
code of `upload_firmware` is 0 in every case, including the rejected image ("update firmware success" is
printed unconditionally; the status is carried in the libmipc values, debug line `one percentage bar => -4`).
The HTTP upload itself (login, multipart POST) was not driven in the VM; it is established statically.

## Verification notes

Re-verified against the real file (read-only) with Python standard library (`zipfile`, `struct`) and
`unsquashfs`, capstone and pyelftools: header layout and all XOR values, magic and ID bytes; the disassembly
at `0x11858`, `0x11e08`, `0x1201c–0x12064`, `0x11a5c` handler (`0x11cc8/0x11cdc`, `0x11d1c/0x11d28`,
`0x11d6c/0x11d7c`), `0x125a8` (`0x12604–0x1261c`), `main` (`0x11118`); `system_mgr.cgi` at `0x18858`,
`0x18890`, `0x15af8`, `0x15b50`, `0x15b7c`, `0x160b0`; the lighttpd configuration, `script/fw_upgrade`,
`script/update_image.sh`; the `libapkg2.so` strings. Differences from the original analysis report:

1. `system("chmod %d %s/%s")` is at `0x11cdc` (`0x11cd4` is the `sprintf`); `system("mkdir %s")` at `0x11d7c` (`0x11d74` is the `sprintf`).
2. "Web UI is HTTP only" is not exact: the default configuration binds port 80, but the running system also starts HTTPS on 443 via `lighty_ssl`. HTTP remains enabled and is not redirected, which is what matters for the on-path attacker model.
3. Segment 3 starts at `0x48b9a8` (length `0x267e800`); the SquashFS superblock is at `0x48c1a8` behind a 2048-byte prefix. The original table lists the SquashFS offset, not the header value.
4. The extension `chmod` field is printed in decimal (`chmod 755`), it is not an octal bit field.
5. `emu_boot_probe.py` cannot boot this firmware (Level 1 needs the custom initramfs; Level 2 is the PoC path). The Codex record's `sample.fw` is the ZIP archive (SHA-256 of the zip, 45,128,393 bytes), not the inner image.

## Impact

An accepted image is written to the kernel, initrd and root partitions and booted after the reboot: the
attacker gains persistent full control of the NAS (stored data, credentials, SMB/FTP/iSCSI services, a
foothold on the LAN). The extension-file mechanism additionally executes attacker-supplied commands as
root during the installation; the missing version check allows replaying old official images with known
vulnerabilities; a malformed image can brick the device. `u-boot` is not part of this image, so a
boot-loader-level check on the board could not be assessed (kernel/initrd carry only uImage CRC32 values).

## Suggested Remediation

1. Sign firmware images with an asymmetric algorithm (e.g. ECDSA P-256 / RSA-2048 over SHA-256) and verify
   the signature with a public key stored outside the updatable region before any flash write (CWE-494/347).
2. Do not execute files from the image during installation without the same verification, and pass
   `dir`/`name` to APIs (`chmod()`, `mkdir()`) instead of shell command lines (CWE-78).
3. Disable plain-HTTP access to the management interface (redirect to TLS), and reject images older than the
   installed version unless an explicit downgrade is confirmed.

## References

- Firmware URL: https://ftp.dlink.ru/pub/NAS/DNS-327L/Firmware/DNS-327L_FW_v1.10.zip
- Firmware ID: B14-08
- Static analysis: `analysis_batch_14/runs/B14-08/report.md` (verdict NO_VERIFY, issue 1)
- PoC and emulation harness: `poc/emu/` (`forge.py`, `run_case.sh`, `jail_build.sh`, `xh.c`, `poc.sh`, `logs/`)
- Full-system boot record: `emulation_evidence/` (`README_run.md`, `verification.json`, `console.log`, `probes.txt`, `netstat.txt`)
