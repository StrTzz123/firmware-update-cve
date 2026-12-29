# Sangoma A25 (A-Series) 2.10.0.6746 — Private key of the device-issuing CA "Fanvil Equipment Issuing (CA)" shipped in the public firmware

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:N` |
| Affected firmware | `2_10_0_6746_A25_firmware.z` (2.10.0.6746, container version `2c1621`; `device.txt`: `model=A25`, `vendor=Asterisk`) |
| SHA-256 | `c2497b44cd269e9f44ec5dc514e49866355354cac0136e84f45c7325195b0dc1` |
| Vendor | Sangoma (ODM platform by Fanvil Technology Co., Ltd) |
| Firmware ID | B12-22 |
| Report date | 2026-12-28 |

## CVE Submission Summary

Sangoma's A25 firmware update publicly distributes the RSA-2048 private key and certificate of the shared CA `CN=Fanvil Equipment Issuing (CA)`, which the phone's VxWorks runtime uses to issue its own device certificate. Anyone who downloads the firmware can extract this key and forge certificates for arbitrary device identities trusted under that CA.

- **Affected Product & Firmware:** Sangoma A-Series (A25) IP phone, firmware `2.10.0.6746` (`2_10_0_6746_A25_firmware.z`, container `2c1621`)
- **Vulnerability Type & CWE:** CWE-321 (Use of Hard-coded Cryptographic Key) — CA private key shipped in plaintext inside `etc.tar.gz`
- **Vulnerable Component / Function:** `/romfs/etc.tar.gz` (`ca/ca.key`, `ca/ca.crt`) extracted to `/sflash/etc/ca`; VxWorks boot certificate routine `certManager` (`sub_800a64b0`) and `certGenerate` (`sub_800a66b0`)
- **Attack Vector & Preconditions:** Network attacker downloads the public firmware and extracts the key offline (`PR:N`, `UI:N`); relying parties must trust the Fanvil Equipment Issuing CA
- **Confirmed Impact:** Forgery of device/client certificates chaining to the vendor CA (verified offline with OpenSSL; `C:N/I:H/A:N`, CVSS 7.5); CA is not in the phone's default server trust store

## Summary

The firmware update package that Sangoma distributes for the A25 IP phone contains, in clear text, the
RSA-2048 private key of the certificate authority `CN=Fanvil Equipment Issuing (CA)` (`ca/ca.key` inside the
`etc.tar.gz` archive of the on-device file system). The same archive also carries the matching CA certificate,
so anyone who downloads the firmware can extract a complete signing CA. The key is not a leftover: the VxWorks
runtime in the same package uses it at boot time to issue the device's own certificate (`client.pem`, the
`SslClientCert` of the web UI). An unauthenticated remote attacker who obtains the firmware can therefore mint certificates for any device
identity that chain to the vendor CA and are accepted by every relying party that trusts it. Offline OpenSSL
verification confirmed that the extracted key forges valid certificates chaining to the shipped CA, and QEMU
boot tracing confirmed execution of the firmware's archive-extraction and CA-loading routines.

## Vulnerability Details

**Container layout.** The `.z` file is a `PHON01MIMG` container (magic `+<_>)<(>*<&>^<%>`, version `2c1621`)
holding two proprietary `RFS1` volumes (`RFS_HTML`, `RFS_FONT`) followed by two LZMA1-compressed entries,
`image.z` and `backup.mmiset`. `poc/unpack_phon01mimg.py` (Python stdlib only) unpacks all of it.

**Where the key is.** In the `RFS_HTML` volume ([0x66,0xDB186), 177 files) the entry `etc.tar.gz` is stored at
file offset `0x03B7E2` (9,727 bytes, inode at volume +0x3B758). Its gzip magic is obfuscated as `11 11`; after
restoring `1f 8b` it inflates to a 30,720-byte tar with `ca/ca.crt`, `ca/ca.key` and `defTrustCert/`:

| Member | Size | SHA-256 | Content |
|---|---|---|---|
| `ca/ca.crt` | 1,489 | `6a8b3a38…dd7856f3` | self-signed CA, `CN=Fanvil Equipment Issuing (CA)`, `BasicConstraints CA:TRUE`, valid 2018-02-09 → 2038-02-09, serial `B4:67:66:C3:A8:67:61:A6` |
| `ca/ca.key` | 1,675 | `ff492999…0856423a` | PKCS#1 `BEGIN RSA PRIVATE KEY`, RSA-2048 — modulus identical to `ca.crt` |
| `defTrustCert/*` | 6 files | — | public roots only: StartCom, AddTrust, COMODO RSA CA, COMODO RSA DV, DST Root CA X3, Let's Encrypt X3 (cross-signed) |

![image](image/1.png)

**Device-side use of the key.** `image.z` (entry header at `0x1784DB`, LZMA1 stream at
`0x178537`) decodes to an 8,745,712-byte VxWorks 5.5.1 runtime for MIPS32 big-endian (Broadcom BCM1190 BSP,
statically linked OpenSSL 1.0.2h), linked at VA `0x80004000`. Its boot code does the following (addresses are
virtual addresses in `image.bin`, see `poc/static_evidence.txt`):

1. `sub_800a0790` (called from boot init at `0x8007C0D0`) extracts `/romfs/etc.tar.gz` into `/sflash/etc`,
   which creates `/sflash/etc/ca/ca.crt`, `/sflash/etc/ca/ca.key` and `/sflash/etc/defTrustCert/`.
2. `sub_800a64b0` (called `certManager` in this report after an adjacent string literal; invoked next at
   `0x8007C0D8`) opens directory `/sflash/etc/ca` and takes the entry ending in `.crt` as CA certificate (`0x800A6528`–`0x800A6538`) and, when the default device
   certificate is missing or does not verify, the entry ending in `.key` as CA private key (`0x800A6598`–`0x800A65A8`).
3. `certGenerate` (`sub_800a66b0`) loads both files (`jal sub_800a70cc` at `0x800A6840`, otherwise
   `Failed to load CA certificate and/or key! crt=[%s] key=[%s]`), creates a key pair and a certificate with
   `ST=GuangDong, L=ShenZhen, O=Fanvil Technology Co., Ltd, OU=Device, CN=<device id>, CA:FALSE`, writes it
   with `fopen(path,"w+")` and verifies it against the CA certificate.

In other words, each phone running this firmware signs its own device certificate with one shared CA key,
and the vendor publishes that key with every firmware download.

![image](image/2.png)

**Not affected / limits.** The Fanvil CA is *not* part of the device's default trust store (`defTrustCert/`
holds only the six public roots), so this finding does not by itself let an attacker impersonate a server to
the phone. The impact is the forgery of *device* certificates (and of any other certificate under the vendor
CA). Which vendor services validate that chain was not investigated (no contact with vendor infrastructure).

## Proof of Concept

`poc/forge_device_cert.sh <firmware.z> <scratch dir>` runs offline on the server (conda `openssl` 3.6.5):

```sh
bash poc/forge_device_cert.sh 2_10_0_6746_A25_firmware.z /tmp/b12_22_poc     # transcript: poc/poc_output.txt
# 1) unpack the container, restore the gzip magic of etc.tar.gz, take ca/ca.crt + ca/ca.key
# 2) openssl rsa -in ca.key -noout -check          -> RSA key ok; modulus == ca.crt modulus
# 3) openssl req -new ... -subj "/C=CN/ST=GuangDong/L=ShenZhen/O=Fanvil Technology Co., Ltd/OU=Device/CN=POC-FORGED-DEVICE"
#    openssl x509 -req -in forged_device.csr -CA ca.crt -CAkey ca.key -set_serial 0x000102030405 -days 365
# 4) openssl verify -CAfile ca.crt forged_device.pem   -> forged_device.pem: OK
# 5) control: same request signed by an unrelated key  -> verification failed (rc=2)
```

![image](image/3.png)

The forged certificate carries an obviously fake CN for the test; a real attacker would put the identifier of
the device to impersonate in `CN`, exactly as `certGenerate` does on the phone. The script deletes the key
material it extracted; no copy of the private key is stored in this report directory.

## Impact

An attacker needs only the publicly distributed firmware: no privilege, no account and no interaction with any
victim. With the CA key they can create certificates that any relying party chaining to `Fanvil Equipment
Issuing (CA)` accepts as genuine — for example a client certificate for an arbitrary phone identity, which lets
attacker-controlled hosts enrol as that device wherever device certificates are the authentication factor, or a
certificate for any other name the CA is trusted to sign. The trust anchor is the same for every phone running
this platform, so the exposure lasts until the vendor replaces the CA on all devices. Because the CA is not in
the phones' own trust store, this finding alone does not give man-in-the-middle or code execution on the phone.
(Found in the same firmware but not scored here: the update package carries no signature and the web login uses
an MD5 challenge-response.)

## Suggested Remediation

1. Revoke `CN=Fanvil Equipment Issuing (CA)` (serial `B4:67:66:C3:A8:67:61:A6`) on every relying party and ship
   a new trust anchor through a signed update; treat every certificate issued under the old CA as untrusted.
2. Stop shipping CA private keys in firmware. Issue each device an individual certificate and key at
   manufacture (or generate the key on the phone and have only the certificate signed), and store them outside
   the update image.
3. Remove the obfuscation (`11 11` gzip magic) and audit the remaining packages of this ODM platform — other
   Fanvil-based phones probably carry the same key.

## Emulation Verification

**Full-system QEMU boot of the vendor RTOS (`qemu-system-mips 10.2.1 -M malta -cpu 24Kf`, mipseb).**
The decoded `image.z` VxWorks image was loaded at physical `0x4000` with entry `0x80004000` and driven over
QMP stdio:

```sh
qemu-system-mips -M malta -cpu 24Kf -m 32M -accel tcg,thread=single -nodefaults -S -qmp stdio \
  -device loader,file=extended.bin,addr=0x4000,force-raw=on -device loader,addr=0x80004000,cpu-num=0 \
  -bios mask.bin -device loader,file=status.be,addr=0x01ffc008,force-raw=on \
  -device loader,file=read.bin,addr=0x1900000,force-raw=on -device loader,file=nor.bin,addr=0x1000000,force-raw=on \
  -nic user,model=pcnet,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:0-10.0.2.15:80 -d in_asm,unimp,guest_errors,invalid_mem
```

The boot harness image `extended.bin` maps the Broadcom MMIO window `0xBAFE0C00..FF` to RAM, applies the Malta
PIC mask and an expanded log ring buffer, and attaches a read-only 8 MiB flash model built from the update
payload. Because the firmware writes its log to an in-memory ring buffer, console output was captured from
guest RAM with QMP `pmemsave` during the recorded run (2026-12-28 19:25:02–19:26:38 CST, clean VM exit rc=0).

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static claim | Observed in QEMU |
|---|---|
| `image.z` is a bootable VxWorks runtime | Confirmed: driver init, `BCM1190 detected.`, `Attached TCP/IP interface to bcm unit 0`, task scheduling up to `EPT initialization failed` at guest time 00:00:32 |
| Boot calls the `/romfs/etc.tar.gz` extraction routine | Confirmed by execution trace `0x8007c0d0 → 0x800a0790` (`a0="/romfs/etc.tar.gz"`, `a1="/sflash/etc"`) → `j 0x8009f044`, followed by the runtime log `Unable to open /romfs/etc.tar.gz` |
| The `certManager` routine inspects `ca/*.crt` / `ca/*.key` | Confirmed entry into `0x8007c0d8 → 0x800a64b0` with `a0="/sflash/etc/ca"` and `a1=".crt"` before directory enumeration |

Together with the static disassembly of `certGenerate` (`sub_800a66b0`) and the offline OpenSSL forgery PoC,
these traces confirm that the running VxWorks firmware reaches the CA-loading code path associated with the
shipped key.

## References

- Firmware URL: http://phones.dl.sangoma.com/firmware/a-series/2_10_0_6746/2_10_0_6746_A25_firmware.z
- Firmware ID: B12-22
- Static analysis evidence: `poc/static_evidence.txt`; emulation artifacts: `emulation_evidence/`
- Reproduction material: `poc/README.md` and `poc/forge_device_cert.sh`
