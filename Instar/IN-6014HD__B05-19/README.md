# Instar IN-6014HD — Firmware update packages are installed without any cryptographic verification

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-345, CWE-494, CWE-798 |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `IN-6014_FW_3.1.2.69_WebUI_1.22.(758)_update.zip` (firmware 3.1.2.69, WebUI 1.22(758)) |
| SHA-256 | `609683b7a09dddad5af09454b8dc9149522c84755bc78c2860d8b540e629d5c4` (inner `update.pkg`: `fddcab836febce9d2ff95062991ac2d717816b90eb144883a38399eeed8c47af`) |
| Vendor | INSTAR (IN-6014 HD, ARMv5TE "armel" userland, Faraday FA626TE toolchain) |
| Firmware ID | B05-19 |
| Report date | 2026-12-29 |

## CVE Submission Summary
Instar IN-6014HD firmware 3.1.2.69 installs uploaded firmware packages without any cryptographic signature or integrity verification. An authenticated administrator can upload a self-forged package that is extracted as root, achieving persistent arbitrary code execution and replacement of the online-update trust anchor; the full chain was confirmed dynamically with the vendor's upload handler and installer.

- **Affected Product & Firmware:** Instar IN-6014HD (`IN-6014_FW_3.1.2.69_WebUI_1.22.(758)_update.zip`, firmware 3.1.2.69, WebUI 1.22(758)); sibling model IN-5905HD (B05-18) shares the scheme.
- **Vulnerability Type & CWE:** Improper Verification of Cryptographic Signature (CWE-347); also CWE-345, CWE-494, and CWE-798. CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `upgrade.cgi` in `/mnt/mtd/ipc/ipc_server` (`verify` at `0x29cfc`, caller `0x2a650`) and installer `/mnt/mtd/ipc/upgrade` (`system` calls at `0x87b4` and `0x8804`).
- **Attack Vector & Preconditions:** Network access to the camera web interface with administrator credentials (factory default `admin`/`instar`), plus one `param.cgi` request and a multipart upload to `upgrade.cgi` carrying a 128-byte trailer with hard-coded constants `type=0x1002` and `flag=0x46567868`.
- **Confirmed Impact:** Root-level arbitrary file overwrite and code execution, persistent backdoor installation, firmware downgrade, and replacement of `cert/autoupdate.crt` and `update/config` controlling the online update channel.

## Summary
The camera's web interface installs firmware from a `.pkg` file uploaded to `upgrade.cgi` (handled by
`/mnt/mtd/ipc/ipc_server`). The only check made on that file is a 128-byte trailer that must base64-decode to
`{type, flag, vendor}` with two hard-coded constants; the "vendor" text is merely printed. No digest, MAC or
signature binds the trailer to the zip payload, and the installer (`/mnt/mtd/ipc/upgrade`) simply runs
`unzip -o <pkg> -d /` followed by `chmod -R a+x /mnt/mtd/ipc/*` as root. Anyone who can log in to the camera
with the administrator account (factory default `admin` / `instar`) can therefore install an arbitrary package:
root-level code, a replaced web UI or `ipc_server`, an older firmware version, and — because the auto-update
client's server certificate, its configuration and the updater itself are files in the same partition — a
new trust anchor for the online update channel. Dynamic verification with the vendor's upload handler and installer confirmed that a forged package receives `upgrade succeed.`, overwrites `/etc/passwd`, installs an executable backdoor as root, and replaces `cert/autoupdate.crt`.
The sibling model IN-5905HD (B05-18) ships the same scheme and is documented separately.

## Vulnerability Details
The update tree is only the application partition (`/mnt/mtd/...`, 258 zip entries / 242 files, 4,937,801 bytes):
`ipc_server` (zip-wrapped ELF, 3,839,276 bytes, unpacked to `/mnt/mtd/ipc/tmpfs/ipc_server`), the installer
`upgrade`, `allexit.sh`, `restorehd`, the web UI and the auto-update client. Addresses are virtual addresses of
`ipc_server` (ELF32 LSB ARM EABI5, stripped, entry `0xb538`, vaddr = file offset + `0x8000`, sha256 `63c916a9…`).

