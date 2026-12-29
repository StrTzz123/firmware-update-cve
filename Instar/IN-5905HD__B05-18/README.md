# Instar IN-5905HD — Firmware update packages are installed without any cryptographic verification

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-345, CWE-494 |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `IN-5905_FW_3.1.2.69_WebUI_1.22.(758)_update.zip` (firmware 3.1.2.69, WebUI 1.22(758)) |
| SHA-256 | `ec1a4c3c6cde9f1904f05fc3bcd216a4bfd99338f5f1318bce7af10bd41fb944` (inner `update.pkg`: `54e9c807b48933fc3284989556a1f9cd81fffa14747b522605eb09f9e315e182`) |
| Vendor | INSTAR (IN-5905 HD, Grain Media GM8126 SoC, ARMv5TE "armel" userland) |
| Firmware ID | B05-18 |
| Report date | 2026-12-29 |

## Summary
The camera's web interface installs firmware from a `.pkg` file uploaded to `upgrade.cgi` (handled by
`/mnt/mtd/ipc/ipc_server`). The only check made on that file is a 128-byte trailer that must base64-decode to
`{type, flag, vendor}` with two hard-coded constants; the "vendor" string is merely printed. No digest, MAC or
signature binds the trailer to the zip payload, and the installer (`/mnt/mtd/ipc/upgrade`) simply runs
`unzip -o <pkg> -d /` as root. Anyone who can log in to the camera's web interface with the administrator
account (factory default `admin` / `instar`) can therefore install an arbitrary package: root-level code that
runs at every boot, a replaced web UI / `ipc_server`, or an older firmware version (there is no effective
anti-rollback). The whole chain was reproduced in full-system QEMU: a package forged from scratch was
answered with `upgrade succeed.` and its files were written to `/etc/passwd` and `/mnt/mtd/ipc/`.

## Vulnerability Details
The update tree is only the application partition (`/mnt/mtd/...`, 242 files): `ipc_server` (zip-wrapped
ELF, unpacked to `/mnt/mtd/ipc/tmpfs/ipc_server`), the installer `upgrade`, `allexit.sh`, the web UI and the
auto-update client. Addresses below are virtual addresses of `ipc_server` (ELF32 LSB ARM EABI5, stripped;
vaddr = file offset + 0x8000).

**1. The "signature" is two constants** — `verify_token(int type, unsigned char *token128)` at `0x29cfc`.
It base64-decodes 64 characters of the trailer (vendor decoder at `0xd164`) and requires exactly 48 decoded
bytes whose first word equals the expected type (`0x1002` firmware, `0x1001` config restore) and whose
second word equals the magic `0x46567868`. The following 40 bytes (vendor text) go straight to
`printf("upload: verify vendor(%s) succeed.")`. Nothing in the routine looks at the zip payload, and
`readelf --dyn-syms` shows no `RSA_verify` / `EVP_Verify*` / `X509_verify` import.

![image](image/1.png)

**2. The upload handler** (`upgrade.cgi`, multipart part `-setting_file`) writes the file part **minus its
last 128 bytes** to `/mnt/mtd/ipc/tmpfs/upgrade.zip` (`fwrite(body, 1, filelen - 0x80, fp)`, `0x2a5c4`),
copies those last 128 bytes out (`memcpy ..., 0x80` at `0x2a614`) and calls `verify_token` at `0x2a650`.
A non-zero return leads to `puts("upload: verify failed!")` and HTTP 400; zero leads to
`memcpy(reply, "upgrade succeed.", 17)`. A worker thread (`0x2962c`) then executes
`cp -f /mnt/mtd/ipc/upgrade /mnt/mtd/ipc/tmpfs/upgrade` and `system("/mnt/mtd/ipc/tmpfs/upgrade")`.

![image](image/2.png)

**3. The installer performs no check at all** — `upgrade` (`main` at `0x86a0`) opens
`/mnt/mtd/ipc/tmpfs/upgrade.zip`, runs `killall ipc_server`, `allexit.sh`, a few `rm`/`mv`, then
`sprintf(cmd, "unzip -o %s -d %s", zip, "/")` + `system(cmd)` (`0x879c`/`0x87b4`) and
`chmod -R a+x /mnt/mtd/ipc/*`. Its only imports are libc functions; there is no hash, crypto or verify call.

![image](image/3.png)

**4. The official trailer is public, attacker-reproducible data.** `update.pkg` (2,697,216 bytes) is a plain
zip whose EOCD sits at `0x29276a`; the 128 bytes at `0x292780` are
`40 00 00 00` + `"AhAAAGh4VkZTRQAAAA…"` (64 chars) + 60 unused bytes ending in `!!INSTAR!!`, decoding to
`type=0x1002, flag=0x46567868, vendor="SE"`. A forged trailer needs nothing but those two constants.

