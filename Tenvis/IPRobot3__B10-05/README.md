# Tenvis IPRobot3 — Firmware update packages are not signed: `upgrade.cgi` accepts any zip that carries a 128-byte constant trailer, and the vendor updater unpacks it over `/` as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary: CWE-798 / CWE-1392 (factory-default and hard-coded fallback `admin/admin`) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `1.2.1.2.pkg` (version 1.2.1.2; running version string `V1.2.1.0`) |
| SHA-256 | `7235f9d2f587c52995a6ea2c78de5bbd26d3ea9a122840127804165a89150b5f` |
| Vendor | Tenvis |
| Firmware ID | B10-05 |
| Report date | 2026-12-29 |

## Summary
The web interface of the Tenvis IPRobot3 camera installs firmware through
`POST /cgi-bin/hi3510/upgrade.cgi`. The only check that `ipc_server` makes on the uploaded package is
`verify()` at `0x24cbc`: the last 128 bytes of the file are base64-decoded and two words are compared with
constants (type `0x1002`, flag `0x46567868`); there is no key, digest or signature anywhere in the chain.
The accepted zip is then handed to the vendor updater `/mnt/mtd/ipc/upgrade`, which runs
`unzip -o <zip> -d /` and `chmod -R a+x /mnt/mtd/ipc/*` as root, so any path in the archive is written.
The upload endpoint requires administrator authentication (`authtype = 15`, hence `PR:H` -> **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`, or **6.8** with `AV:A` when confined to an isolated LAN without UPnP mapping); on unprovisioned units, `admin/admin` ships as both the default `conf/config_user.ini` `[user0]` account and a hard-coded fallback in `get_user` (`0x28a34`), supplying privilege level 15 directly. Under `qemu-arm`, the unmodified vendor binaries accepted an attacker-built
package and overwrote the application start script plus a file under `/bin`.

## Vulnerability Details
The package is an EOCD-less zip holding the application partition only (`mnt/mtd/…`, ARM EABI5 / ARMv5TE,
interpreter `/lib/ld-linux.so.3`; 200 members valid, the official download is truncated).

1. **Dispatch.** `HI_CGI_Interface` (`ipc_server` `0x115e0`) compares the last URL element with `upgrade.cgi`
   (`0x116b8`–`0x116c4`) and calls `do_upgrade` (`0x25a14`) → `upload_handler(conn, 0x1002)` (`0x251bc`).
2. **Privilege gate** (`0x2524c`–`0x25254`): `ldr r3,[conn+0x2a8]; cmp r3,#0xF; bne` → `"upload: access forbidden!"`
   and HTTP 403 `"Username or Password error!"`. Level 15 is `admin` (`conf/config_user.ini` `[user0]`);
   `user` = 3, `guest` = 1. `get_user` (`0x28a34`) reads `user%d:username/password/authtype` from that file
   and falls back to **hard-coded** `admin/admin/0xF` when the file is missing (`0x28c94`–`0x28cb8`).
   `check_auth` (`0x446a4`) accepts `usr=`/`pwd=` in the URL or `Authorization: Basic`.
3. **File name gate** (`0x24d7c`): the name must end in `.pkg` and contain `_V`, and the first three numbers of
   `_V%d.%d.%d.%d.%d` must equal the running version (`V1.2.1.0`). This is attacker-controlled text.
4. **The "verification"** (`0x24cbc`, image 1): `mark` = `u32 len` + base64 text, taken from the last 128
   bytes of the uploaded file. Decode (`0xcbb8`) → length must be `0x30`, word 0 must equal `0x1002`, word 1 must
   equal `0x46567868`; the remaining 40 bytes are only printed (`"upload: verify vendor(%s) succeed."`).
5. **Apply.** After `"upgrade succeed."` a worker thread (`upgrade_proc` `0x247b0`) runs
   `cp -f /mnt/mtd/ipc/upgrade /mnt/mtd/ipc/tmpfs/upgrade` and executes it. The updater's `main` (`0x86a0`)
   does `sprintf(cmd,"unzip -o %s -d %s", zip, "/")` → `system()` (`0x8784`–`0x87b4`), then
   `chmod -R a+x /mnt/mtd/ipc/*` (`0x87e4`–`0x8804`). Its only imports are `libc`/`libpthread` (image 3).
   `restore.cgi` follows the same handler with type `0x1001` and ends in `tar -xvzf … -C /`.

![image](image/1.png)
![image](image/2.png)
![image](image/3.png)

## Proof of Concept
`poc/emu/make_pkg.py` builds `evil_V1.2.1.0.0.pkg` = a zip with two attacker-chosen members
(`mnt/mtd/ipc/run` — the vendor start script — and `bin/backdoor`) followed by the 128-byte trailer
`u32 64` + base64(`02 10 00 00 | 68 78 56 46 | "Tenvis"…`). Complete transcript in `poc/evidence/`.

```sh
# (a) on the analysis host — unmodified vendor chain under qemu-arm, see poc/README.md
python3 -I poc/extract_pkg.py 1.2.1.2.pkg poc/_unpack/rootfs && python3 -I poc/unzip_inner.py poc/_unpack/rootfs/mnt/mtd/ipc/ipc_server poc/_unpack/ipc_server
cd poc/emu && bash getpkgs.sh && bash build.sh && bash run_poc.sh 0      # modes 1 2 3 = controls
# (b) against a camera — NOT sent to any device; request shape taken from web/lsgsystemback.html:119-123 and check_auth
curl -u admin:admin -F "setting_file=@out/evil_V1.2.1.0.0.pkg" \
     "http://<camera>/cgi-bin/hi3510/upgrade.cgi?-filename=evil_V1.2.1.0.0.pkg"
```

## Emulation Verification
- **Level 2, user mode** (`qemu-arm` 10.2.1, TCG; ARMv5TE soft-float). A full-system boot was tried first by the
  earlier emulation pass (`emulation_evidence/README_run.md`): the vendor `run` script starts, but `ipc_server`
  stops in its PTZ / media-SDK initialisation (`HI_Media_SDKInit() error!`), so no HTTP listener appears.
- **What runs unmodified:** `ipc_server` (sha256 `60ecea29…`) from its CGI entry `0x115e0` through
  `upload_handler`, `verify`, the worker thread and its `system()` calls, and the updater ELF (sha256 `e8c559cf…`).
- **Lab substitutions:** `driver.c` (an `LD_PRELOAD` constructor) fills the connection descriptor exactly as the
  server thread does (method, URL, headers, client socket, privilege 15) and calls `0x115e0`; two words of the
  boot-time config-table entry 6 are seeded (the version string itself is read by the vendor's own loader from the
  shipped files); the jail uses Debian armel glibc 2.36 and busybox 1.35 instead of the device toolbox, with a
  native wrapper in place of binfmt; `/mnt/mtd/ipc/upgrade` is a 2-line script that re-enters qemu for the
  unmodified `upgrade.real`.
- **Command:** `bash poc/emu/run_poc.sh 0` -> `bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts --ro-bind jail1 / --bind jail1/mnt/mtd/ipc /mnt/mtd/ipc
  --bind jail1/bin /bin -- /qemu-arm -L / -E LD_PRELOAD=/drv.so -E LD_LIBRARY_PATH=/mnt/mtd/ipc
  /mnt/mtd/ipc/ipc_server`.
- **Observed (mode 0, privilege 15):** `upload: verify vendor(Tenvis) succeed.` → `HTTP/1.1 200 OK … upgrade
  succeed.` → `upgrade: unzip -o /mnt/mtd/ipc/tmpfs/upgrade.zip -d /` → `inflating: mnt/mtd/ipc/run`,
  `inflating: bin/backdoor`; afterwards `bin/backdoor` is new and `mnt/mtd/ipc/run` differs from the shipped
  file, both `-rwxr-xr-x`; `upgrade.zip` on tmpfs is byte-identical to the attacker's zip.

![image](image/4_emulation.png)

- **Controls** (same driver, same binaries): privilege 3 → `upload: access forbidden!`; trailer flag `0x46567869`
  → `upload: verify flag(0x46567869) error!` / `verify failed!`; trailer type `0x1001` → `upload: verify
  type(4098 : 4097) error!`; in every rejected run nothing was unpacked.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Only `type` and `flag` words of the trailer are compared | forged trailer with arbitrary vendor string accepted |
| Privilege 15 required | 15 accepted, 3 rejected |
| Updater runs `unzip -o ... -d /` (+ `chmod -R a+x /mnt/mtd/ipc/*` when `/mnt/mtd/ipc/web` exists) | both members unpacked to `/mnt/mtd/ipc/run` and `/bin/backdoor` (`0755` preserved from zip attributes) |
| Name must end `.pkg` with `_V1.2.1.0` | `evil_V1.0.0.1.0.pkg` rejected: `version(…) error!` |

- **Not verified:** the HTTP front-end and the `admin/admin` login over a network (static only); the device's own
  libc/busybox `unzip`; execution of the replaced start script after a reboot; `restore.cgi`; the official trailer
  bytes (the sample is truncated). After a rejected upload the vendor error responder (`0x43070`) faults in the
  driver context because HTTP connection state is not initialised there — the verdict line is printed before it.

## Impact
An attacker holding an administrator session (`authtype = 15`, scored as **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`, or **6.8** `AV:A` on an isolated LAN when UPnP mapping is inactive) — including an attacker authenticating with the factory-default / hard-coded fallback `admin/admin` credentials (CWE-1392 / CWE-798) on an unconfigured device — can upload an unsigned `.pkg` archive that `upgrade` extracts directly over `/` as root. Replacing `/mnt/mtd/ipc/run` or installing binaries under `/bin` yields persistent root execution on reboot. Note that `config_sysinfo.ini` ships `[upnpcfg] uenable = "1"` and `/mnt/mtd/ipc/run` invokes `upnpmap.sh` to map `httpport` on UPnP-enabled routers.

## Suggested Remediation
1. Sign packages (e.g. Ed25519/RSA-PSS over a manifest) and verify the signature with a vendor public key
   stored outside the updatable area before anything is written or unpacked.
2. Unpack verified update archives into an isolated staging directory and install only allow-listed application files rather than extracting raw zip archives directly over `/`.
3. Force a password change at first setup and remove the hard-coded `admin/admin` fallback.

## Verification notes
- Re-verified against the real file (read-only): pkg hash, zip layout, `config_user.ini`, `config_sysinfo.ini`,
  and every address above in an annotated capstone listing of `ipc_server` / `upgrade`.
- **Correction 1:** the privilege failure is HTTP **403** (`0x193`), not 401.
- **Correction 2:** the trailer is the last 128 bytes of the uploaded *file* (the handler cuts `0x82` bytes
  before the closing boundary), not a multipart/protocol-level field as the original report assumed.
- **Correction 3:** the file name must end in `.pkg` (not `.zip`), and the compared running version is
  `V1.2.1.0` (config getter `0x28068` → loader `0x2b578`), not `softver="V1.0.0.1"`; the original example
  `xxx_V1.2.1.2.0.zip` would be rejected on both counts (the first was observed at runtime).
- **Additions:** the zip is written to `tmpfs/upgrade.zip` *before* the trailer check; `get_user` contains a
  hard-coded `admin/admin/0xF` fallback; `check_auth` passes `&conn[0x2a8]` by pointer to a run-time registered
  verifier (`0x44784`–`0x44790`), which is why no direct store to `+0x2a8` exists (open point 3 of the original report).
- The PoC steps were re-run from a clean copy of `poc/` with relative paths with the same result.

## References
- Firmware URL: http://apps.tenvis.com/Download/iprobot3/fm/1.2.1.2.pkg
- Firmware ID: B10-05
- `web/lsgsystemback.html:119-123` (upload form), `conf/config_user.ini` `[user0]`, `conf/config_sysinfo.ini` `[upnpcfg]`
- Evidence: `poc/evidence/*.txt`, `*.raw.log`; earlier full-system attempt: `emulation_evidence/README_run.md`