**1. The "signature" is two constants** — `verify(int type, unsigned char *tail128)` at `0x29cfc` (its only
caller is `0x2a650`). It base64-decodes the 64 characters at `tail128+4` (vendor decoder at `0xd164`), requires
exactly 48 decoded bytes whose first word equals the expected type (`0x1002` firmware, `0x1001` config
restore) and whose second word equals the magic `0x46567868`. The following 40 bytes go straight to
`printf("upload: verify vendor(%s) succeed.")`. Nothing in the routine looks at the zip payload. `ipc_server`
imports `EVP_sha256`, `HMAC_*`, `BN_*` and `SSL_*` (used elsewhere), but no `RSA_verify` / `EVP_Verify*` /
`X509_verify`, and the upload path calls none of them.

![image](image/1.png)

**2. The upload handler** (`upgrade.cgi`, multipart part `-setting_file`, `main` code from `0x2a1ec`) first
requires an authenticated session (`[conn+0x2a8] == 15` at `0x2a27c`, otherwise `upload: access forbidden!`).
It then opens `/mnt/mtd/ipc/tmpfs/upgrade.zip` with mode `wb+` (`0x2a8c8`–`0x2a8d0`), writes the file part
**minus its last 128 bytes** (`fwrite(body, 1, filelen - 0x80, fp)`, `0x2a5d0`–`0x2a5e0`), copies those last
128 bytes out (`memcpy(…, 0x80)` at `0x2a614`) and calls `verify` at `0x2a650`. Non-zero → `puts("upload:
verify failed!")` and HTTP 400 (a type mismatch logs `upload: verify type(%d : %d) error!` at `0x8b140`); zero → `memcpy(reply, "upgrade succeed.", 16)` (`0x2a68c`) and a worker thread
(`start routine 0x2962c`, created at `0x2aac0`).

![image](image/2.png)

**3. Nothing downstream checks anything either.** The worker (`0x2962c`) runs `cp -f /mnt/mtd/ipc/upgrade
/mnt/mtd/ipc/tmpfs/upgrade` and `system("/mnt/mtd/ipc/tmpfs/upgrade")` (`0x29674`–`0x296d0`). The installer
`upgrade` (4,888 bytes, sha256 `e8c559cf…`, imports libc/pthread functions only) stops the services and runs
`sprintf(cmd, "unzip -o %s -d %s", zip, "/")` → `system(cmd)` (`0x879c` / `0x87b4`) and
`system("chmod -R a+x /mnt/mtd/ipc/*")` (`0x8804`). There is no hash, size or signature test anywhere.

![image](image/3.png)

**4. The official trailer is public, attacker-reproducible data.** `update.pkg` (2,697,214 bytes) is a plain
zip whose EOCD sits at `0x292768`; the 128 bytes at `0x29277e` are `40 00 00 00` + `"AhAAAGh4VkZTRQAAAA…"`
(64 chars) + 50 unused bytes + `"!!INSTAR!!"`, decoding to `type=0x1002, flag=0x46567868, vendor="SE"`.
A forged trailer needs nothing but those two constants.

**5. The update channel's trust anchors are inside the replaceable tree** (static evidence; the replacement is
shown dynamically below). The same unauthenticated package carries `mnt/mtd/ipc/cert/autoupdate.crt`
(self-signed X.509, CN `updateserver-rep.instar.de`, RSA-4096, valid 2019-08-09 → 2027-10-26 — the CA the
auto-update client is configured with), `mnt/mtd/ipc/update/config` (`host_address`, and a hard-coded
`user` / `pass` pair in clear text), and the updaters themselves (`update/update_client`, `update/wget`,
both UPX/LZMA-packed ARM ELFs, unpacked sizes 104,460 and 383,560 bytes). One forged package replaces all of
them permanently.

**Related weaknesses in the same chain (not the subject of this report)**
* *No effective anti-rollback.* `check()` at `0x29dc4` compares versions only when the client-supplied
  `-filename` contains an uppercase `V` (the official name `update.pkg` has none, so the check is skipped,
  `0x29ec8`–`0x29eec`), and then only 2 of 5 components (`0x29f78`–`0x29f94`).
