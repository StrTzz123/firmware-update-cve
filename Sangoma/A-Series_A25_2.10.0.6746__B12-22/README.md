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

## Summary

The firmware update package that Sangoma distributes for the A25 IP phone contains, in clear text, the
RSA-2048 private key of the certificate authority `CN=Fanvil Equipment Issuing (CA)` (`ca/ca.key` inside the
`etc.tar.gz` archive of the on-device file system). The same archive also carries the matching CA certificate,
so anyone who downloads the firmware can extract a complete signing CA. The key is not a leftover: the VxWorks
runtime in the same package uses it at boot time to issue the device's own certificate (`client.pem`, the
`SslClientCert` of the web UI). An unauthenticated remote attacker who obtains the firmware can therefore mint certificates for any device
identity that chain to the vendor CA and are accepted by every relying party that trusts it. Nothing was
tested against real phones or vendor servers; extraction, forgery and the device-side use are shown below.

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

**Device-side use of the key (new in this report).** `image.z` (entry header at `0x1784DB`, LZMA1 stream at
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

## Emulation Verification

**Level 1a — IotAgentQemu live harness: not applicable.** `tools/emu/emu_boot_probe.py --rootfs <RFS_HTML volume>
--probe "GET /"` returns `outcome: UnsupportedArch` (rc=1, `arch: unknown`): the web tree has no ELF binaries.

**Level 1b — full-system QEMU boot of the vendor RTOS (`qemu-system-mips 10.2.1 -M malta -cpu 24Kf`, mipseb).**
The decoded `image.z` is loaded at physical `0x4000` with entry `0x80004000` and driven over QMP stdio
(full command in `emulation_evidence/rerun_glm/command.txt`):

```sh
qemu-system-mips -M malta -cpu 24Kf -m 32M -accel tcg,thread=single -nodefaults -S -qmp stdio \
  -device loader,file=extended.bin,addr=0x4000,force-raw=on -device loader,addr=0x80004000,cpu-num=0 \
  -bios mask.bin -device loader,file=status.be,addr=0x01ffc008,force-raw=on \
  -device loader,file=read.bin,addr=0x1900000,force-raw=on -device loader,file=nor.bin,addr=0x1000000,force-raw=on \
  -nic user,model=pcnet,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:0-10.0.2.15:80 -d in_asm,unimp,guest_errors,invalid_mem
```

`extended.bin` is a copy of the vendor image with four test-only adaptations for peripherals that Malta does
not have (Broadcom MMIO window `0xBAFE0C00..FF` → RAM, Malta PIC mask, log ring buffer 512 → 65,535 bytes,
read-only 8 MiB flash model built from the real update payload); every derived file reproduces the hashes of
the recorded run (`emulation_evidence/rerun_glm/build-check.txt`). The unmodified image cannot run: it raises a
TLB load exception at `0x8000a5f4` on the first access to `0xFF400008` and stalls in the Malta boot ROM
(`emulation_evidence/rerun_glm/unmodified/`). The firmware writes its log into an in-memory ring buffer, not to
the Malta UART, so the console text below was read from guest RAM with QMP `pmemsave`.

Observed in the 2026-12-28 19:25:02–19:26:38 CST run (VM reaped, rc=0, no QEMU process left behind):

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static claim | Observed in QEMU |
|---|---|
| `image.z` is a bootable VxWorks runtime (not inert data) | Confirmed: driver init, `BCM1190 detected.`, `Attached TCP/IP interface to bcm unit 0`, task scheduling up to `EPT initialization failed` at guest time 00:00:32 |
| Boot extracts `/romfs/etc.tar.gz` into `/sflash/etc` | Confirmed that the code path runs: trace `0x8007c0d0 → 0x800a0790` (`a0="/romfs/etc.tar.gz"`, `a1="/sflash/etc"`) → `j 0x8009f044`; the firmware prints `Unable to open /romfs/etc.tar.gz` |
| The `certManager` routine looks for `ca/*.crt` / `ca/*.key` | Partly: trace `0x8007c0d8 → 0x800a64b0`, `a0="/sflash/etc/ca"`, `a1=".crt"`, then `opendir` returns NULL and the routine exits |
| The device issues its certificate with the shipped key | **Not reached**: `certGenerate` (`0x800a66b0`) and the CA loader (`0x800a70cc`) are never executed |
| Web UI / HTTPS service to receive a PoC request | **Not reached**: `GET /` through the host-forwarded port → `curl: (28) Operation timed out … 0 bytes received` |

**Not verified in emulation.** The serial-flash chip and the TFFS of the phone are not modelled
(`Detected unsupported serial flash 0x0000`, `tffsDevCreate failed.`, `/sflash config error`), so `/romfs` and
`/sflash` never mount and the key is never loaded inside the emulator; the Broadcom Ethernet/voice peripherals
time out, so the web server never starts. The proof that the key is usable therefore comes from the offline PoC
in the previous section, and the proof of the device-side use from the firmware code in `image/2.png`.

## Verification notes

Everything below was re-checked against the read-only firmware file on the Tsinghua server during this job.

- Confirmed as stated in `analysis_batch_12/runs/B12-22/report.md`: container magic/version; `etc.tar.gz`
  raw-deflate offset `0x3B7EC`; tar size 30,720; `ca.crt`/`ca.key` SHA-256 values; key ↔ certificate modulus
  equality; CA subject, `CA:TRUE` and validity; the three `.htm.lz` entries sharing id `0x5F366BF0`.
- **Corrected:** the report says the package contains "no executable code at all". Entry `image.z`
  (2,308,828 compressed bytes at `0x178537`) is the 8,745,712-byte VxWorks 5.5.1 runtime described above
  (`VxWorks5.5.1` at image offset `0x6C79D0`, `platform: vxworks-mips32sfgnube` at `0x756A0C`).
- **Corrected:** the report's impact text assumes an attacker can issue server certificates the phone trusts
  ("MITM of provisioning/upgrade/management"). The CA is absent from `defTrustCert/`; the use found in the
  firmware is issuance of the device's own client certificate. The impact is stated accordingly.
- **Completed:** the report lists the device-side use of the key as an open point. It is now located in the
  firmware (boot init → `sub_800a0790` → `sub_800a64b0` → `certGenerate`). Not checked: which protocol
  stacks present the issued certificate, and whether `https.pem` / `sips.pem` derive from the same CA.
- **Refined:** `RFS1` file names live in the parent directory records (record type = low byte of the inode mode),
  not in the inodes. With that parsing `RFS_HTML` yields 177 files in 3 directories and all 47 `.lz` + 15 `.gz`
  resources decompress (the report left `mcast/dialPlan/config.htm.lz` undecoded). LZMA properties sit at
  entry +92 and the stream at +97 (`upgrade.htm.lz`: `0x67ABF`, the report gives `0x67ABD`).
- **Codex evidence** (`emulation_evidence/`, run 17:46–18:02 CST): all 12 derived image files were rebuilt with
  identical hashes; the final experiment was repeated in this job with the same result (console text differs
  only in timing-dependent values). Raw outputs of the repeat: `emulation_evidence/rerun_glm/`.
- Not touched: downloads, analysis directories and the firmware file itself (SHA-256 re-checked before and after).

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

## References

- Firmware URL: http://phones.dl.sangoma.com/firmware/a-series/2_10_0_6746/2_10_0_6746_A25_firmware.z
- Firmware ID: B12-22
- Static analysis: `analysis_batch_12/runs/B12-22/report.md`; emulation records: `emulation_evidence/README_run.md`, `emulation_evidence/rerun_glm/`
- Reproduction material: `poc/README.md`
