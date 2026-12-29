# NetModule NG800 — Factory-default `root`/`admin` accounts with an empty password: unauthenticated root over Telnet and SSH (NETBIRD 5.0.0.104)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1392 (Use of Default Credentials); also CWE-287 (Improper Authentication), CWE-798 (hard-coded fallback credential) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `NG800_Software_Release-signed.img` (NETBIRD 5.0.0.104, build 104, release date 2026-07-31, model tag `G-800.FFFF`) |
| SHA-256 | `90e4faea64ed334551a39c4f92a5fc7f8d6c5e885732e8eb614c38fa0894c511` |
| Vendor | NetModule AG (Belden) |
| Product | NG800 router, software platform NETBIRD (ARM 32-bit, musl) |
| Firmware ID | B16-22 |
| Report date | 2026-12-28 |

## CVE Submission Summary
NetModule NG800 routers running NETBIRD 5.0.0.104 ship factory-default `root` and `admin` accounts with an empty password while enabling Telnet and SSH (with blank-password login permitted) and disabling the firewall. An unauthenticated remote attacker can log in directly as root without a password prompt (or via SSH `none` authentication) and take full control of the device. Full-system emulation confirmed passwordless root shells over both Telnet and SSH.

- **Affected Product & Firmware:** NetModule NG800 router, NETBIRD 5.0.0.104 (build 104, model tag `G-800.FFFF`); firmware `NG800_Software_Release-signed.img` (SHA-256 `90e4faea64ed334551a39c4f92a5fc7f8d6c5e885732e8eb614c38fa0894c511`).
- **Vulnerability Type & CWE:** Use of Default Credentials / Empty Password with Improper Authentication (CWE-1392 primary; CWE-287, CWE-798). CVSS 3.1: 9.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/etc/shadow` (`admin::…`, `root::…`), factory config (`etc/config/factory-config.cfg.gz`), `etc/init.d/telnet` and `etc/init.d/dropbear` (passes `-B`), and fallback credential script `usr/local/sbin/www-scripts/userAccounts/modifyAdminAccount`.
- **Attack Vector & Preconditions:** Network access to TCP 23 (Telnet) or TCP 22 (SSH) on a device in factory-default state (new, factory-reset, or config-reset update); no credentials or user interaction required. The web-only first-login password wizard does not close Telnet/SSH.
- **Confirmed Impact:** Unauthenticated root shell (`uid=0`) over Telnet and SSH, full configuration/traffic compromise, and persistent compromise via unsigned firmware installation (`updateSoftware -f`); fallback password `admin01` is set for both accounts if the account script runs with no password configured.

## Summary
The NG800 system software ships two uid-0 accounts, `root` and `admin`, with an **empty password field** in `/etc/shadow`, and enables both remote
login daemons by default: Telnet (`telnetd -l /bin/login`, TCP 23) and SSH (`dropbear … -B`, TCP 22), with the firewall switched off. In the
factory-default state (a new device, after a factory reset, or after a software update that re-enters factory state) an **unauthenticated** network
attacker who can reach port 22 or 23 types `root` at the login prompt and gets a root shell — no password is asked at all; over SSH even the `none`
authentication method is accepted. The first-login password wizard exists only in the web UI and does not close Telnet/SSH. With root, the attacker
can also flash **unsigned firmware** through `updateSoftware -f`, which turns the compromise into a persistent one (rootfs, U-Boot, SPL).
Dynamic testing under full-system QEMU confirmed unauthenticated uid-0 shells via Telnet and SSH (`none` authentication) in the factory-default state.

## Vulnerability Details
Paths are relative to the rootfs inside the image (TLV member `0x1000`, gzip at file offset 0xF23, 50,346,193 bytes → 119,951,360-byte POSIX tar, 4,385 entries).

**1. Account database.** `etc/shadow:1-2` holds `admin::15069:0:99999:7:::` and `root::15069:0:99999:7:::` — an empty hash, which is *not* a locked
account (every other system account uses `*` or `!`). `etc/passwd:1-2`: `admin:x:0:0:Administrator:/home/admin:/usr/bin/cli-interactive` and
`root:x:0:0:root:/root:/bin/ash` — both are uid 0.

![image](image/2.png)

**2. Both login daemons are enabled in the shipped default configuration.** Boot links `etc/rc.d/S500telnet` and `etc/rc.d/S510dropbear` start
`etc/init.d/telnet` (`DAEMON_ARGS="-F -S -l /bin/login"`, line 7; started when `TELNETD_STATUS` is 1, lines 16-20) and `etc/init.d/dropbear`.
`DROPBEAR_BLANK_PW_LOGIN=1` exists only as a baked-in file default (`etc/default/dropbear:4`), no configuration key controls it.

![image](image/1.png)

**3. dropbear is started with `-B`.** `etc/init.d/dropbear:64-77`: password authentication stays on (no `-s`), `-B` ("allow blank passwords")
is appended when `DROPBEAR_BLANK_PW_LOGIN=1`, and `-w` is only added when root login is *disabled* — so the daemon runs as `dropbear -p 22 -T 10 -B`.

![image](image/3.png)

**4. Factory configuration.** `etc/config/factory-config.cfg.gz` (unpacked at first boot by `etc/preinit:168-169`) sets `admin.password=` (line 12708),
`ssh.status=1` (13770), `ssh.pwlogin=1` (13772), `ssh.rootlogin=1` (13773), `telnet.status=1` (13774) and `firewall.status=0` (6592);
`etc/default/firewall:1` is `FIREWALL_STATUS=0`. The empty marker `/etc/factory-state` belongs to the shipped rootfs, and `etc/init.d/update:222`
re-creates it after a software update that resets the configuration.

**5. Why no password is ever asked.** `/bin/login -> /bin/busybox.suid` (BusyBox 1.35.0): for an account whose shadow field is empty the password
prompt is skipped entirely. dropbear with `-B` additionally accepts the SSH `none` authentication for such an account (both observed in emulation).

**6. The web first-login wizard does not help.** `home/www-data/admin/login.php:16-39` shows an EULA/password-setup form only while
`inFactory()` is true (`config/auth.php:176-182`: `file_exists("/etc/factory-state")`); `writePassword()` (`auth.php:485-494`) stores `admin.hash`,
and the configd handler `modifyAdminAccount` (`etc/config/configd.reg:380`) then regenerates `/etc/shadow`. Until an operator does this through
HTTP, Telnet and SSH stay open with the empty passwords — and nothing forces the operator to do it before the device is connected.

**7. Related: hard-coded fallback credential (CWE-798).** `usr/local/sbin/www-scripts/userAccounts/modifyAdminAccount:20-25`: if neither `admin.hash`
nor `admin.password` is configured, the script logs *"password is empty, using default"* and writes `cryptpw -m sha256 "admin01"` into `/etc/shadow`
for **both** `root` and `admin` (lines 66-68). Whenever the account script runs while no admin password exists, the default credential becomes
`admin01` instead of an empty password.

**8. What root gives: unsigned firmware.** `usr/local/sbin/www-scripts/maintenance/updateSoftware:112-115` passes `-f` to `swupdate`. In
`usr/bin/swupdate` the `-f/-F` handler (`flags |= 2` at VA 0x14d64) makes the tag reader store 0 into the verification-mode field
(`str r0,[r6,#0x400]` at 0x4b738) and log `"Forcing installation of an unsigned image."` (string at file offset 0x4b200, log call at 0x4b740);
without `-f` the same branch prints `"Image is not signed!"` (0x4b22c) and aborts. The final validation call (`bl` to 0x177a4 at 0x4dff4) is only reached when the
mode field equals 2 (`cmp` at 0x4df34). The getopt string `d:g:n:pt:ifraFshv` is at VA 0x556e0 (file offset 0x456e0). The root shell even ships `etc/profile:12`:
`alias tftpupdate='/usr/local/sbin/www-scripts/maintenance/updateSoftware -v -f -r tftp://192.168.1.254/latest'`.

## Proof of Concept
Precondition: device in factory-default state, attacker can reach TCP 23 or 22. Script: `poc/telnet_blank_login.py` (standard library only).

```
$ python3 poc/telnet_blank_login.py <device>          # equivalent to: telnet <device> 23
netbird login: root                                   <- only the username is typed; no password prompt follows
BusyBox v1.35.0 () built-in shell (ash)
/root $ id -u; id
0
uid=0(admin) gid=0(root) groups=0(root)               # uid 0 is shared by admin and root; BusyBox prints the first match
/root $ head -n 2 /etc/shadow
admin::15069:0:99999:7:::
root::15069:0:99999:7:::

$ ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password root@<device> 'id; cat /etc/release-info'
Authenticated to <device> using "none".
uid=0(admin) gid=0(root) groups=0(root)
```

`admin` with no password lands in the uid-0 NetModule CLI (`cli-interactive`, commands `get`, `set`, `update`, `restart`, `reset`, …).
Both were run against the emulated device with exactly this result (script exit status 0: `poc/emu/evidence/quick/poc_standalone.txt`;
SSH `ssh -v` log: `poc/emu/evidence/final/`); banner lines are omitted above, the raw sessions are shown below.

## Impact
Full administrative control of the router without any credential: read or change the whole configuration (VPN keys, cellular/PPP credentials, TLS
keys), intercept or reroute traffic, pivot into the attached networks, and persist across reboots by flashing an unsigned image with `updateSoftware -f`
(works for rootfs, U-Boot and SPL, i.e. also below the OS). The device is exposed from the moment it is powered on in factory state.

## Suggested Remediation
1. Ship `root` and `admin` **locked** in `/etc/shadow` (`root:*:…`, `admin:*:…`) and create the administrator credential only after an interactive
   first-time setup that covers every management plane (console, SSH, Telnet), not only the web UI; remove the `admin01` fallback in `modifyAdminAccount:24-25`.
2. Disable Telnet and SSH by default (`TELNETD_STATUS=0`, `DROPBEAR_STATUS=0`); never pass `-B` to dropbear, and keep root login off.
3. Enable the firewall by default with management access restricted to a trusted interface, and remove the signature bypass (`-f`) from the shipped
   update tooling so that a stolen CLI credential cannot install unsigned firmware.

## Emulation Verification
**Level: full-system QEMU** (arch `armhf`, musl, 32-bit ARM; `qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a15 -m 768 -accel tcg`
with generic Debian kernel `vmlinuz-6.1.0-50-armmp` booting the firmware's rootfs tar as an initramfs with ownership and modes preserved).
The vendor `/etc/preinit` (post-mount part), `/sbin/init`, `rcS` and all `init.d` scripts run **unmodified**; a minimal `/init` mounts proc/sys/tmpfs,
configures the virtio NIC (192.168.0.1/24) and loads virtio kernel modules. Guest ports 23/22/80 are forwarded to 127.0.0.1 (`restrict=on`).
Drivers and captures are in `poc/emu/` (`emu_login.py` and `emu_quick.py`).

| Probe (all from the host loopback, no credentials) | Observed in the guest |
|---|---|
| A Telnet `:23`, user `root`, nothing else sent | `netbird login: root` → BusyBox banner → `/root $`; `uid=0(admin) gid=0(root) groups=0(root)`, `login name=root uid=0 home=/root`, `/etc/release-info` = `5.0.0.104` |
| B SSH `:22`, `PubkeyAuthentication=no`, password auth only | `Authenticated to 127.0.0.1 ([127.0.0.1]:47695) using "none".`, `id` → `uid=0`, exit status 0; no password prompt was ever shown |
| E Telnet `:23`, user `admin`, nothing else sent | `NBXXX Command Line Interface (version 1.2) … Ready to serve.`, `help` lists `get/set/update/restart/reset` |
| C serial console `ttyAMA0`, `root` + ENTER | same `/bin/login`: shell banner and `/root $` prompt |
| `ps` / `netstat` inside the session | `telnetd -F -S -l /bin/login -p 23`, `dropbear -p 22 -T 10 -B`, listening on `0.0.0.0:22`, `:::22`, `:::23` |
| State files inside the session | `/etc/shadow` still `admin::…` / `root::…`, `/etc/factory-state` present, `/etc/default/dropbear` = shipped defaults, `init.d/dropbear:68: args="$args -B"` |
| Unauthenticated `GET /admin/login.php` | `200 OK` with the factory password-setup form (`btnAuthSetup`) — wizard present, yet Telnet/SSH are open |
| P `poc/telnet_blank_login.py`, run from the host (separate boot) | exit 0: `/root $ id -u; id` → `0`, `uid=0(admin) gid=0(root) groups=0(root)`; release-info and `/etc/shadow` printed |
| D1 root shell → `sh …/userAccounts/modifyAdminAccount` while `admin.password=`/`admin.hash=` are empty | script exit 0; `/etc/shadow` becomes `root:$5$/NuEI1rST2FYmlSd$CeXX…F5.9:…` and `admin:` with the same hash; `/etc/factory-state` removed; in-guest `cryptpw -m sha256 -S <same salt> admin01` reproduces the stored hash exactly |
| D2 new Telnet session, `root` + password `admin01` | `Password:` prompt → shell → `uid=0(root) gid=0(root) groups=0(root)` |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Every static configuration and daemon argument described above was reproduced in the running guest, and an additional boot captured the vendor
`swupdate -h` output confirming `-f  force update` (`poc/emu/evidence/run1/`).

## References
- Firmware URL: https://share.netmodule.com/public/system-software/latest/NG800_Software_Release-signed.img
- Firmware ID: B16-22
- CWE-1392: https://cwe.mitre.org/data/definitions/1392.html
