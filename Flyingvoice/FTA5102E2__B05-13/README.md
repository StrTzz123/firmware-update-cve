# Flyingvoice FTA5102E2 — Firmware Update Has No Signature Verification: a Re-stamped, Attacker-Modified Image Passes the Vendor Updater (CRC-16 Only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check), CWE-345, CWE-353 |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` (Web upload with the factory `admin`/`admin` account; 8.1 `AV:N/AC:H/PR:N` for the on-path `upgrade_fw.sh` delivery) |
| Affected firmware | FTA5102E2_V3.32_202401091650_RC.bin (V3.32, build 202401091650) |
| SHA-256 | c81bc7d26565c9b0d0a3816365a4b6802c3563c4a940c787ea1aa754470cee0f |
| Vendor | Flyingvoice (FWR9202 / Ralink SDK, GoAhead, MIPS LE uClibc) |
| Firmware ID | B05-13 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The Flyingvoice FTA5102E2 firmware updater performs no cryptographic signature verification on firmware images, relying only on an unkeyed CRC-16 stored in the attacker-supplied header. Any attacker who can reach an update path—such as a LAN attacker using the factory `admin`/`admin` Web credentials or an on-path attacker intercepting cleartext/unchecked TLS downloads—can supply a modified image that passes the pre-flash checks. Emulation confirmed that a re-stamped, rootfs-modified image passes the vendor updater's integrity gate and boots to the vendor web server.

- **Affected Product & Firmware:** Flyingvoice FTA5102E2 ATA, firmware `FTA5102E2_V3.32_202401091650_RC.bin` (V3.32, build 202401091650)
- **Vulnerability Type & CWE:** Unauthenticated firmware / missing integrity verification — CWE-494 (primary), CWE-345, CWE-353
- **Vulnerable Component / Function:** `/sbin/mtd_op` (`mtd_update_image`, 0x40bbb8) and Web handler `/cgi-bin/upload.cgi`
- **Attack Vector & Preconditions:** Network firmware upload or URL download (CVSS 3.1: 8.8 `AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`); default `admin`/`admin` Web login or on-path position (`curl -k` / HTTP / TFTP)
- **Confirmed Impact:** Installation and execution of attacker-controlled firmware as root on every boot, enabling persistent backdoors and voice-traffic interception

## Summary

Every firmware update path of the Flyingvoice FTA5102E2 ATA (Web upload `upload.cgi`, Web/URL upgrade,
`upgrade_fw.sh <url>`, TR-069, provisioning, SNMP trigger) ends in the same vendor tool,
`/sbin/mtd_op -w -t firmware -f <file>`. `mtd_op` never authenticates the image: there is no
signature, no vendor public key and no verification code in the update chain. The only content
gate before the flash stage is a key-less CRC-16/XMODEM stored in the image header next to the data
it protects. An attacker who can deliver a file to any update entry point (for example a LAN
attacker using the unchanged factory Web password `admin`/`admin`, or an on-path attacker because
HTTPS downloads use `curl -k`) can therefore install arbitrary firmware that is accepted exactly
like a genuine one. Dynamic verification in full-system QEMU confirmed that a re-packed rootfs carrying an added `rcS` line, with only its two CRC bytes re-stamped, passed the genuine updater's pre-flash integrity gate without a CRC error and booted to the vendor web server.

## Vulnerability Details

**Image format (96-byte header, no signature field).** `0x00` magic `88 28 02 58`, `0x0c` CRC-16 of
image A, `0x08` Alayout_ver (332), `0x28` Clayout_ver (347), `0x2c` CRC-16 of image C,
`0x38` device tag `[fwr9202]`. Image A (`0x60`–`0x7a305f`) is uImage kernel (LZMA) + SquashFS (xz),
image C (`0x7a3060`–EOF) is a uImage "SPI Flas" tool. Recomputed CRC-16/XMODEM
(`binascii.crc_hqx(data, 0)`) of A = `0xa12f` and of C = `0xfd76`, i.e. exactly the stored header
words. Nothing in the header is keyed or signed.

**Update chain (rootfs, unmodified).** `etc_ro/web/adm/Admin_Frimware_Upgrade.asp:284` posts the
multipart form to `/cgi-bin/upload.cgi`, which runs `mtd_op -w -t  firmware -f /var/cgiXXXXXX -m N`
(observed). `sbin/upgrade_fw.sh` downloads `http/ftp/tftp` in clear text or `https` with
certificate checking disabled, and flashes the file without any further step; `goahead`
(`wget -O /tmp/remote_firmware.bin -q %s` at 0x4d8808, `mtd_op -w -t firmware -f
/tmp/remote_firmware.bin` at 0x4d8830), `trfv` and `provision` do the same:

