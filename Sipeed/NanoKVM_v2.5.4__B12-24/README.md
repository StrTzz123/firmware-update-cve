# Sipeed NanoKVM — Factory default web credentials (admin/admin) on the network-exposed management UI lead to root code execution via the unsigned offline update

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1392 (Use of Default Credentials); secondary: CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `nanokvm-20261217-2.5.4.img.xz` (application 2.5.4, image `2026-12-17-03-04-1f7cbc.img`) |
| SHA-256 | `ef0cb08086cb4e0cb03d73c69e7d53b94bbed74be061b55b13768f1916a0f057` |
| Vendor | Sipeed |
| Firmware ID | B12-24 |
| Report date | 2026-12-28 |

## CVE Submission Summary
Sipeed NanoKVM 2.5.4 ships a network-exposed management server that creates a fixed `admin/admin` account on factory-fresh or factory-reset devices without forcing a password change, and accepts unsigned offline update archives authenticated only by an uploader-supplied SHA-256 header. An attacker who can reach TCP/80 on an unprovisioned device (or already holds an admin session) can chain these flaws to install a persistent application payload and execute commands as `uid=0(root)`; dynamic testing against the unmodified vendor server confirmed the full login-to-root chain.

- **Affected Product & Firmware:** Sipeed NanoKVM, firmware 2.5.4 (`nanokvm-20261217-2.5.4.img.xz`, image `2026-12-17-03-04-1f7cbc.img`).
- **Vulnerability Type & CWE:** CWE-1392 (Use of Default Credentials); CWE-494 (Download of Code Without Integrity Check). CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/kvmapp/server/NanoKVM-Server`: `authn.defaultDatabase` / `authn.(*Store).loadLocked` and `service/application.offlineUpdate` (`POST /api/application/update/offline`).
- **Attack Vector & Preconditions:** Remote HTTP access to `*:80` (`eth0` TCP/80 open by default); login with `admin/admin` on an unprovisioned/factory-reset unit, or an existing `admin` session (`PR:H`).
- **Confirmed Impact:** Persistent replacement of `/kvmapp` and arbitrary command execution as `uid=0(root)` across reboots via offline update installation.

## Summary
The NanoKVM web management application (`/kvmapp/server/NanoKVM-Server`, Go, running as root) creates its
first account with the fixed username `admin` and the fixed password `admin` whenever no account file
exists, i.e. on a factory-fresh device and after every factory reset. Nothing forces the owner to change
it: the API only *reports* `isUpdated:false`. The management UI listens on `*:80` over plain HTTP and the
init script explicitly opens TCP/80 on `eth0`, so any host that can reach the device's IP address can log
in. The resulting admin session holds the `update` permission, and the offline update (`POST
/api/application/update/offline`) accepts any package whose SHA-256 the **uploader** supplies in a request
header — there is no signature. Because `POST /api/application/update/offline` requires an authenticated `admin` session (`update` permission, scored as `PR:H` -> **7.2** over IP-routable HTTP `AV:N`, or **6.8** `AV:A` on an isolated LAN; note that `admin` also holds `terminal` permission, so the unsigned offline update acts as a persistent `/kvmapp` firmware implant path, while on unprovisioned or factory-reset units the compiled-in `admin/admin` default credentials CWE-1392 yield that `admin` session directly), an attacker with admin access or reaching a factory-default unit obtains persistent `uid=0` execution on the NanoKVM. Dynamic testing in full-system QEMU against the unmodified `NanoKVM-Server` binary confirmed HTTP login with `admin/admin`, unsigned offline package upload, and hook execution as `uid=0(root)`.

## Vulnerability Details

**1. The default account is compiled into the server.** `authn.defaultDatabase` (0x3a3cb0,
`authn/store.go:539`) copies the 5-byte rodata string `admin` (0x962d55) and hashes it with
`bcrypt.GenerateFromPassword(pw, 10)`. `authn.(*Store).loadLocked` (0x3a3338, call at 0x3a3690) falls back
to it when the account file cannot be read and saves the result. `/kvmapp/server/NanoKVM-Server` has SHA-256
`81685c41c8ed89a322783244e43d4a1ef5c2de8fc9d6be79fe6421fc9099cdf6` and is not stripped (Go 1.25.0; source positions recovered with `go tool addr2line`). The literal `admin` copy inside `authn.defaultDatabase` is at 0x3a3d04, and the password-change handler `changeUserPassword` is at 0x4eb7e0.

![image](image/1.png)

**2. The vendor UI documents the defaults and sends the password in a publicly reversible form.** The login
page itself prints `admin/admin` (web) and `root/root` (SSH). `auth-DDoUn759.js` posts
`{"username","password"}` to `/api/auth/login`; `encrypt-DZrGFrb4.js` "encrypts" the password with the
hard-coded AES passphrase `nanokvm-sipeed-2024` that ships with the page (decrypted server-side by
`utils.DecodeDecrypt`, `utils/encrypt.go:22`), so this is obfuscation, not a secret.

![image](image/2.png)

**3. The interface is exposed and the session is privileged.** `/etc/init.d/S95nanokvm:106-108` adds
`iptables … -i eth0 -p tcp --dport 80 -j ACCEPT`; line 87 starts `/tmp/server/NanoKVM-Server` from init (uid 0);
the guest shows `LISTEN *:80`. `auth.(*Service).Login` (0x4ea6c8, `login.go:18`) issues a 31-day JWT cookie
(`nano-kvm-token`) and the default account has `role:"admin"` with the `update` and `terminal` permissions.
`GET /api/auth/password` merely returns `{"isUpdated":false}` — there is no forced-change path.

**4. Amplifier: the update mechanism has no authenticity check.** `service/application.offlineUpdate`
(0x4e5858) reads `X-SHA256-Checksum` from the request (`update_offline.go:43`), hashes the uploaded file and
compares (`verifySHA256Checksum`), then inspects, extracts, installs into `/kvmapp` and runs
`/kvmapp/system/init.d/S95nanokvm restart` as root (`restartServices` 0x4e4720, service-name string load at 0x4e4760). The structural checks (name
regex `^nanokvm_[0-9]+\.[0-9]+\.[0-9]+\.tar\.gz$`, matching top-level directory, required files, size/entry
limits, zip-slip guard) validate *shape*, not *origin*.

![image](image/3.png)

**5. System account.** `/etc/shadow` line 1 is `root:$5$VLrvc0P0Ij$2zRW0Gem1fcp1y6nu7/8TmnLkv/Z.Y4l10rww/cIQbB`;
`crypt("root", "$5$VLrvc0P0Ij$")` reproduces it exactly (see `emulation_evidence/static-verification.txt`).
sshd is off by default (`/etc/kvm/ssh_stop`) but can be enabled from the web UI, and the rootfs is mounted
read-write (`/etc/inittab:8`, `/etc/fstab:2`), so an installed update persists across reboots.

## Proof of Concept
Scripts are in `poc/` (standard library only; run only against a device/VM you are authorised to test):
1. `poc/build_poc_package.sh <extracted_rootfs> <out_dir>` — builds `nanokvm_9.9.9.tar.gz`: the firmware's
   own `/kvmapp` tree with `version` set to `9.9.9` and 6 lines (`poc/hook.sh`) added after the shebang of
   `system/init.d/S95nanokvm`. The hook only writes `/tmp/poc-update-hook.txt` containing `id`.
2. `poc/nanokvm_chain_poc.py --target http://<device> --package nanokvm_9.9.9.tar.gz`:
   - `POST /api/auth/login {"username":"admin","password":AES("admin")}` → `{"code":0,"msg":"success"}` + `Set-Cookie: nano-kvm-token=…`
   - `POST /api/application/update/offline`, multipart `file=@nanokvm_9.9.9.tar.gz`,
     `X-SHA256-Checksum: $(sha256sum nanokvm_9.9.9.tar.gz)` → `{"code":0,"msg":"success"}`; the device
     installs it and executes `S95nanokvm restart` as root, which runs the hook.
   - Controls included in the script: no session → `401`; wrong password → `code -2`; wrong checksum → `sha256 checksum mismatch`.