**Related weaknesses in the same chain (static evidence, not the subject of this report)**
* *No effective anti-rollback.* `check()` at `0x29dc4` compares a version only when the client-supplied
  `-filename` contains an uppercase `V` (the official name has none) and then only 2 of 5 components
  (`0x29f78`–`0x29f94`). The `allexit.sh` guard stops only packages with WebUI build < 745 that also contain
  `conf.new/*`; `param.cgi?cmd=insu&-arg=873286` creates `tmpfs/.allowDg` and disables it.
* *Other entry points with the same lack of verification.* SD-card `restore.pkg` (plaintext `!!INSTAR!!`
  marker only, same `unzip -o … -d /`), config restore of a `.bin` (`tar -xvzf %s -C /`, `0x2ab34`), and the
  UPX-packed auto-update client whose server certificate and credentials live on the same writable partition.

## Proof of Concept
> Run only against a camera you own. Below, the requests were sent to the emulated camera only.

```sh
python3 -I poc/make_poc_pkg.py poc_update.pkg token.forged      # zip (3 files) + 128-byte forged trailer
CAM=192.0.2.10                                                 # camera address (lab: 127.0.0.1:<forwarded port>)
curl -u admin:instar "http://$CAM/param.cgi?cmd=insu&-arg=873284"                 # Web UI step 1: set update.flag0
curl -u admin:instar -F '-setting_file=@poc_update.pkg;filename=poc.pkg' \
     "http://$CAM/upgrade.cgi?-filename=poc.pkg"                                  # -> HTTP 200 "upgrade succeed."
```
`poc/make_poc_pkg.py` builds a stored zip with `etc/passwd` (`root:labpwn:0:0:root:/root:/bin/sh`),
`mnt/mtd/ipc/web/web.ini` (build 758, keeps the downgrade guard silent) and `mnt/mtd/ipc/lab-backdoor`,
and appends the trailer `[u32 64][base64(type=0x1002 | flag=0x46567868 | "PWN" + zero padding)][60 x 'A']`.
The handler logs `upload: verify vendor(PWN) succeed.` and answers `upgrade succeed.`; the installer
overwrites `/etc/passwd` and installs the executable backdoor (see the next section).

## Emulation Verification
* **Level: full-system QEMU.** `qemu-system-arm 10.2.1 -M virt -cpu cortex-a15 (TCG) -m 256`, Debian armmp
  kernel 6.1.0-50, RAM-only initramfs made of the vendor `/mnt/mtd` tree plus Debian armel busybox 1.35 and
  glibc 2.36 (the package contains no base system), QEMU user networking with `restrict=on` and one forward
  `127.0.0.1:48257 -> 192.168.0.158:80`. The earlier stock attempt with the unmodified binaries
  (`emulation_evidence/README_run.md`: `emu_boot_probe.py` answers `UnsupportedArch`; 9 manual boots) reached
  user space, but the vendor web server never listened because the camera media SDK cannot initialise without
  the SoC drivers (`HI_Media_SDKInit: HI_SDK_Init() error!` → `workthread: websvr start failed!`, 28 times;
  `curl: (56)`).
* **Lab hook used to get the vendor HTTP server up (the only vendor-code change):** in a scratch copy of
  `ipc_server`, `HI_Media_Init` (`0x3a284`) is replaced by `mov r0,#0 ; bx lr` (8 bytes,
  `poc/emu/make_web_labhook.py`). Everything on the update path — mongoose, multipart parsing, `check()`,
  `verify_token`, the worker thread, the installer, `allexit.sh` — is the vendor's unmodified code.
  Environment shims: `libiconv_plug.so` (NEEDED but not shipped) is a link to glibc, `/dev/infrared` to
  `/dev/null`, `/dev/rs485`/`ttyS*` to a PTY; factory-default configuration (`config_default.zip`), port 80.
* **Commands** (from the report directory; full argv of every run in `emulation_evidence/agent_poc/*/results.json`):

```sh
bash poc/emu/build.sh "<firmware.zip>" _work/emu                                   # initramfs + forged packages + stub copies
python3 -I poc/emu/run_web.py "$PWD/_work/emu" "$PWD/_work/emu/out/web7" web7      # boots, drives upgrade.cgi
python3 -I poc/emu/run_poc.py "$PWD/_work/emu" "$PWD/_work/emu/out/run4" run4      # component-level run
```
* **Observed (run `web7`, 68 s):** `GET /` without credentials → `401 Unauthorized`; the forged package
  posted **without credentials and with a wrong password → 401** (the attacker needs the admin account);
  `param.cgi?cmd=insu&-arg=873284` → `[Succeed]set ok.`; a copy of the package whose trailer flag differs by
  one bit → `upload: verify flag(0x46567869) error!` / HTTP 400; the forged package → HTTP 200
  `upgrade succeed.`, vendor log `upload: verify vendor(PWN) succeed.`, then the installer's
  `unzip -o /mnt/mtd/ipc/tmpfs/upgrade.zip -d /` inflates `etc/passwd` and `mnt/mtd/ipc/lab-backdoor`, and
  the backdoor runs with uid 0. The stored `upgrade.zip` is 509 bytes for a 637-byte upload (trailer removed).
  Repeated boots behaved identically (`web4`, and a clean rebuild + rerun: `verify-web`).

