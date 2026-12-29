# TRENDnet TEG-3102WS — Hard-coded TLS private key of the vendor's `*.trendnet.com` certificate shipped in the firmware

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:N` (on-path attacker, HTTPS enabled, administrator connects; 6.4 with `AV:A` if only a same-segment attacker is assumed) |
| Affected firmware | `FW_TEG-3102WS_fw_v1.00.14.zip` (TEG-3102WS / TPE-3102WS, firmware 1.00.14, release 02/2025) |
| SHA-256 | `b62b697148580fd1e729362982428156ba13d0cecd1d20f66763150dd180e154` |
| Vendor | TRENDnet (image built by Emplus/Senao: header `company=senao`) |
| Firmware ID | B14-18 |
| Report date | 2026-12-28 |

## CVE Submission Summary

TRENDnet TEG-3102WS firmware 1.00.14 ships a single hard-coded private key matching a Sectigo-issued `*.trendnet.com` certificate and uses it for the HTTPS management interface on every unit. Anyone with the public firmware can impersonate the switch's TLS identity and, as an on-path attacker, decrypt and tamper with administrator HTTPS sessions without device authentication.

- **Affected Product & Firmware:** TRENDnet TEG-3102WS (release notes also list TPE-3102WS; hardware v1.0R), firmware 1.00.14 (02/2025).
- **Vulnerability Type & CWE:** Hard-coded cryptographic key — CWE-321 (Use of Hard-coded Cryptographic Key); CVSS 3.1: 6.8 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:N`).
- **Vulnerable Component / Function:** `/etc/ssl/certs/device.key` and `device.crt` in the initramfs, selected by `/bin/uhttpd_process_change.sh` when starting `uhttpd -s 443`.
- **Attack Vector & Preconditions:** Network-adjacent or on-path attacker (e.g., ARP spoofing or rogue gateway); HTTPS management must be enabled and an administrator must connect over TLS.
- **Confirmed Impact:** Fleet-wide TLS identity compromise enabling interception of administrator credentials/session cookies and modification of management traffic; full-system QEMU and vendor OpenSSL runs confirmed `uhttpd` serves the shipped certificate and the key decrypts relayed sessions.

## Summary

The public firmware image for the TRENDnet TEG-3102WS web-smart switch contains the **private key of a TRENDnet TLS certificate**
(`/etc/ssl/certs/device.key`, matching `device.crt`, `CN=*.trendnet.com`, issued by Sectigo). Whenever the switch's HTTPS
management service is enabled, it uses exactly this key pair, so **every unit of every affected model shares one identity**.
Anyone who downloads the firmware can therefore impersonate the device's HTTPS interface; an attacker on the network path
(ARP spoofing, rogue gateway, compromised upstream router) can terminate the administrator's TLS session, read and modify
everything sent to and from the management UI (credentials, session cookies, configuration, firmware uploads) and forward it
to the real switch. No authentication on the device is required. Dynamic verification under QEMU confirmed that enabling
HTTPS launches `uhttpd` with this exact certificate and key and that possession of the firmware key suffices to terminate
and relay a TLS session.

## Vulnerability Details

**Where the key is.** `FW_TEG-3102WS_fw_v1.00.14.zip` → `TEG-3102WS_fw_v1.00.14.imag` (64-byte CreateImage header + tar) →
`image/series_vmlinux.bix` (64-byte header + LZMA) → vmlinux (Linux 3.18.24, MIPS32 BE, 23,735,820 bytes) → gzip stream at
`0x41A8E8` → newc CPIO initramfs (80,947,200 bytes, 807 entries). In that archive:

| Member | Data offset in the CPIO | Size | SHA-256 |
|---|---|---|---|
| `etc/ssl/certs/device.key` | `0xC4B048` | 1675 | `fc68ac71a034054f005a0a53d3f488dbd5f766b968c713e6792aea8140d34f52` |
| `etc/ssl/certs/device.crt` | `0xC4BBD8` | 2703 | `2c136bcb4d3e87bcdc6c6cadbea9a4f88e763b81145ee8efdb6e757742d4ee03` |