## Impact
Any holder of an `admin` web session (`PR:H`, **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`; **6.8** with `AV:A` when confined to an adjacent LAN) — including an unauthenticated attacker logging into an unprovisioned or factory-reset NanoKVM via the compiled-in `admin/admin` default credentials (CWE-1392) — can upload an unsigned offline update tarball with a self-computed `X-SHA256-Checksum` header to persistently replace `/kvmapp` and execute arbitrary commands as `uid=0(root)` across reboots. (No non-admin `PR:L` web role has `update` access, and `admin` already possesses `terminal` permission, so the unsigned offline update primarily provides persistent firmware/application implantation.) On a deployed IP-KVM, root compromise of the appliance also exposes its role as the bridge to the attached host computer's HDMI console output and USB HID keyboard/mouse input.

## Suggested Remediation
1. Do not ship a fixed default password: generate a per-device random password (printed on a label or shown
   on the local OLED/USB network interface) or run a mandatory first-run setup wizard that blocks every other
   API route, including `/api/application/update/*`, until the password is changed; also refuse `admin`.
2. Sign application updates (e.g. Ed25519/minisign with a public key compiled into the server) and verify the
   signature before extraction and again on the extracted tree; treat `X-SHA256-Checksum` as transport
   integrity only. Apply the same to the CDN/`latest.json` path and `update-nanokvm.py`.
3. Serve the UI over HTTPS only, bind it to the intended interface, and derive the OS `root` password from
   the user's password or a per-device secret instead of the fixed `root`.

## Emulation Verification
- **Environment and setup:** Full-system QEMU 10.2.1 (`qemu-system-riscv64 -M virt -accel tcg -cpu thead-c906 -m 1024M -smp 1 -bios default`, riscv64) booted with Debian `linux-image-6.12.117+deb13-riscv64` + initramfs, the firmware's musl loader bound over its two T-Head loader paths, static BusyBox as `sh`, the unmodified vendor `/sbin/init`, `rcS` and `S95nanokvm`, `snapshot=on`, and `hostfwd=tcp:127.0.0.1:46324-10.0.2.15:80`. A no-video `libkvm.so` stub (`emulation_evidence/video_unavailable.c`) was supplied so the server could run, and the responding `NanoKVM-Server` binary matched the firmware's SHA-256 (`81685c41c8ed89a322783244e43d4a1ef5c2de8fc9d6be79fe6421fc9099cdf6`).
- **Command** (standalone reproduction from the report directory; exact QEMU argv in `emulation_evidence/poc-qemu-cmd.txt`):
  ```sh
  bash poc/emu/prep.sh && bash poc/emu/build_emu.sh "$PWD"
  POC_LIBKVM="$PWD/_work/ram/libkvm.so" bash poc/build_poc_package.sh "$PWD/_work/rootfs" "$PWD/_work/pkg"
  bash poc/emu/run_poc_vm.sh 46324 1200
  python3 poc/nanokvm_chain_poc.py --target http://127.0.0.1:46324 --package _work/pkg/nanokvm_9.9.9.tar.gz
  ```
  (`POC_LIBKVM` embeds the `libkvm.so` stub into the test tarball so replacing `/kvmapp` during the update keeps the server running with the same library.)
- **Observed** (verbatim in `emulation_evidence/poc-chain-transcript.txt`, `poc-console-run3.log`,
  `poc-guest-console-extract.txt`):

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Claim | Static evidence | Emulated result |
|---|---|---|
| `admin/admin` is the factory web login | `authn.defaultDatabase` hashes literal `admin`; login page text | **Confirmed**: `code:0`, session cookie, server log `user logged in: admin` |
| No forced password change | only `IsPasswordUpdated` query handler exists | **Confirmed**: `isUpdated:false` while login succeeds |
| Admin session may update | `update` permission; `RequirePermission` on the router | **Confirmed**: account lists `update`, upload accepted |
| Update has no signature | SHA-256 taken from `X-SHA256-Checksum` | **Confirmed**: own package accepted with own hash, installed, hook ran as `uid=0(root)` |
| Management UI on TCP/80, server as root | `S95nanokvm:87,106-108` | **Confirmed**: `LISTEN *:80`, `NanoKVM-Server … uid=0` |

## References
- Firmware URL: https://github.com/sipeed/NanoKVM/releases/download/2.5.4/nanokvm-20261217-2.5.4.img.xz
- Firmware ID: B12-24
- Evidence: `emulation_evidence/` (boot record `README_run.md`, PoC runs `README_poc.md`), `poc/`.