![image](image/4_emulation.png)

* **Component-level cross-check (run `run4`, 27 s, no network):** `verify_token` was called directly through
  a 24-byte entry stub placed over the CRT start-up glue of scratch copies of `ipc_server`
  (`poc/emu/make_verify_harness.py`; `verify_token`, the base64 decoder and all PLT entries are byte-identical
  to the original): official trailer → `verify vendor(SE) succeed.`, exit 0; forged trailer →
  `verify vendor(PWN) succeed.`, exit 0; flag + 1 → `verify flag(0x46567869) error!`, exit 255. The
  unmodified installer (sha256 `e8c559cf…`) then installed the staged package exactly as in the HTTP run.

![image](image/5_emulation.png)

* **Static vs. dynamic:**

| Static claim | Dynamic observation |
|---|---|
| `verify_token` accepts any trailer with type `0x1002` + magic `0x46567868` | forged trailer accepted, vendor text `PWN` echoed; magic `+1` rejected (400) |
| failure blocks the install, success replies `upgrade succeed.` | 400 for the bad flag, `upgrade succeed.` for the forged package |
| installer runs `unzip -o … -d /` and `chmod -R a+x` without checks | `/etc/passwd` replaced, `lab-backdoor` created executable and run as root |
| HTTP Basic authentication gates the handler | 401 without / with wrong credentials |
| stored file = upload minus the 128-byte trailer | `upload: writelen=509`, `upgrade.zip` 509 bytes |
| not verified | real hardware, reboot at the end of the install, auto-update client (UPX), SD-card and config-restore paths |

## Verification notes
Everything was re-checked against the firmware file itself (unpacked with `poc/unpack.py`, hashes above).
All addresses, strings and constants of the original analysis were confirmed (`verify_token@0x29cfc`, magic
literal at `0x29db0`, base64 decoder `0xd164`, `check@0x29dc4` with `strchr('V')` and the 2-component
comparison, `allexit.sh` guard, installer commands, config-restore `system()` at `0x2ab48`).
Two corrections and one refinement to the original report:
1. The worker thread does **not** run `/mnt/mtd/ipc/upgrade` after copying the zip; it copies the installer
   itself and runs the RAM copy: `cp -f /mnt/mtd/ipc/upgrade /mnt/mtd/ipc/tmpfs/upgrade` then
   `system("/mnt/mtd/ipc/tmpfs/upgrade")` (`0x29674`–`0x296d0`, strings `0x8ada4`/`0x8adb0`/`0x8adc8`).
2. The file stored as `upgrade.zip` excludes the 128-byte trailer (`fwrite` length `filelen - 0x80`,
   `0x2a5c4`–`0x2a5e0`; confirmed at runtime with `writelen=509`). The original text implies the whole upload
   is stored. Neither correction changes the conclusion; the verdict `NO_VERIFY` stands.
3. (Refinement) The attacker model is sharper than in the original text: the handler is protected by HTTP Basic
   authentication (401 for anonymous and wrong-password uploads in emulation), so `PR:H` is used; the
   factory-default `admin`/`instar` pair (`config_default.zip` → `conf/config_user.ini`, `[user0]`) makes the
   precondition trivial on unconfigured cameras.

## Impact
An attacker holding the camera's admin web credentials — default `admin`/`instar` on an unconfigured device,
or credentials harvested through any other flaw — gains persistent, full control of the camera: arbitrary
files are written as root anywhere on the root file system (`/etc/passwd`, init scripts, the web UI,
`ipc_server`), attacker code is made executable in `/mnt/mtd/ipc`, and the camera can be downgraded to any
older 3.1.x release to re-enable patched bugs. A compromised camera is a persistent foothold on the LAN
(credential capture for the cloud/P2P accounts configured on it, video/audio access, DDoS/botnet code).

## Suggested Remediation
1. Sign every update package (e.g. RSA-3072/ECDSA P-256/Ed25519 over the SHA-256 of the payload, signature
   inside a manifest) and verify it in `ipc_server` **before** replying and again in `upgrade` before any
   file is touched, with the public key stored outside the replaceable `/mnt/mtd` partition (root file
   system read-only image, bootloader or OTP). Reject unsigned packages; the constant trailer is not a
   signature.
2. Enforce an anti-rollback counter/version taken from the signed manifest (all five components), and
   remove the `.allowDg` web switch.
3. Apply the same verification to the SD-card recovery path and to config restore; extract with path
   restrictions (no absolute paths or `..`), and force a password change away from `admin`/`instar`.

## References
- Firmware URL: https://www.instar.com/instar/downloads/firmware/IN-5905_FW_3.1.2.69_WebUI_1.22.(758)_update.zip
- Firmware ID: B05-18
- Raw emulation logs: `emulation_evidence/agent_poc/{web4,web7,run4,verify-web,verify-poc}/` (this report) and
  `emulation_evidence/` (earlier unmodified-boot attempts); PoC sources: `poc/`.
