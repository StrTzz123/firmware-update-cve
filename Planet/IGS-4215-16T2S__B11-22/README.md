# Planet IGS-4215-16T2S — Firmware upgrade accepts forged images: no signature check, only a fixed magic and two CRC32 values

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` — on-path replacement of an administrator-initiated HTTP/TFTP upgrade (holds on every device). If the upload endpoint is reachable without login on the device, as observed in emulation with the shipped configuration, the direct vector is 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW-IGS-4215-16T2S_v1.305b241008.zip` → `IGS-4215-16T2S_v1.305b241008.bix` (image name `3.0.5.48161`, `Realtek/RTL8380 Version 3.2.0`, built 2024-10-08) |
| SHA-256 | zip `101a0caac166c0640c00fb485df59ec64c26d7818e4b9a3ccae31a0c5324ddae`; .bix `6c4667c0b8a71555dcbe86ac6012295f308f00d1118be87261f9074c10c64cf6` |
| Vendor | Planet Technology |
| Firmware ID | B11-22 |
| Report date | 2026-12-28 |

## CVE Submission Summary
Planet IGS-4215-16T2S firmware 1.305b241008 performs no cryptographic signature verification on firmware images, relying solely on a fixed magic number and two attacker-controlled CRC32 values. A forged image with recomputed checksums passes the vendor updater checks and is handed directly to the flash writer. Dynamic execution of the unmodified vendor web stack confirmed that the live upload CGI accepts a forged image and triggers `polld`/`handler` without any session cookie or credentials.

- **Affected Product & Firmware**: Planet IGS-4215-16T2S managed switch, firmware `1.305b241008` (`.bix` image name `3.0.5.48161`, `Realtek/RTL8380 Version 3.2.0`, built 2024-10-08).
- **Vulnerability Type & CWE**: CWE-494 (Download of Code Without Integrity Check); CWE-345 (Insufficient Verification of Data Authenticity); the upload CGI also exhibited CWE-306 behaviour in emulation (requests processed without session/credentials).
- **Vulnerable Component / Function**: `sal_sys_fwImageCrc32_check` (`libsal.so.0.0` @ `0x2aae4`), reachable via `httpupload.cgi` (main @ `0x4076fc`), `polld`, `handler` (`handleUpgradeFw` @ `0x407050`), and TFTP/CLI `sal_tftp_fwImage_download` (@ `0x404cc`); writer `sal_sys_fwImage_write` (@ `0x2b304`).
- **Attack Vector & Preconditions**: Adjacent-network attacker replacing an image during an administrator-initiated cleartext HTTP/TFTP upgrade (CVSS 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`); additionally, requests with no cookie or `Authorization` header were processed by the shipped web configuration in emulation (potential CVSS 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` if unauthenticated upload is reachable on target deployments).
- **Confirmed Impact**: Forged firmware image accepted by the vendor checker and upgrade CGI and passed to the `handler -f fwupgrade` flash job, enabling installation of arbitrary root-level code on the device.

## Summary
The firmware upgrade of the Planet IGS-4215-16T2S managed switch (firmware 1.305b241008, Realtek RTL8380 SDK build) trusts an image
after exactly two tests: the 4-byte constant `0x83800000` at offset 0, and two plain CRC32 values that are stored in the image header
itself. No cryptographic signature, MAC or vendor key exists anywhere in the update chain (`httpupload.cgi`, `polld`, `handler`,
`libsal.so.0.0`); the message "Image Signature Error" is printed when only the magic differs. Anyone who can supply bytes to the
upgrade path — an on-path attacker on the management LAN while an administrator upgrades over cleartext HTTP or TFTP, or (with the
shipped web configuration, see Emulation Verification) any client that can reach TCP/80 — can flash an arbitrary image and gain
persistent root code execution on the switch. Emulation of the unmodified vendor userland confirmed that a forged image is accepted by the upload CGI and handed to the vendor firmware-upgrade job.