`device.key` is an unencrypted PKCS#1 RSA-2048 key (`-----BEGIN RSA PRIVATE KEY-----`). `device.crt` is a publicly trusted
certificate: subject `C=US, ST=California, O=TRENDnet, Inc., CN=*.trendnet.com`, issuer `Sectigo RSA Organization Validation
Secure Server CA`, SAN `*.trendnet.com, trendnet.com`, serial `6CADCAED9756A24265B3EEC4B65D59DC`, valid 2024-04-18 to
2025-05-19, SHA-256 fingerprint `61:7F:B9:55:75:C0:CB:0B:64:16:A6:CB:33:53:23:3E:35:A3:74:4C:49:3C:C4:18:05:20:AA:4D:BC:48:27:62`.
The file carries PKCS#12 bag attributes (`friendlyName: *.trendnet.com (04/18/2024)`), and the release notes of 1.00.14 list
"Update SSL certification" – i.e. it is a vendor-maintained management certificate, not a self-signed placeholder.

![image](image/3.png)

**How the device uses it.** `/bin/uhttpd_process_change.sh` selects this pair whenever no administrator-installed certificate
exists in the persistent config partition, and `http_secure_set Enable` starts the web server with it on port 443:

![image](image/1.png)

![image](image/2.png)

`/etc/rc:268` contains the same command (commented out); HTTPS is switched on through the CLI `ip http secure server`
(`Mercury.snos` then runs `/bin/uhttpd_process_change.sh http_secure Enable`) or the web UI *System Settings → Session*
radio button (`httpsEnable` / `httpsRadio` in `www/static/js/main.3a004a2c.chunk.js`, API `systemSettingsSessionWebPatch`).
No per-device key is ever generated for this service; the only alternative is a manually uploaded certificate.

## Proof of Concept

All scripts are in `poc/`; paths are relative to this report directory.

1. Unpack and verify the shipped key (static, read-only):
   ```sh
   python3 -I poc/unpack_fw.py FW_TEG-3102WS_fw_v1.00.14.zip --out _work/extract
   python3 -I poc/static_keycheck.py FW_TEG-3102WS_fw_v1.00.14.zip _work/extract
   ```
   Result: the modulus read from `device.key` and the modulus of `device.crt` are identical
   (`13c101e3732252781fd472fb9fa829c98950d06e053d3e5545c20561f5a2b161`).
2. Use the key as an attacker would: stand up a TLS endpoint with `device.crt`/`device.key`, answer the client's handshake
   with the genuine certificate, decrypt the request and relay it to the switch. `poc/emu_tls_run.py` does this in the
   `Mitm` class (Python `ssl` server + second TLS connection to the device) against the emulated switch – see below.

## Impact

- **Total, fleet-wide identity compromise.** All units run the same private key, so one public download compromises the HTTPS
  identity of every affected switch until the key is replaced; an attacker's endpoint is indistinguishable from the device.
- **Decryption and tampering of management sessions.** An on-path attacker captures administrator credentials and session
  cookies at login, reads configuration and backups in transit, and can alter pages/API traffic (for example feed a
  manipulated page to the administrator).
- **Phishing of the vendor domain (until 2025-05-19).** Until the certificate expired, the key also allowed impersonating
  any `*.trendnet.com` host to clients trusting Sectigo. Expiry does not mitigate the device attack: the switch still serves
  this very certificate, and administrators who accept its warning cannot detect interception.
- Same pattern in this image (not analysed further here): static SSH host keys
  `/etc/dropbear/dropbear_{rsa,dss,ecdsa,ed25519}_host_key` and a default self-signed CAPWAP pair
  (`/etc/ac/defaultWTPKey.pem`, 1024-bit RSA, with `defaultWTP.pem`).

## Suggested Remediation

1. Remove `device.crt`/`device.key` from the image; generate a unique key pair per device at first boot (or provisioning) and
   store it in the persistent configuration partition, as is already done for administrator-installed certificates.
2. Treat the shipped `*.trendnet.com` key (and the other embedded certificates) as compromised: never reuse it, ask the CA
   to revoke it, and rotate it on any server that ever used it.
3. Do not ship CA-issued certificates for the corporate domain in device firmware; use per-device certificates from a
   device PKI if a vendor-signed identity is required.

## Emulation Verification

