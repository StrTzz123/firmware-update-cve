# AVM FRITZ!Box 7530 (FRITZ!OS 08.26) — Firmware update signature verification is real and enforced: no CVE

| Field | Value |
|---|---|
| CVE ID | None — no vulnerability found (`not_cve`) |
| CWE | None found; CWE-347 (Improper Verification of Cryptographic Signature) assessed and not present. Informational only: CWE-328 / CWE-326 (MD5 digest, RSA-1024 key) |
| CVSS 3.1 | n/a |
| Affected firmware | FRITZ.Box_7530-08.26.image (FRITZ!OS 08.26, Build 138690, `Product=Fritz_Box_HW236`) |
| SHA-256 | b5b842ddc8e66db97b32756d108f3fb92a6dc7ed8bbbbbc964a5cb11d0528038 |
| Vendor | AVM |
| Firmware ID | B01-09 |
| Report date | 2026-12-29 |

## Summary

The firmware-update chain of the FRITZ!Box 7530 was audited for a missing, bypassable or
ineffective signature check. There is none. Every update entry point (web upload, TR-069,
online update, `file://`) feeds the image into the same pipeline: `fwstream` computes an MD5
over the image and passes the bytes to `tar`, `fwupdate` hands the resulting `sigcrc=` value to
`libfwupdate.so!signature_check()`, and the RSA-1024 signature shipped in `./var/signature` is
verified against device key files stored in the read-only root file system before the install
script is ever executed. A failed check stops with error code 210 and nothing is installed.
Re-verification with the vendor's own binaries under QEMU confirms the behaviour: the genuine
image is accepted, any single flipped byte in the payload is rejected, and a test-key signed
image is accepted only if the test public key is installed as a device key file. The only
observation is the weak cryptography (MD5, RSA-1024), which is recorded as a hardening note.

## Vulnerability Details

No vulnerability was found; this section records what was checked. All addresses are virtual
addresses in the 32-bit ARM EABI5 (uClibc) binaries of `tmp/filesystem.image` (SquashFS 4.0,
xz). The image is a POSIX tar with the members `./var/content`, `info.txt`, `install` (17,142 B),
`tmp/filesystem.image` (34,033,672 B), `tmp/kernel.image`, `sblupdate`, `tzupdate`,
`urladerupdate`, `version` and `signature` (128 B).

**Update flow in `usr/bin/fwupdate` (SHA-256 `954e9889…9baf9`)** — see image 2:

1. `0x43d8 bl get_fwstream_error_and_crc` parses the result line of the pipeline
   `cat '<image>' | fwstream %d 0 0 %s 2>%s | tar xvf - ./var/unpack/signature …` (template at
   `0x696b`). A non-zero `ret` logs `get_fwstream_error_and_crc() returned ERROR %d,%d` and
   leaves through the cleanup path `0x4424`.
2. `0x3ff0 bl signature_set_crc` stores the 32-hex `sigcrc` as the digest to verify.
3. `0x48c8 bl signature_check("<unpack>/var/signature")` (and again `0x4d20` in the second
   state branch; a word-by-word sweep of `.text` finds no other call site,
   `poc/evidence/15_callsite_scan.txt`). `cmp r0,#0` / `bne <success>`: a zero return logs
   `not signed firmware not allowed` (`0x6c25`), sets `r4 = 0xd2` (210) and jumps to the
   cleanup path — the unpack directory is deleted.
4. `0x4c40 bl call_install_file` (the only call site) is reachable only after a successful
   check. Its first argument is hard-coded to 0 at `0x4c14` (`mov r0,#0`), so the downgrade
   modes of the install script are not selectable through this path.

**The verifier `lib/libfwupdate.so.0.0.0!signature_check` (`0x52d0`)** — see image 1:

* The signature file must be exactly 128 bytes: `fread` of 128 must succeed (`0x5354`) and a
  further 1-byte `fread` must return 0 (`0x5370-0x5378`); otherwise the function returns 0.
* Keys `/etc/avm_firmware_public_key%u` are tried for indices 1..9 (`0x5390-0x53cc`), then the
  fallback `/etc/plugin_global_key.pem` (`0x53e0`), which does not exist in this firmware.
  Keys 1-3 exist (mode 644/644/755, root:root in the SquashFS), key 1 signs this image.