## Vulnerability Details
**Image container.** zip → `IGS-4215-16T2S_v1.305b241008.bix` = 64-byte big-endian header + gzip kernel `vmlinux_org.bin`
(Linux 2.6.19, MIPS32 big-endian) that carries a gzip newc CPIO initramfs at kernel+0x285000 (`/init`, BusyBox, `/etc/rc`,
`/sqfs.img`, `/modsqfs.img`). The two `.img` files are a vendor-modified big-endian SquashFS 3.1 (magic `qshs`, LZMA-alone blocks)
with `/sqfs/bin/*`, `/sqfs/lib/*` and `/sqfs/home/web/cgi-bin/*`. Header: `0x00 magic 0x83800000 | 0x04 header CRC32 |
0x08 timestamp | 0x0C image size | 0x10 load 0x80000000 | 0x14 entry 0x8026b000 | 0x18 data CRC32 | 0x20 "3.0.5.48161"`.
For the vendor image (timestamp `0x6704fa24`, image size `6664810`, file size `6664874` bytes) both stored values (`0x9bbc4a82`, `0x58b30371`) are reproduced with plain `zlib.crc32`
(poc/evidence/unpack_fw.txt).

**The only image check — `sal_sys_fwImageCrc32_check` (sqfs/lib/libsal.so.0.0 @ 0x2aae4).** `fopen(path,"r")`, `fread` 64 bytes,
then: (1) `hdr[0] == fds_sys_firmwareMagicNumber_ret()`, else return `0x2f` — and that function
(sqfs/lib/libfds.so.0.0 @ 0x5b20) is just `jr $ra; lui $v0, 0x8380`; (2) CRC32 of the 64-byte header with its CRC field zeroed
against `hdr[4]`, else `0x2e`; (3) CRC32 over the next `hdr[0xC]` (`hdr.image_size`) bytes after the 64-byte header (64 KiB chunks) against `hdr[0x18]`, else `0x2e`;
otherwise `0`. Other return codes are `0x1f0` for a NULL path and `0x1e4` for `fopen` failure; the CRC helper is `sal_util_crc32_ret` @ 0x30f50. Every input of this function comes from the image itself, so an attacker chooses all of them.

![image](image/1.png)

**Web upload path.** The vendor web server `boa` ("Hydra/0.1.8", sqfs/bin/boa) handles `POST /cgi-bin/httpupload.cgi` itself
(URL string at 0x430490 in boa, multipart metadata file `/tmp/tmp_fwimg_httpinfo` at 0x430550): it stores the multipart file part as `/tmp/tmp_vmlinux.bix`, then runs
`/sqfs/home/web/cgi-bin/httpupload.cgi` (main @ 0x4076fc, 75 imported functions with none related to authentication), which calls the check function on the staged file (0x4078f8),
truncates the file to `hdr.image_size + 64` (0x407978, cutting off trailing bytes before the data CRC32 check), checks it again (0x407990) and, only if both return 0, writes
`/tmp/http_write2filename` and runs `system("killall -q -SIGHUP polld")`. `0x2f` is shown as "Image Signature Error. Please make
sure the image is correct" (string at 0x427388), any other non-zero code as "Image CRC32 Error. Please make sure the image is correct".

After every finished attempt, `sal_sys_fwImageSaveMem_gen` (@ 0x2b204) replaces `/tmp/tmp_vmlinux.bix` with a `0x700000`-byte (7 MiB) zero placeholder (md5 `e6f9e88e…4d8e`). In the shipped `/etc/boa.conf` all `Auth` directives are commented out; HTTP Basic authentication is only an optional CLI-configured feature (`ip http login authentication <list>`, `sal_sys_htpasswd_create`). `polld` starts Boa itself (`boa -c /home/ %s &` at polld offset 0x18d38, HTTPS variant `boa -c /home/ -s %s &` at 0x18cf0) and also spawns `handler -f lockfwtimer`.

![image](image/2.png)