* *Same lack of verification elsewhere.* SD-card packages: `restorehd` (`hdVal` at `0x84f4`) only searches the
  stream for the plaintext marker `!!INSTAR!!` (`0x89f0`); the online client (TLS + per-file MD5 from the same
  server response) is described in the original analysis.

## Proof of Concept
> Run only against a camera you own. Below, the requests were sent to the emulated camera only.

```sh
python3 -I poc/make_poc_pkg.py poc_update.pkg token.forged     # zip (5 files) + 128-byte forged trailer
CAM=192.0.2.10                                                # camera address (lab: 127.0.0.1:<forwarded port>)
curl -u admin:instar "http://$CAM/param.cgi?cmd=insu&-arg=873284"              # Web UI step 1: set update.flag0
curl -u admin:instar -F '-setting_file=@poc_update.pkg;filename=poc.pkg' \
     "http://$CAM/upgrade.cgi?-filename=poc.pkg"                                # -> HTTP 200 "upgrade succeed."
```
`poc/make_poc_pkg.py` builds a stored zip with `etc/passwd` (`root:labpwn:0:0:root:/root:/bin/sh`),
`mnt/mtd/ipc/web/web.ini` (build 758, keeps the `allexit.sh` downgrade guard silent), `mnt/mtd/ipc/lab-backdoor`,
a placeholder `mnt/mtd/ipc/cert/autoupdate.crt` and a replacement `mnt/mtd/ipc/update/config`, and appends the
trailer `[u32 64][base64(type=0x1002 | flag=0x46567868 | "PWN" + zero padding)][60 x 'A']`.

## Impact
An attacker holding the camera's administrator web credentials — default `admin`/`instar` on an unconfigured
device, or credentials obtained through any other flaw — gains persistent, full control of the camera: arbitrary
files are written as root anywhere on the root file system (`/etc/passwd`, init scripts, the web UI,
`ipc_server`), attacker code is made executable in `/mnt/mtd/ipc`, the camera can be downgraded to any older
3.1.x release, and the online update channel can be re-pointed by replacing `cert/autoupdate.crt` and
`update/config` (which also exposes the hard-coded update-server credentials) — a persistent LAN foothold
for capturing the cloud/P2P accounts configured on the camera, for video/audio access and for botnet code.

## Suggested Remediation
1. Sign every update package (e.g. Ed25519/ECDSA P-256 over the SHA-256 of the payload) and reject unsigned
   ones: verify in `ipc_server` **before** replying and again in `upgrade` before any file is touched, with the
   public key stored outside the replaceable `/mnt/mtd` partition (read-only root file system, bootloader, OTP).
2. Move the auto-update trust anchor, the update client and its configuration out of the updatable tree (or
   protect them with the same signature), remove the hard-coded update-server credentials, and enforce an
   anti-rollback version taken from the signed manifest (all five components, independent of the file name).
3. Apply the same verification to the SD-card recovery path and to config restore; extract with path
   restrictions (no absolute paths or `..`), and force a password change away from `admin`/`instar`.

## Emulation Verification
* **Setup (full-system QEMU):** `qemu-system-arm 10.2.1 -M virt -cpu cortex-a15 (TCG) -m 256`, Debian armmp
  kernel 6.1.0-50, RAM-only initramfs built from the vendor `/mnt/mtd` tree plus Debian armel busybox 1.35 and
  glibc 2.36, and QEMU user networking (`restrict=on`, forwarding `127.0.0.1:<port>` to `192.168.0.158:80`).
  To start the vendor HTTP server, `HI_Media_Init` (`0x3a284`, called from `HI_Websvr_Init` at `0x599e0`) in a
  scratch copy of `ipc_server` is replaced with `mov r0,#0 ; bx lr` (8 bytes, `poc/emu/make_web_labhook.py`).
  Everything on the update path — HTTP server, multipart parsing, `check()`, `verify`, the worker thread, the
  installer `upgrade`, and `allexit.sh` — is unmodified vendor code. Environment shims link `libiconv_plug.so`
  to glibc, `/dev/infrared` to `/dev/null`, and `/dev/rs485`/`ttyS*` to PTYs, using factory-default configuration.