* Helper `0x4030` reads the two hex lines of a key file, calls
  `ac_build_public_rsa_key_from_hexstrings` and `ac_check_signature(EVP_md5(), digest, 16,
  sig, 128, key)`; `ac_check_signature` (`lib/libavmcrypto.so`, `0x56d8`) is an OpenSSL 3
  `EVP_PKEY_verify` with the signature MD set to MD5 (PKCS#1 v1.5 padding).
* `signature_set_crc` (`0x522c`) only writes the 16-byte digest when `strlen(hex) == 32`
  (`0x5250`); a malformed value leaves the previous digest (zero at start) in place, so the
  later comparison fails closed.

![image](image/1.png)
![image](image/2.png)

**What exactly is signed.** `fwstream main` (`0xf54`) reads the image in 4 KiB blocks and
forwards each block to `signature_stream_write(1, buf, n)`, which feeds `MD5Update`. A
differential probe (`poc/fwstream_hash_probe.py`, vendor `fwstream` under `qemu-arm`) shows
that every tar header field (mtime, uid, gid, mode, uname, prefix), every payload byte, the
member padding and the trailing zero padding change `sigcrc`, while a change inside the
`./var/signature` member does not. The rule, confirmed on five images, is:

`signed digest = MD5( image with the 512-byte tar block of ./var/signature replaced by zeros )`

and `signature = (00 01 FF·91 00 || DigestInfo(MD5) || digest)^d mod n`, RSA-1024, exponent
0x10001. `sigcrc^e mod n` of the genuine image with key 1 gives exactly this digest. Image 3
shows the real server output: a single flipped byte in `./var/install`, `filesystem.image` or
`kernel.image` produces a different `sigcrc`, while `fwstream` itself still passes all
41,881,600 bytes to `tar` (`ret=0`) — the rejection is solely up to `signature_check`.

![image](image/3.png)

## Proof of Concept

There is no exploit. The scripts in `poc/` reproduce the tamper tests and the trust-anchor experiment (`poc/README.md`):

| Script | Purpose |
|---|---|
| `verify_static.py`, `disasm_annot.py` | unpack, key files, RSA check, annotated disassembly of the functions above |
| `make_tampered.py` | copies of the image with one flipped byte in `install`, `filesystem.image` or `kernel.image` |
| `fwstream_hash_probe.py`, `signed_digest.py` | which bytes influence `sigcrc`; MD5 rule vs. vendor `fwstream` |
| `sigcheck_harness.c`, `emu/run_sigcheck.sh`, `forge_test_signature.py` | unmodified `signature_check()` under `qemu-arm`; image signed with a throw-away test key (not a bypass) |

Attacker model and result: an attacker who can offer an image to the update function (web
upload, TR-069, spoofed download) can change any byte of the image, but not the vendor
signature; the check then fails. An attacker who can also write
`/etc/avm_firmware_public_key*` (i.e. already has a root shell on the running system or a
modified root file system) can install arbitrary images — that is the intended trust anchor,
not a flaw. Downgrade (`install -d` / `-f`, exit code 8 handling in `call_install_file`
`0x3024`) is not reachable because `fwupdate` passes mode 0.

## Emulation Verification

**Level 1 — full-system QEMU (evidence collected by Codex in `emulation_evidence/`,
cross-checked for this report, not re-run).** `tools/emu/emu_boot_probe.py` returns
`outcome: NoWebDaemon` for this rootfs (the web server is `ctlmgr`/`libwebsrv.so`, unknown to
the profiler). The recorded run boots the complete, unmodified vendor rootfs as initramfs
(13,369 files) with the Debian kernel `vmlinuz-6.1.0-50-armmp` on
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M`, starts the vendor `/sbin/init`
through a small wrapper and provides a synthetic URLADER environment in tmpfs; the virtio NIC
is renamed `lan` with 192.168.178.1/24 and slirp `restrict=on` forwards 80/443 to 127.0.0.1.
Observed: the vendor supervisor reports `ctlmgr.service notified: ready`, `netstat` shows
`548/ctlmgr` on `:::80` and `:::443`, and `curl http://127.0.0.1:56675/` (Host `fritz.box`)
returns `HTTP/1.1 200 OK` with the 8,197-byte FRITZ!Box 7530 login page
(`PRODUKT_NAME:"FRITZ!Box 7530"`, `login.init(data)`; these strings exist in
`usr/www/avm/login.lua` of the rootfs). The HTTPS probe got a 200 with TLS 1.3 but ended with
`curl: (56) … unexpected eof while reading`. No vendor binary was modified and no stand-in
HTTP server was used.

![image](image/4_emulation.png)

Not exercised at this level: login, upload and the flash step (no TFFS/MTD, DSL or WLAN in
the VM; the harness kernel is not the image's own `kernel.image`).

**Level 2 — qemu-user, vendor verifier (run for this report).** `poc/sigcheck_harness.c`
(3.6 KB, built with `clang --target=armv7-linux-gnueabi -fuse-ld=lld -nostdlib`) is linked
against the firmware's own `libfwupdate.so` and performs exactly the two calls of
`fwupdate` at `0x3ff0` and `0x48c8`: `signature_set_crc(<sigcrc>)` then
`signature_check(<signature file>)`. It runs inside a bubblewrap jail whose `/` is the
extracted vendor rootfs mounted read-only (so the genuine key files are used):

```
bwrap --unshare-all --ro-bind <rootfs> / --dev /dev --bind <lab> /mnt -- \
      /mnt/qemu-arm -L / /mnt/sigcheck_harness <sigcrc> /mnt/<signature-file>
```

Observed (image 5): A genuine image → `signature_check = 1 [SIGNATURE VALID]`; B/C/D one
flipped byte in `install` / `filesystem.image` / `kernel.image` with the vendor signature
kept → `0 [SIGNATURE REJECTED]`; E malformed 31-char sigcrc → digest stays all zero,
rejected; F/G signature file of 127 or 129 bytes → rejected; H one flipped signature byte →
rejected; I key 1 hidden → rejected (keys 2 and 3 do not match); J image signed with a test
key → rejected by the device keys; K the same test-key signature accepted after binding the
test public key over `/etc/avm_firmware_public_key1` — the key files are the only trust anchor.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| `signature_check` requires exactly 128 bytes | F (127 B) and G (129 B) rejected |
| keys 1..9 tried, fallback absent | I: without key 1 the genuine image is rejected |
| digest must be 32 hex chars, else unchanged | E: digest stays `00…00`, rejected |
| whole image bound by the MD5 | B/C/D rejected; `fwstream` sigcrc changes per flipped byte |
| MD5 rule: signature tar block zeroed | Python MD5 equals `sigcrc` for 5 images; test-key signature accepted in K |
| `fwupdate` aborts with 210 before `call_install_file` | static only: the complete `fwupdate` process was not executed |

## Verification notes

Re-verified on the server against the firmware file (SHA-256 matches): tar member sizes,
128-byte signature, key files 1-3 (RSA-1024, `010001`) and absence of
`/etc/plugin_global_key.pem`, all quoted addresses and strings of `fwupdate`, `fwstream`,
`libfwupdate.so`, `libavmcrypto.so`, and the `install` script lines (17-26, 128-148, 190-227,
259-262). Corrections to the earlier analysis report:

1. The report states that the signature member itself is hashed and that AVM "solved the
   self-reference". Wrong: `fwstream` hashes the image with the 512-byte tar block of
   `./var/signature` zeroed (measured); the raw MD5 of the file (`490d5299…`) is not the
   signed value. The conclusion (full binding of the payload) is unchanged.
2. The message logged on the rejection path of `fwupdate` is
   `not signed firmware not allowed` (`usr/bin/fwupdate 0x6c25`), not
   `signature missing or wrong` (that string belongs to `libfwupdate.so 0x600a`). Error code
   210 and the control flow are as reported.
3. The `sigcrc` values reported for the tampered images (`d2e3bab1…`, `420a9d5a…`) cannot be
   reproduced (flipped offsets not recorded); the genuine value `540cda0f…86ee` reproduces exactly.
4. `signature_check` returns 1 for valid and 0 for rejected (the report does not state the convention).

## Impact

None found. Through the audited update function, unsigned or modified images are rejected;
the only residual is the weak signature algorithm (MD5, RSA-1024). The EVA bootloader rescue
path (not part of the root file system) was not audited.

## Suggested Remediation

1. Hardening, not a fix: move the signature to SHA-256 with RSA-2048 or stronger (or ECDSA /
   Ed25519); MD5 and RSA-1024 are below current recommendations, although a chosen-prefix
   collision is of no use to an attacker here because the digest is produced by the device.
2. Remove the dead fallback `/etc/plugin_global_key.pem` from `signature_check` to keep the
   key set explicit.
3. Keep the key files in the read-only root file system; rotate to a second key only through
   a signed image.

## References

- Firmware URL: https://download.avm.de/fritzbox/fritzbox-7530/deutschland/fritz.os/FRITZ.Box_7530-08.26.image
- Firmware ID: B01-09
- Earlier analysis: `~/FirmwareUpdateAudit/state/batch_01_reports/B01-09/report.md`, `verdict.json` (CLEAN); raw emulation logs: `emulation_evidence/`