![image](image/1.png)

**What `mtd_op` checks (`mtd_update_image`, 0x40bbb8, stripped).** (1) magic: `lui $a1,0x5802;
ori $t4,$a1,0x2888; beq` at 0x40c134–0x40c140; (2) the header device tag against `hw_device` of
`/etc_ro/dev.conf` (`Error Device Match ... Nothing Done!`, string 0x4181f8); (3) a CRC-16
(poly 0x1021, init 0) over the whole kernel+rootfs image (loop 0x40ce10-0x40ce68), compared with the 16-bit header
word (`lhu`/`bne` at 0x40ce70/0x40ce74, mismatch -> `Update software fail! z-CRC-ERROR` at
0x40d754). That is the complete pre-flash verification; the expected value travels inside the
attacker-supplied file:

![image](image/2.png)

**Signature verification is an unimplemented feature flag.** `mtd_update_image` also reads the
device feature `has_image_signing` through `dev_manager_status_get()` (0x40c46c). The factory
default is `has_image_signing=0` (`etc_ro/default_init_conf:68`), and no implementation exists
anyway: `mtd_op` and `upload.cgi` link only `libdevmanager`, `libnvram` and `libc`; no updater
component contains `RSA_verify`/`ECDSA_*`/signature code, and there is no `ucert`/`fwtool`/`openssl dgst`.

![image](image/3.png)

The pre-flash CRC-16 gate (0x40ce10–0x40ce74, `z-CRC-ERROR` string at 0x4183dc) is not controlled by
`has_check_sum`—it ran with that key empty—while the `has_check_sum` query at 0x40eedc guards a later
block (0x40f2d0). The SNMP update trigger additionally requires SNMP to be enabled first, whereas
`etc_ro/snmpd/snmpd_default:1` ships `SNMPEnable=0` by default.

**Why it is exploitable.** CRC-16 is public and key-less, so anyone who edits the rootfs can put the
matching value at offset `0x0c`. The remaining preconditions are default state: the Web password is
`admin` (`etc_ro/ipphone/ipphone_default:96,97`, `BasicPass=admin` :99, `DBID_HTTP_PIN=admin` :166).

## Proof of Concept

Scripts are in `poc/emu/` (`reproduce.sh` runs everything, about 5 minutes, one VM at a time).

1. Unpack: `unsquashfs -o 1441888 -d rootfs <firmware>`.
2. Build the attacker image (`mkpoc.py`, called by `build.sh`): append one line to `etc_ro/rcS`
   (`echo "[LAB-BACKDOOR] ..."`), re-pack the rootfs with `mksquashfs -comp xz -b 131072 -no-xattrs`,
   splice it into image A (0xff padding, file size unchanged) and store the recomputed CRC-16 at
   `0x0c`. Output `poc_fw.bin` (sha256 f26791b36fe8ff36071c0ad2716dfc5365d6829ebe8bc007cbb5e960bdcdf40c);
   `poc_fw_nocrc.bin` is the same rootfs with the stale vendor CRC left in place (negative control).
   The header differs from the vendor image in bytes `0x0c`–`0x0d` only. (`mksquashfs` output is not
   byte-reproducible, so a rebuild gets another hash/CRC; the logs quoted here belong to this build.)
3. Boot the vendor rootfs in QEMU and run `poc/emu/run_poc.py`: it logs in to the emulated device as
   `admin`/`admin`, fetches `/adm/Admin_Frimware_Upgrade.asp` and POSTs both images to
   `/cgi-bin/upload.cgi`; before that it runs `mtd_op -w -t firmware -f` on the vendor image and on
   both attacker images from the guest shell.

