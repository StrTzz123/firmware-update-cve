# D-Link DNS-320L — Firmware update has no signature verification: a forgeable 32-bit XOR and a magic string are the only checks before the image is written to NAND

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (unauthenticated on-path attacker rewriting the image of an administrator-initiated upgrade sent over the default plain-HTTP web UI); 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated administrator) |
| Affected firmware | DNS-320L_FW_v1.09b06.zip → `DLINK_DNS320L(LW).1.09b06(3.07.0111.2017)` (v1.09 b06, 2017-01-11; `upload_firmware v1.02.20130409`) |
| SHA-256 | 2e4b64890c503fe6e529e9de67c01bee245303d1fc8141d853239a42a628e86c (zip); 01f86363901b91b2d54bbc3f6212e58b27fd6c16acf3fd7cc2bffde2668ea214 (inner image, 45,086,592 bytes) |
| Vendor | D-Link |
| Firmware ID | B02-02 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The D-Link DNS-320L firmware updater authenticates images solely with a 12-byte magic string, three product-ID bytes, and four 32-bit XOR checksums stored in the attacker-supplied image header itself, allowing arbitrary unsigned firmware to be installed. An unauthenticated on-path attacker who modifies an administrator's plain-HTTP firmware upload (or an attacker who supplies an image to an administrator) gains root code execution both during the update via the image extension table and persistently in the flashed kernel and root file system. Testing with the unmodified vendor `upload_firmware` binary under full-system QEMU confirmed that a forged image passes verification, is written to the MTD partitions, and runs its appended script as root.

