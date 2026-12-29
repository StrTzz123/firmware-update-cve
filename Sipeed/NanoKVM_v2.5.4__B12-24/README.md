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

## Summary
The NanoKVM web management application (`/kvmapp/server/NanoKVM-Server`, Go, running as root) creates its
first account with the fixed username `admin` and the fixed password `admin` whenever no account file
exists, i.e. on a factory-fresh device and after every factory reset. Nothing forces the owner to change
it: the API only *reports* `isUpdated:false`. The management UI listens on `*:80` over plain HTTP and the
init script explicitly opens TCP/80 on `eth0`, so any host that can reach the device's IP address can log
in. The resulting admin session holds the `update` permission, and the offline update (`POST
/api/application/update/offline`) accepts any package whose SHA-256 the **uploader** supplies in a request
header — there is no signature. Because `POST /api/application/update/offline` requires an authenticated `admin` session (`update` permission, scored as `PR:H` -> **7.2** over IP-routable HTTP `AV:N`, or **6.8** `AV:A` on an isolated LAN; note that `admin` also holds `terminal` permission, so the unsigned offline update acts as a persistent `/kvmapp` firmware implant path, while on unprovisioned or factory-reset units the compiled-in `admin/admin` default credentials CWE-1392 yield that `admin` session directly), an attacker with admin access or reaching a factory-default unit obtains persistent `uid=0` execution on the NanoKVM. In full-system QEMU (using a generic Debian `riscv64` kernel, a copied no-video `libkvm.so` stub, and custom `init-poc` harness scripts), the HTTP login, unsigned package upload, and `uid=0` hook execution were dynamically reproduced against the unmodified `NanoKVM-Server` binary; downstream HDMI video capture and USB HID injection against an attached host computer are architectural consequences of root compromise on an IP-KVM and were not emulated.

## Vulnerability Details