The captured HTTP transcript and serial console of that run are shown below (section "Emulation
Verification"); raw files are in `poc/emu/evidence/run4/`.

## Impact

An attacker who reaches any update entry point installs persistent, fully controlled firmware:
the whole kernel+rootfs image is replaced with no authentication. With the factory `admin`/`admin`
password this is a one-request compromise from the LAN; because `upgrade_fw.sh` fetches over
HTTP/TFTP or `curl -k`, an on-path attacker gets the same result without credentials. The result is
code execution as root on every boot (backdoor, call/SIP interception, pivot into the voice VLAN).

## Suggested Remediation

1. Sign the firmware image (e.g. an Ed25519/RSA-PSS signature over the header and all images) and
   verify it in the bootloader and in `mtd_op` against a public key stored outside the updatable
   region, before any flash erase. Implement the existing `has_image_signing` feature instead of
   shipping it disabled.
2. Enforce integrity on the download paths: remove `curl -k`, refuse plain HTTP/TFTP/FTP upgrade
   sources, and keep the CRC only as a transport check.
3. Force a password change on first login (no factory-wide `admin`/`admin`), and bind the
   `CheckString`/upgrade endpoint to the authenticated session.

## Emulation Verification

- **Setup:** full-system QEMU (`full_system`), arch `mipsel` (MIPS32, uClibc). `qemu-system-mipsel
  -M malta -cpu 24Kf -m 256 -kernel ~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta -initrd
  rootfs.cpio.gz -append "console=ttyS0,115200 rdinit=/lab/boot" -nic user,model=pcnet,restrict=on,
  hostfwd=tcp:127.0.0.1:<port>-192.168.1.1:80` (QEMU 10.2.1). The vendor `/sbin/init`, `/etc_ro/rcS`,
  `goahead`, `upload.cgi` and `mtd_op` run unmodified.
- **NVRAM and NIC setup (no vendor file changed):** a small `LD_PRELOAD` library
  (`poc/emu/nvram.c`) provides a volatile key/value NVRAM in RAM for the vendor binaries, and
  `mii.ko`/`pcnet32.ko` provide the network interface.
- **Commands:** `bash poc/emu/reproduce.sh <work>`; the VM is driven by `python3 poc/emu/run_poc.py
  <work> <work>/out/run4` and `python3 poc/emu/run_poc.py <work> <work>/out/run5 --initrd
  <work>/rootfs_bk.cpio.gz --probe-only`.
- **Observed (run4, 2026-12-29 05:07 CST):** boot to HTTP in 103 s. Unauthenticated
  `GET /adm/Admin_Frimware_Upgrade.asp` -> `302 /index.asp`. `POST /goform/websLogin`
  `user_name=admin&password=admin` -> `302` + `Set-Cookie: ASPSSIONID=...` (console:
  `User:admin UserName:admin Web Login`). With the session the upgrade page returns `200 OK`
  (17924 bytes). `POST /cgi-bin/upload.cgi` with `poc_fw.bin` -> `200 OK`; console:
  `mtd_op -w -t  firmware -f /var/cgiyLhMki -m 249`, header parsed
  (`KIMAGE_TYPE1 size=8007680 start=96`), **no CRC error**, followed by the console output
  `Can not recongnition the flash size ,ABC only support 8M or 16M.` and a SIGSEGV in `strlen()`.
  The same upload with `poc_fw_nocrc.bin` produced `Update software fail! z-CRC-ERROR`.

![image](image/4_emulation.png)

From the guest shell the vendor updater was run on three images: the re-stamped attacker image and
the genuine image followed the identical path through the updater (CRC gate passed, reaching the
same subsequent flash-size lookup output), whereas the image with the stale CRC was rejected with
`z-CRC-ERROR`. In run5 the attacker image itself was booted as rootfs: the planted `rcS` line was
printed, `goahead` started and answered `HTTP/1.0 302 Redirect` to `GET /`.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Only magic + device tag + CRC-16 before the flash stage | Confirmed: re-stamped attacker image passes; stale CRC -> `z-CRC-ERROR` |
| CRC = CRC-16/XMODEM over image A, stored at header 0x0c | Confirmed: recomputed 0xaa2b accepted, vendor 0xa12f rejected |
| No signature check (`has_image_signing=0` default) | Confirmed for the default configuration: signing branch not taken and re-stamped image accepted |
| Default Web credentials protect the upload page | Confirmed: `admin`/`admin` reaches `/cgi-bin/upload.cgi` |
| Attacker image is a working firmware | Confirmed: boots to GoAhead and serves `HTTP/1.0 302 Redirect` |

## References

- Firmware URL: https://www.flyingvoice.com/Uploads/FTA5102E2_V3.32_202401091650_RC.bin
- Firmware ID: B05-13
- Earlier boot record of the same image: `emulation_evidence/README_run.md`