**Flashing.** On SIGHUP `polld` runs `handler -f fwupgrade 1> /dev/null 2> /dev/null &` (polld, file offset 0x18d7c).
`handleUpgradeFw` (sqfs/bin/handler @ 0x407050) reads the target partition and calls
`sal_sys_fwImage_write("/tmp/tmp_vmlinux.bix", part)` (after `sleep(10)` for partition 0) without looking at the image again.
The writer (libsal @ 0x2b304) selects `/dev/mtdchar6` or `/dev/mtdchar8` (`/dev/mtdchar10` or `/dev/mtdchar12` on the other
flash layout, via `sal_sys_boardFlshLayout_get` and partition index 0/1), performs file-size and free-memory checks, opens the device `O_RDWR`, issues
`MEMGETINFO` (ioctl `0x40204d01`) and `MEMERASE` (ioctl `0x80084d02`) ioctls and copies the file to the flash device with a `fread`/`write()` loop (logging "Firmware image write to flash partition %d success"); there is no read-back comparison.
The CLI and the TFTP upgrade (`sal_tftp_fwImage_download` @ 0x404cc, format string at 0x73ad8: `system` at 0x40640 runs `tftp6 -g -l %s -r %s %s ...`, then the same
CRC function at 0x406a8) end in the same writer.

![image](image/3.png)

**No signature primitive is involved.** `sal_sys_fwImageCrc32_check` calls only `fopen`/`fread`/`fclose`/`malloc`/`free`,
`fds_sys_firmwareMagicNumber_ret` and `sal_util_crc32_ret`. libsal does import OpenSSL primitives (`EVP_aes_256_cbc`,
`EVP_BytesToKey`, `EVP_sha1`, `MD5_*`) and exports `sal_util_rsa_decrypt` @0x3209c / `sal_util_rsaModulus_get` @0x31f6c, but it
has no verify primitive (no `EVP_Verify*`, `RSA_verify`, `X509*`), and neither the checker nor `handler` nor `httpupload.cgi`
calls the RSA helpers.

## Proof of Concept
`poc/forge_fw.py <vendor.bix> <outdir>` (Python standard library only) adds the line `echo "B11-22 FORGED FIRMWARE" > /etc/forged_marker`
to `/etc/rc` inside the initramfs, re-compresses kernel and initramfs exactly like the vendor layout, and rewrites the three
header values with `zlib.crc32` — no key or secret is needed (poc/evidence/forge_fw.txt):

| file | change | magic / CRCs | expected reply of the device |
|---|---|---|---|
| `evil_badcrc.bix` | payload modified | CRC fields left at the vendor values | "Image CRC32 Error" |
| `evil_badmagic.bix` | vendor payload | magic `0x83800001`, CRCs consistent | "Image Signature Error" |
| `evil.bix` | payload modified | magic + both CRC32 recomputed | accepted, like the vendor image |

Upload of a forged image, exactly what the browser does for the form in `httpupdate.html`:

```sh
python3 -I poc/unpack_fw.py FW-IGS-4215-16T2S_v1.305b241008.zip _work     # zip -> bix -> kernel -> initramfs -> rootfs
bash    poc/unpack_qshs.sh _work/x/rootfs                                   # the two vendor SquashFS 3.1 images
python3 -I poc/forge_fw.py _work/x/IGS-4215-16T2S_v1.305b241008.bix _work/tftp && cp _work/x/*.bix _work/tftp/orig.bix
curl -F "file=@_work/tftp/evil.bix" -F "Upload=Upgrade" http://<switch>/cgi-bin/httpupload.cgi    # no cookie, no login
```

In the emulation this request gets the same reply as a genuine vendor image (`502 Bad Gateway`) and the firmware's own
`polld`/`handler` start the upgrade job on the forged file; on a switch the job then erases and rewrites the firmware
partition (`sal_sys_fwImage_write`). Warning: do not send this request to a production switch, as it overwrites the device firmware.

## Impact
An attacker-supplied image is flashed as the next firmware: persistent arbitrary code execution as root on the switch, with full
control over traffic on all ports, credentials and configuration (C/I/A high). On-path this needs an administrator-initiated
upgrade (score 7.1); if the unauthenticated upload seen in emulation also holds on the device, any host that can reach the
management interface owns the switch without user interaction (9.8).