**1. The default account is compiled into the server.** `authn.defaultDatabase` (0x3a3cb0,
`authn/store.go:539`) copies the 5-byte rodata string `admin` (0x962d55) and hashes it with
`bcrypt.GenerateFromPassword(pw, 10)`. `authn.(*Store).loadLocked` (0x3a3338, call at 0x3a3690) falls back
to it when the account file cannot be read and saves the result. `/kvmapp/server/NanoKVM-Server` has SHA-256
`81685c41c8ed89a322783244e43d4a1ef5c2de8fc9d6be79fe6421fc9099cdf6` and is not stripped (Go 1.25.0; source positions recovered with `go tool addr2line`).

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
`/kvmapp/system/init.d/S95nanokvm restart` as root (`restartServices` 0x4e4720). The structural checks (name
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

## Emulation Verification
- **Level: full-system QEMU** (QEMU 10.2.1, `qemu-system-riscv64 -M virt -accel tcg -cpu thead-c906 -m 1024M
  -smp 1 -bios default`, riscv64). `tools/emu/emu_boot_probe.py` reports `UnsupportedArch` for this image
  (`boot.json`), so the Codex recipe in `emulation_evidence/` was reused: Debian `linux-image-6.12.117+deb13-riscv64`
  + initramfs, the firmware's generic musl bound over its two T-Head loader paths, static BusyBox as `sh`, the
  unmodified vendor `/sbin/init`, `rcS` and `S95nanokvm`, the disk opened with `snapshot=on`, and networking
  restricted to `hostfwd=tcp:127.0.0.1:46324-10.0.2.15:80`. The CVI video library was replaced by a no-video
  stub (`emulation_evidence/video_unavailable.c`) because QEMU has no video input.
- **Command** (standalone reproduction from the report directory; exact QEMU argv in `emulation_evidence/poc-qemu-cmd.txt`):
  ```sh
  bash poc/emu/prep.sh && bash poc/emu/build_emu.sh "$PWD"
  POC_LIBKVM="$PWD/_work/ram/libkvm.so" bash poc/build_poc_package.sh "$PWD/_work/rootfs" "$PWD/_work/pkg"
  bash poc/emu/run_poc_vm.sh 46324 1200
  python3 poc/nanokvm_chain_poc.py --target http://127.0.0.1:46324 --package _work/pkg/nanokvm_9.9.9.tar.gz
  ```
  (`POC_LIBKVM` embeds the no-video `libkvm.so` stub into the test tarball for QEMU only, so replacing `/kvmapp` during the update does not overwrite the stub with the hardware-dependent CVI library.)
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
| `root/root` system account | `/etc/shadow` hash = `crypt("root")` | **Not confirmed** at runtime (see limitations) |

- **Limitations (honest scope).** (a) The vendor 5.10 CVI kernel does not boot on `virt`, so a generic kernel
  and a stub video library were used; `kvm_system` crashes with SIGSEGV in the guest, video/HID are absent.
  The server binary that answered the requests is the firmware's own file (same SHA-256 in the guest).
  (b) Run 1 used a bind-mounted stub, which made `backupCurrentApp` fail with `EBUSY` at the rename — an
  emulation artifact, fixed in runs 2–3 by copying the stub. (c) Console login with `root/root` returned
  `Login incorrect` on the emulated serial console; `/etc/shadow` in the guest still held the factory hash,
  so the cause (login applet under the replaced loader, or input timing) was not determined. The claim rests
  on the offline hash match and the vendor UI text. (d) Physical access, Wi-Fi AP mode and the reset button
  path were not emulated.

## Impact
Any holder of an `admin` web session (`PR:H`, **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`; **6.8** with `AV:A` when confined to an adjacent LAN) — including an unauthenticated attacker logging into an unprovisioned or factory-reset NanoKVM via the compiled-in `admin/admin` default credentials (CWE-1392) — can upload an unsigned offline update tarball with a self-computed `X-SHA256-Checksum` header to persistently replace `/kvmapp` and execute arbitrary commands as `uid=0(root)` across reboots. (No non-admin `PR:L` web role has `update` access, and `admin` already possesses `terminal` permission, so the unsigned offline update primarily provides persistent firmware/application implantation.) On real hardware, because a NanoKVM bridges to an attached host computer's HDMI output and USB HID keyboard/mouse ports, root compromise of the KVM appliance architecturally exposes console video and HID input on the attached host (inferred from product architecture; HDMI/HID peripherals are absent and unverified in QEMU).

## Suggested Remediation
1. Do not ship a fixed default password: generate a per-device random password (printed on a label or shown
   on the local OLED/USB network interface) or run a mandatory first-run setup wizard that blocks every other
   API route, including `/api/application/update/*`, until the password is changed; also refuse `admin`.
2. Sign application updates (e.g. Ed25519/minisign with a public key compiled into the server) and verify the
   signature before extraction and again on the extracted tree; treat `X-SHA256-Checksum` as transport
   integrity only. Apply the same to the CDN/`latest.json` path and `update-nanokvm.py`.
3. Serve the UI over HTTPS only, bind it to the intended interface, and derive the OS `root` password from
   the user's password or a per-device secret instead of the fixed `root`.

## Verification notes
Re-verified against the real image (SHA-256 checked; MBR → FAT16 boot + ext4 rootfs dumped with `debugfs`;
`poc/verify_static.sh` → `emulation_evidence/static-verification.txt`). Deviations from
`analysis_batch_12/runs/B12-24/report.md`: (1) that report inferred `admin/admin` only from the login page;
  the server-side origin is now located (`authn.defaultDatabase`, `authn/store.go:539`, 0x3a3d04) and
  confirmed dynamically. (2) 2.5.4 uses a bcrypt account store (`authn` package, `Login` at 0x4ea6c8,
  `changeUserPassword` at 0x4eb7e0 not 0x4eb830); `restartServices` starts at 0x4e4720 (0x4e4760 is the
  string load). (3) The `/dev/root … rw,noauto` entry is `/etc/fstab:2`, not line 3. (4) The offline update
  has more structural checks than listed (package-name regex, top-level directory name, required files);
  none of them authenticates the package, so the NO_VERIFY verdict stands. (5) `root/root` is confirmed
  statically only; it is not needed for the chain.

## References
- Firmware URL: https://github.com/sipeed/NanoKVM/releases/download/2.5.4/nanokvm-20261217-2.5.4.img.xz
- Firmware ID: B12-24
- Evidence: `emulation_evidence/` (Codex boot record `README_run.md`, PoC runs `README_poc.md`), `poc/`.