* **Commands** (from the report directory; full argv recorded in `emulation_evidence/agent_poc/web5/results.json`):

```sh
bash poc/emu/build.sh "<firmware.zip>" _work/emu                                  # initramfs, forged packages, stub copies
python3 -I poc/emu/run_web.py "$PWD/_work/emu" "$PWD/_work/emu/out/web5" web5     # boots, drives upgrade.cgi
python3 -I poc/emu/run_poc.py "$PWD/_work/emu" "$PWD/_work/emu/out/poc2" poc2     # component-level run
```

* **Observed HTTP results (run `web5`, 69 s; four repeat boots gave identical accept/reject results):**
  `GET /` without credentials returned `401`; the forged package posted without credentials or with a wrong
  password returned `401`; factory pairs `user`/`instar` and `guest`/`instar` also returned `401` (vendor log
  `user auth: disable.`), confirming administrator authentication is required.
  `param.cgi?cmd=insu&-arg=873284` returned `[Succeed]set ok.`; a package with the trailer flag changed by one
  bit returned `upload: verify flag(0x46567869) error!` and HTTP 400. The forged package (1086 bytes) produced
  `upload: writelen=958`, `upload: verify vendor(PWN) succeed.`, and HTTP 200 `upgrade succeed.`. The stored
  `upgrade.zip` was 958 bytes (upload minus the 128-byte trailer). The worker then executed
  `unzip -o /mnt/mtd/ipc/tmpfs/upgrade.zip -d /`, inflating `etc/passwd`, `mnt/mtd/ipc/lab-backdoor`,
  `mnt/mtd/ipc/cert/autoupdate.crt`, and `mnt/mtd/ipc/update/config`. Afterwards `/etc/passwd` contained
  `root:labpwn:0:0:root:/root:/bin/sh`, the backdoor was executable and ran with `uid 0`, and `cert/autoupdate.crt`
  and `update/config` (with `host_address = attacker.example`) had been replaced.

Guest-side result of run `web5` and of the component-level run `poc2`:

![image](image/4_emulation.png)

![image](image/5_emulation.png)

* **Component-level cross-check (run `poc2`, 26 s, no network):** `verify` was called directly through a
  24-byte entry stub placed over the CRT start-up glue of a scratch copy of `ipc_server`
  (`poc/emu/make_verify_harness.py`; `verify`, the base64 decoder, and the PLT are byte-identical to the
  original). Official trailer → `verify vendor(SE) succeed.`, exit 0; forged trailer → `verify vendor(PWN)
  succeed.`, exit 0; flag + 1 → `verify flag(0x46567869) error!`, exit 255. The unmodified installer installed
  the staged package.

* **Static vs. dynamic:**

| Static claim | Dynamic observation |
|---|---|
| `verify` accepts any trailer with type `0x1002` + magic `0x46567868` | forged trailer accepted, vendor text `PWN` echoed; magic `+1` rejected (400) |
| failure blocks the install, success replies `upgrade succeed.` | 400 for the bad flag, `upgrade succeed.` for the forged package |
| installer runs `unzip -o … -d /` and `chmod -R a+x` without checks | `/etc/passwd` replaced, `lab-backdoor` created executable and run as root |
| HTTP Basic authentication gates the handler | 401 without / with wrong credentials, and for the `user` / `guest` factory pairs |
| stored file = upload minus the 128-byte trailer | `upload: writelen=958`, `upgrade.zip` 958 bytes |
| trust anchors live in the replaceable tree | `cert/autoupdate.crt` and `update/config` replaced by the package |

## References
- Firmware URL: https://www.instar.com/instar/downloads/firmware/IN-6014_FW_3.1.2.69_WebUI_1.22.(758)_update.zip
- Firmware ID: B05-19
- Raw emulation logs: `emulation_evidence/agent_poc/` (`web5`, `poc2`); PoC and emulation scripts: `poc/`.