## Suggested Remediation
1. Sign firmware images (e.g. RSA/ECDSA over the header and payload) with a vendor key that is not present in the firmware, embed
   the public key in the bootloader, and verify the signature in the bootloader before the image is executed.
2. Make the running updater verify that signature before erasing a partition, and remove the "Signature" wording from the
   magic-number error.
3. Serve the web UI over HTTPS only, require an authenticated session for `httpupload.cgi`, and prefer signed downloads over
   TFTP.

## Emulation Verification
Full-system QEMU run (QEMU 10.2.1, `qemu-system-mips -M malta -cpu 24Kf -accel tcg,thread=single -m 256M -smp 1 -kernel
~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd malta.cpio.gz -append "console=ttyS0,115200 rdinit=/lab/init
rootfstype=ramfs loglevel=7 panic=1" -nic user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:<port>-192.168.1.254:80`,
full command in poc/evidence/l1_qemu.cmd). The firmware's own initramfs is
booted verbatim plus an add-on holding the firmware's expanded `/sqfs` and `/modsqfs` trees and two NIC
drivers; `/init`, `/etc/rc`, BusyBox, `boa`, `httpupload.cgi`, `polld`, `handler`, `libsal.so.0.0` and `libfds.so.0.0` are the unmodified vendor
files. Command: `python3 -I poc/emu/run_l1.py _work _work/run` (poc/emu/README.md). The emulated switch reaches the firmware's
shell about 30 s after QEMU starts; `GET /` and `GET /cgi-bin/dispatcher.cgi?cmd=0` return HTTP 200 from `Server: Hydra/0.1.8`.

The PoC then POSTs each image to the live firmware Boa + CGI through the host forward — with no cookie and no `Authorization`
header — and reads the updater's files back over the serial console:

| POST (multipart, 6.6 MB) | HTTP reply | guest state right after the request |
|---|---|---|
| `evil_badcrc.bix` | 200, body "Image CRC32 Error. Please make sure the image is correct" | no `/tmp/http_write2filename` |
| `evil_badmagic.bix` | 200, body "Image Signature Error. Please make sure the image is correct" | no `/tmp/http_write2filename` |
| `evil.bix` (forged) | 502 "The CGI was not CGI/1.1 compliant" | `/tmp/tmp_vmlinux.bix` 6657887 bytes, md5 `425c2c1e…528f` (full `425c2c1e9c52dc8a43db71a68cfa528f`) = the posted file; `/tmp/http_write2filename` = `evil.bix`; `handler -f fwupgrade` and `handler -f lockfwtimer` running (started by `polld`) |
| `orig.bix` (vendor) | 502, same 131-byte reply | same hand-over, md5 `2996ce6f…65f5` (full `2996ce6fece82e25e1992f8d5edb65f5`) = the posted file |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

An accepted image produces the 502 page because the CGI prints no status page on success; the genuine vendor image gets the
identical reply, so "502" is what an accepted upgrade looks like on this build. A second boot that started Boa with `polld`'s own
command line (`boa -c /home/`, polld file offset 0x18d38) instead of the shipped `/etc/boa.conf` gave the same results
(poc/evidence/l1_polld_boa_run.txt). Running `handler -f fwupgrade` by hand on the staged forged image exits with code 0.

| static claim | observed in the VM |
|---|---|
| magic mismatch → `0x2f` → "Image Signature Error" | exact string returned for `evil_badmagic.bix` |
| CRC mismatch → `0x2e` → "Image CRC32 Error" | exact string returned for `evil_badcrc.bix` |
| only magic + two CRC32 values are checked | forged `evil.bix` accepted exactly like `orig.bix`; staged byte-identical |
| upload CGI has no session check; `Auth` commented out in boa.conf | requests with no cookie/login processed end-to-end |

## References
- Firmware URL: https://ftp.asm.cz/Planet/IGS-4215/FW-IGS-4215-16T2S_v1.305b241008.zip
- Firmware ID: B11-22
- Evidence: `poc/evidence/` (annotated disassembly `dis_*.txt`, extraction/forge logs, and raw QEMU logs `l1_*`).