- **Affected Product & Firmware:** D-Link DNS-320L ShareCenter NAS, firmware v1.09 b06 (`DLINK_DNS320L(LW).1.09b06(3.07.0111.2017)`).
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check); related CWE-78 (extension-table dir/name in `system()` command lines).
- **Vulnerable Component / Function:** `upload_firmware` (`upgrade()` 0xB284, `verify_and_split()` 0xAC9C, `checksum()` 0xA47C, extension handler 0xA8A4), invoked via `system_mgr.cgi` and `script/fw_upgrade`.
- **Attack Vector & Preconditions:** Unauthenticated on-path tampering with the plain-HTTP web UI upload during an administrator-initiated upgrade (CVSS 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`), or an authenticated administrator uploading a forged image (CVSS 7.2; factory-default `admin` password is empty).
- **Confirmed Impact:** Persistent arbitrary kernel/ramdisk/rootfs installation plus immediate root (`uid=0`) command execution during the update through the extension-file table.

## Summary

The D-Link DNS-320L NAS installs firmware through `upload_firmware`, the tool behind the web UI
"Firmware Upgrade" page and `script/fw_upgrade`. Before erasing and rewriting the kernel, ramdisk and
root-file-system partitions (`/dev/mtd1..3`) the tool checks only data taken from the image itself: a
12-byte magic string, three product-ID bytes and **four 32-bit XOR values stored in the image header**.
No key, hash or signature is involved anywhere in the chain, so anyone can edit an image and recompute
the four words in seconds (the forgery used here differs from the vendor image in 33 bytes). An attacker
who can supply the image — an administrator, or an unauthenticated on-path attacker tampering with the
unencrypted HTTP upload while the administrator upgrades — installs arbitrary kernel/rootfs code, and
through the image's extension-file table gets a script executed as root already while the update runs.
The unmodified vendor updater was run in full-system QEMU: the forged image passed the check, was handed
to `nandwrite` for `/dev/mtd1..3`, passed the read-back and was also accepted through the real web UI;
its appended script ran as uid 0.

## Vulnerability Details

### Update path

* Web UI: `web/pages/system_mgr/upload.html` posts `cmd=cgi_firmware_init_upload` and then a multipart
  form (`cmd=cgi_firmware_upload`, field `file`) to `/cgi-bin/system_mgr.cgi` (lighttpd 1.4.28, port 80).
  `system_mgr.cgi` runs `system("touch /tmp/upload_fw")` / `system("upload_firmware -c auto")` (0xCE08,
  0xCE10), renames the uploaded file to `/usr/local/upload/firmware` (`cgiFormFileRename`, 0xD548) and in a
  forked child runs `system("upload_firmware -n firmware & >/dev/null")` (0xD588). A session from
  `login_mgr.cgi` is required; the factory-default `admin` password is empty (`default/shadow`).
* Local: `script/fw_upgrade` lines 7-10 (`upload_firmware -c auto; cp $1 /usr/local/upload/firmware;
  upload_firmware -n firmware; do_reboot`).
* Updater: `image.cfs:/usr/local/modules/usrsbin/upload_firmware` (sha256 b9bce8c8…ad24d26), stripped
  ARM EABI5, imports only `libc`, `libshare`, `libmipc`, `libxmldbc` — no crypto library, and none of its
  strings contains rsa/openssl/sha/md5/sign/aes/cert. Flow of `upgrade()` 0xB284: load file (0xB180, max
  0x4A00000 bytes) → classify (0x9874) → verify and split (0xAC9C) → extension files (0xA8A4) →
  `write_flash` (0x9C48) → read-back (0xA818/0xA644) → result code 4.

### What the image "verification" is

Image header (128 bytes, little-endian): four `{offset, length}` pairs at 0x00, **four checksum words at
0x20**, magic `55 AA "DNS320L" 00 55 AA` at 0x30, ID bytes `00 08 0B` at 0x3C, extension-table offset
at 0x7C.

1. **Checksum = XOR.** `checksum()` at 0xA47C folds every 32-bit word of a section with `eor r6, r6, r12`
   (0xA4E8). It is a linear function without any secret.
2. **Gate.** `verify_and_split()` computes the four values (0xADB4-0xADF0) and compares them with the words
   stored in the same header (0xAE48-0xAE9C); any difference prints `Checksum error!` and returns -1
   (0xAEC8-0xAEDC), and `upgrade()` returns before touching the flash (0xB328 → 0xB490).

![image](image/1.png)

![image](image/2.png)

3. **Staging and flashing.** After the gate the four sections are written to
   `/usr/local/upload/{uImage,uRamdisk,image.cfs,default.tar.gz}` (0xAF14-0xAFAC) and `write_flash()` runs
   `flash_eraseall /dev/mtd1|2|3` (0x9CA0-0x9CB4) and `nandwrite --markbad -p /dev/mtdN <staged file>`
   (0x9CD8, 0x9DB4, 0x9E8C).
4. **Read-back.** `nanddump -o -b -s %d -f /usr/local/upload/aaa -l %d /dev/mtdN` in 0x20000 chunks, XOR
   again, compare with the same header words (0xA644-0xA7F8). This only proves that the bytes written equal
   the bytes that passed the forgeable XOR; it adds no authenticity.

Both the check values and the data they "protect" live in the attacker-supplied file, so this is a
CWE-347/CWE-494 defect (no authenticity check at all), not a bypass of an existing signature check.
The image classifier at 0x9874 returns 1 for `"U\xaaDNS320L\0U\xaa"` at +0x30, 2 for `"320L\0mpdlink"`
at +0x32, and 3 for `"DNS-320L"` at +0x1C (rescue layout). Note also that `upload_firmware -n` exits with
status 0 and prints `update firmware success` for both accepted and rejected images (0xB874-0xB894);
the real outcome is reported only through the progress value (`-4` vs `100`) and IPC status.

### Install-time code execution from the image

Header word +0x7C points to a table of 96-byte entries `{dir[32], name[32], chmod:u16 @0x40,
execute:u8 @0x42, offset:u32 @0x50, length:u32 @0x54, xor:u32 @0x58, next:u32 @0x5C}` (0 in the vendor
image → `Have No Extension File`). The handler at 0xA8A4 checks each file with the same XOR (0xA998-0xA9BC),
creates `dir/name` with `fopen("w+b")` (0xAA9C), runs `system("chmod %d %s/%s")` (0xAB08) and, when the
`execute` byte is set, `system("dir/name")` (0xAB54) — as root, during the update, before the flash stage.

### Transport and attacker model

The web UI is served over plain HTTP (port 80, `default_lighttpd.conf`; HTTPS exists on 443 via
`lighty_ssl` but HTTP stays enabled), so the 45 MB multipart upload can be modified in transit by an
attacker on the path between the administrator's browser and the NAS; the forgery keeps the file size.
Alternatively anyone who can make the administrator install a file (download mirror, social engineering)
gets the same result, because there is no signature a user or the device could check.

### Related weakness (not the subject of this report)

Add-on packages (`apkg`) are decrypted with a hard-coded Blowfish key: `usrsbin/apkg` builds
`openssl bf-cbc -d -in "%s" -k "%s"` with `UGi1o.yn3fir6` (0x9E7C-0x9E8C). The package "signature" is not
one: `upload_apkg` only looks at it when the package flag `signed` is set (0x9AB8-0x9B1C), and
`APKG_CheckSign` (`libapkg2.so` 0x15C0) decrypts `apkg.sign` with the same key and compares strings.

## Proof of Concept

`poc/fw_image.py` implements the header (`parse`, `extract`, `forge`, `break`, `addext`). The forgery used
in the emulation renames the kernel uImage (`Linux-2.6.31.8` → `GLM-POC unsigned firmware`), keeps the uImage
CRCs valid so the image would still boot, and recomputes the four XOR words; `break` makes the same edit
without recomputing them (negative control); `addext` appends `/tmp/poc.sh` (mode 755, execute=1).

```sh
python3 poc/fw_image.py parse   'DLINK_DNS320L(LW).1.09b06(3.07.0111.2017)'
python3 poc/fw_image.py forge   'DLINK_DNS320L(LW).1.09b06(3.07.0111.2017)' forged.img
python3 poc/fw_image.py addext  forged.img ext.img /tmp poc.sh 755 1 poc/emu/payload/poc.sh
```

![image](image/3.png)

The forged image differs from the vendor image in 33 bytes: checksum word 1 at 0x20 (`38E0C398` →
`02AE8A73`) and 29 bytes of the kernel uImage header at 0x84-0xB8 (header CRC and image name); the uImage
header CRC and data CRC of the result are valid.

## Impact

An attacker-chosen image becomes the device's kernel, ramdisk and root file system: persistent full
control of the NAS and of every disk attached to it (read or alter stored data, attack other hosts on the
LAN, a backdoor that survives reboots and factory resets because the update mechanism itself stays
unsigned). In addition the extension table gives root command execution on the running system at update
time, before any reboot. The read-back step cannot detect any of this because it compares the flash
content with the attacker's own header values.

## Suggested Remediation

1. Sign the firmware image (e.g. RSA/ECDSA over a hash of the header and all sections) and verify the
   signature in `upload_firmware` against a public key stored in the device before any file is written or
   executed; treat a failure as fatal for every entry point (web, `fw_upgrade`, rescue/uP paths).
2. Replace the XOR with a cryptographic hash and drop the install-time `execute` feature of the
   extension table, or restrict it to files covered by the signature.
3. Serve the web UI over HTTPS by default and redirect HTTP, so the image cannot be modified in transit.

## Emulation Verification

Full-system QEMU (`poc/emu/run_vm.py`): `qemu-system-arm -M virt,highmem=off -cpu cortex-a15
-m 1024M -accel tcg,thread=single -kernel vmlinuz-6.1.0-50-armmp -initrd <initramfs> -netdev
user,restrict=on,…,hostfwd=tcp:127.0.0.1:46803-192.168.0.32:80 -device virtio-net-device`. The initramfs
is the vendor rootfs (ext2 ramdisk + SquashFS `/usr/local/modules` + factory defaults, armel, BusyBox 1.20.2)
plus test harness files; the vendor `/sbin/init`, `rc.sh`, `system_init`, `lighttpd`, `system_mgr.cgi`
and `upload_firmware` run unmodified. During the update runs, `/sbin/{flash_eraseall,nandwrite,nanddump}`
were logging wrappers that recorded every flash command and retained the written partition bytes for
read-back. `GET /` returned the vendor login page (`lighttpd/1.4.28`, 200, 10,890 bytes) 63 s after start.
Then, on a root console: `upload_firmware -D -n firmware` for four images
(`poc/emu/guest_cli.sh`), and the forged image through the real web UI (`cmd=login` as `admin` with the
empty default password, `cmd=cgi_firmware_init_upload`, multipart `cmd=cgi_firmware_upload`).

| Static claim | Observed in the guest (vendor binary output) |
|---|---|
| checksum = XOR of 32-bit words (0xA47C) | vendor image: `CH checksum 1 = 38E0C398` = `calculate checksum_1 = 38E0C398` (same for 2-4), `update firmware success` |
| mismatch stops before the flash (0xAEC8) | negative control: `calculate checksum_1 = 2AE8A73` ≠ `CH checksum 1 = 38E0C398` → `error1`, `Checksum error!`, progress `-4`, `/usr/local/upload` empty, 0 flash calls |
| recomputed words pass the gate | forged: `CH checksum 1 = 2AE8A73` = `calculate checksum_1 = 2AE8A73`, `OK: id the the same`, `write kernel ok!` … `upload moudle ok!` |
| flash stage is reached | `flash_eraseall /dev/mtd1`, `/dev/mtd2`, `/dev/mtd3`; `nandwrite --markbad -p /dev/mtdN /usr/local/upload/…`; partition 1 md5 `7d7a9bc5…` = md5 of section 1 of `forged.img` (vendor image: `949e5dcc…`); uImage name in it: `GLM-POC unsigned firmware` |
| read-back (0xA644) passes for forged data | 346 `nanddump` calls per accepted image, `verify firmware finish status = 3`, `one percentage bar => 100` |
| extension entry executes a file | `EX execute = 1`, `create /tmp/poc.sh`, `chmod 755 /tmp/poc.sh`, `execute /tmp/poc.sh`; the script logged `uid=0(root) gid=0(root)` |
| web upload path | `login` → 302 + `sessionid`; `cgi_firmware_init_upload` → `success`; upload of `forged.img` (73 s) → `<script>location.href='/web/system_mgr/firmware_result.html'</script>`; `upload_firmware -t` → `upload firmware value = 100`, `upload firmware verify success`; `cgi_get_firmware_verify` → `4`; partition 1 = forged kernel |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

## References

- Firmware URL: https://ftp.dlink.ru/pub/NAS/DNS-320L/Firmware/DNS-320L_FW_v1.09b06.zip
- Firmware ID: B02-02
- Vendor / product: D-Link DNS-320L ShareCenter (NAS), firmware `upload_firmware v1.02.20130409`
- Evidence and reproduction: `poc/fw_image.py`, `poc/disasm_annot.py`, `poc/emu/` (raw logs in `poc/emu/evidence/`)