**Full system – QEMU system emulation (primary).** Target userland: TEG-3102WS firmware 1.00.14, MIPS32r2 big-endian
(uClibc). The vendor initramfs CPIO is used **verbatim** (SHA-256 `0d9c673b…45e2e73`, device nodes kept); a small add-on
CPIO adds `/b14/init` plus `pcnet32.ko`/`mii.ko` for the emulated NIC, and the vendor `/init → /etc/rc` boots unmodified.
After `/etc/rc` started `uhttpd` on :80/:8000, the guest invoked the vendor's own HTTPS enable script
`/bin/uhttpd_process_change.sh http_secure Enable`. Command (run from this directory, QEMU 10.2.1 with Debian
`vmlinux-4.19.0-21-4kc-malta`; recorded in `emulation_evidence/tls-20261228T201832/qemu.cmd`):

```sh
qemu-system-mips -name B14-18-TEG-3102WS-tls -M malta -cpu 24Kf -m 256M -smp 1 -no-reboot -display none \
  -serial file:emulation_evidence/tls-20261228T201832/console.log -monitor stdio \
  -kernel ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd _work/emu/malta.cpio.gz \
  -append 'console=ttyS0,115200 rdinit=/b14/init rootfstype=ramfs loglevel=7 panic=0' \
  -netdev user,id=b14,restrict=on,hostfwd=tcp:127.0.0.1:57415-10.0.2.15:80,hostfwd=tcp:127.0.0.1:49039-10.0.2.15:443 \
  -device pcnet,netdev=b14
python3 -I poc/emu_tls_run.py --fw-dir _work/extract/rootfs --cpio _work/extract/init.cpio --work _work/emu \
  --out emulation_evidence/tls-<timestamp>      # boots once, runs all probes, quits the VM
```

Observed (guest, `guest_https_enable.txt`): before the command only :80/:8000 are listening; afterwards the vendor web
server runs as `uhttpd -s 443 -C /etc/ssl/certs/device.crt -K /etc/ssl/certs/device.key …` and listens on `0.0.0.0:443`:

![image](image/4_emulation.png)

Observed (host → guest): `openssl s_client -connect 127.0.0.1:49039 -servername TEG-3102WS` completes with TLS 1.2 /
ECDHE-RSA-AES256-GCM-SHA384; the served leaf certificate is **identical to the certificate stored in `device.crt`**
(DER compared, SHA-256 `617fb955…2762`, `"served_equals_firmware_cert": true`). `curl -k https://127.0.0.1:49039/`
returns `HTTP/1.1 200 OK` with the 4058-byte
`www/index.html`. The MITM proxy, loaded with nothing but the firmware's `device.crt`/`device.key`, accepts the victim's
TLS connection, logs the decrypted request **including the `Cookie: SID=…` header**, relays it to the switch over a second
TLS connection and returns the switch's page to the victim (`"mitm_body_equals_firmware_www_index": true`); the MITM
endpoint presents the same certificate (`"mitm_served_equals_firmware_cert": true`):

![image](image/5_emulation.png)

**Vendor OpenSSL under qemu-user (supporting).** The firmware's own OpenSSL (`/bin/openssl`, `OpenSSL 1.1.1-pre3-dev`) run under
`qemu-mips -L <rootfs>` (`sh poc/qemu_user_keymatch.sh _work/extract/rootfs`, output in
`emulation_evidence/tls-20261228T201832/qemu_user_vendor_openssl.txt`) reports the same fingerprint, the same modulus hash
`13c101e3…b161` for key and certificate, and `RSA key ok`.

| Static claim | Dynamic result |
|---|---|
| `device.key` is the private key of `device.crt` | modulus hashes equal (host openssl and vendor openssl under qemu-mips) |
| enabling HTTPS starts `uhttpd -s 443` with `/etc/ssl/certs/device.{crt,key}` | exact command line seen in `ps`; `0.0.0.0:443 LISTEN` |
| the HTTPS service presents the shipped `*.trendnet.com` certificate | served certificate == firmware certificate (SHA-256 compared) |
| possession of the firmware key is enough to impersonate the HTTPS identity | MITM endpoint completes handshakes with the same certificate and decrypts/relays a session |

## References

- Firmware URL: https://downloads.trendnet.com/TEG-3102WS/firmware/FW_TEG-3102WS_fw_v1.00.14.zip
- Firmware ID: B14-18
- Evidence: `emulation_evidence/tls-20261228T201832/` (console.log,
  run.log, qemu.cmd, guest_https_enable.txt, device_s_client.txt, served_cert.pem, mitm_proxy.log, summary.json,
  static_keycheck.txt, qemu_user_vendor_openssl.txt)
