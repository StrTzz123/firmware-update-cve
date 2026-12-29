# PTZOptics NDI SDI G2 20X — Unauthenticated root file-write and firmware-flash service on TCP 5555

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); chained: CWE-22, CWE-78, CWE-345 |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `V600S_F2.HI_V6.3.29_24M_20250507.img` (V6.3.29, device type F2.HI; other versions not tested) |
| SHA-256 | `25678cabb36c302ec6fcaeb4de7c2fc9ced884478842c2335684d27b2674e454` |
| Vendor | PTZOptics |
| Firmware ID | B05-07 |
| Report date | 2026-12-29 |

## Summary
The root daemon `/home/upgrade` of the camera serves a proprietary file-transfer protocol on `0.0.0.0:5555`
and never asks for a credential. Any host that can reach the port can use its `D` ("download") command to write
arbitrary content to an attacker-chosen path as root: the destination string is used verbatim (relative to the
daemon's working directory `/home`, with `../`, or absolute) and the only check is an MD5 digest supplied by the
same client. The string is also concatenated into a `popen()` shell command, which gives unauthenticated command
execution as root. Dropping a file into `/dev/*.img` and creating `/dev/onvif_upgrade_flag` through the same
socket arms the vendor flasher thread, which kills all services and reboots to re-flash, and no update path in
the firmware verifies a signature. Every step was reproduced against the unmodified firmware in full-system QEMU.

## Vulnerability Details
Firmware layout: U-Boot at 0x0 (512K), uImage kernel 3.4.35 at 0x80000, JFFS2 rootfs at 0x380000 (HiSilicon
Hi3516A, ARM little-endian, uClibc; `bootargs=...root=/dev/mtdblock2 rootfstype=jffs2 mtdparts=hi_sfc:512K(boot),
3M(kernel),20M(rootfs),1M(reserve),512K(data)`). `/home/vhd_start.sh` starts `/home/upgrade` (sha256
`0557a3554a97...897`, stripped ARM ELF) as root with cwd `/home`.

**1. The listener.** `init_tcpsocket()` creates `socket(AF_INET, SOCK_STREAM)`, sets `sin_port = htons(0x15b3)`
(5555) and `sin_addr = 0` (INADDR_ANY), then `bind()` / `listen(fd, 5)`. Its only caller is `main()` at 0x2de10.
![image](image/1.png)

**2. No authentication.** The main loop calls `waiting()` (0x1cf14) → `accept()` at 0x1cf84 and starts one thread
per connection (0x19144). The thread does `recv(connfd, buf, 0x910, MSG_WAITALL)` and passes the block to the
dispatcher `unpack()` (0xe5ec), which switches on request byte 0 (`'B'` backup, `'D'` download, `'Q'`, `'R'` restore,
`'U'` upload; jump table 0xe968). Between `accept()` and the file write there is no read of any account, password,
token or challenge — the only state is a "busy" flag. By contrast the web UI (lighttpd, ports 80/443) does ask for
HTTP Digest credentials (`emulation_evidence/http.raw`).
![image](image/2.png)

**3. Attacker-controlled path (`'D'` handler, 0x10fd0–0x11b9c; vendor debug strings carry `upgrade.c
unpack[2389]…[2529]`).** The handler validates a single field (`*(u32*)(buf+8) == 1`), then `strcat()`s the client
string at `buf+0x10` into an *empty* stack buffer (0x11088), creates every `/` component with `mkdir()` (0xd41c)
and `fopen(dst, "wb")` (0x11370) as root. No `/dev/` prefix is added and nothing is sanitised: a bare name lands in
`/home`, `../` walks out, an absolute path is honoured.

**4. The client vouches for itself.** After receiving `size` bytes the handler calls `md5_verify()` (0xc198):
`popen("/usr/bin/md5sum " + path, "r")` and `memcmp(result, client_string, 33)` at 0xc424. The "expected" digest
comes from the same request (offset 0x110), so it is a transport check, not an authorisation — there is no key,
no signature and no version check anywhere in the update components (only lighttpd links libcrypto, for TLS).

**5. Command injection.** Because the unsanitised path is pasted into the `popen()` command, a `srcfilename` such
as `x; id > pwned;` executes `id > pwned` as root (`/usr/bin/md5sum x; id > pwned;`).

**6. Flasher trigger.** The thread `mtd_upgrade_func` (0x148b8) polls every 2 s for `/dev/onvif_upgrade_flag` or
`/dev/mtd_upgrade`; when either exists it runs `popen("/bin/ls /dev/ | grep .img")`, kills all services
(`killall -2 v600_hi3516a`, `-9` wpa_supplicant, udhcpc, autofocus, thttpd, nvt, …), erases/writes the images with
its embedded `mtd_debug` code (`vhd_mtd`) and reboots. Both the image and the flag file can be created through
port 5555 (`../dev/<name>.img`, `../dev/onvif_upgrade_flag`), so the whole chain needs nothing but TCP access.
![image](image/3.png)

## Proof of Concept
`poc/poc_5555.py` speaks the protocol (one 2320-byte request block, a 2320-byte reply, the payload, a final reply
with status 4 = "md5 verify succeed" / 5 = mismatch). Lab use only — never against equipment you do not own.

```sh
python3 poc/poc_5555.py --host <camera-ip> --port 5555 --name poc_cwd.txt --content "proof"        # -> /home/poc_cwd.txt
python3 poc/poc_5555.py --host <camera-ip> --name /etc/poc_b05_07_absolute --content "proof"       # absolute path honoured
python3 poc/poc_5555.py --host <camera-ip> --name 'x; id > poc_b05_07_cmdin;' --content A          # root command injection
python3 poc/poc_5555.py --host <camera-ip> --name ../dev/poc_plain.img --content-file image.bin     # "image" for the flasher
python3 poc/poc_5555.py --host <camera-ip> --name ../dev/onvif_upgrade_flag --content ""           # arms mtd_upgrade_func -> reboot
```
Real output of the standalone client against the emulated camera:
```
[*] TCP connect 127.0.0.1:55333 - OK (no banner, no auth prompt)
[>] request block: cmd='D' size=26 flag=1 srcfilename='cli_check.txt' srcmd5=184eb7b9e04943e4a2bf4c1193f0d7fa (2320 bytes)
[<] reply #1: {'len': 2320, 'cmd': 'D', 'status': 3, 'magic': 'coco'}
[<] reply #2: {'len': 2320, 'cmd': 'D', 'status': 4, 'magic': 'coco'}
```
The end-to-end run (seven pushes plus guest-side evidence) is `poc/emu/vm_poc.py`; its captured logs are in
`poc/emu/evidence_final/`, the annotated disassembly in `poc/disasm/`.

## Emulation Verification
Level: **full-system QEMU** (QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -accel tcg -m 512`,
Debian `vmlinuz-6.1.0-50-armmp`, the extracted vendor rootfs packed as an initramfs — 813 entries, 36.9 MB — with
`restrict=on` user networking and `hostfwd` 127.0.0.1:43237 → guest 192.168.100.88:5555; exact command line in
`poc/emu/evidence_final/qemu.command`). Vendor `rcS`, `vhd_start.sh`, `inittab` and all binaries are unmodified.
Lab adaptations: `/init` loads four virtio modules and creates an empty `/home/arm_version_file` (without it
`vhd_start.sh` enters the STM32 auto-upgrade branch and never starts the services), and guest evidence is typed into
the vendor's own auto-login root console shell over the serial line.

```sh
cd <report_dir> && python3 poc/emu/vm_poc.py --rootfs _work/rootfs --out _work/emu/final
```
Observed (run of 2026-12-29 05:06:20 +08:00, guest up at 27.8 s):
1. `netstat -lntp` in the guest: `0.0.0.0:5555 LISTEN 357/upgrade`.
2. Steps 1–3: pushes to `poc_cwd.txt` (cwd of the daemon is `/home`), `../home/poc_b05_07_traversal` and the absolute
   path `/etc/poc_b05_07_absolute` were answered with status 3 then 4; each file exists in the guest with the
   attacker's 232 bytes and the attacker's MD5.
3. Step 4 (control): the same content with a wrong client MD5 → status 5 and no file left.
4. Step 5: `srcfilename='x; id > poc_b05_07_cmdin;'` → `/home/poc_b05_07_cmdin` contains `uid=0(root) gid=0(root)`.
5. Steps 6–7: `../dev/poc_plain.img` written to `/dev`, then `../dev/onvif_upgrade_flag` → within 2 s the vendor
   `mtd_upgrade_func` picked up the image, killed every service and rebooted the guest.
![image](image/4_emulation.png)
![image](image/5_emulation.png)

| Claim | Static evidence | Dynamic evidence |
|---|---|---|
| Listener on 0.0.0.0:5555 | `init_tcpsocket` 0x9be8 | `netstat`: `0.0.0.0:5555 357/upgrade` |
| No authentication | nothing read between `accept` 0x1cf84 and `fopen` 0x11370 | bare TCP connect served, status 3 |
| Path is attacker-controlled | `strcat` into empty buffer 0x11088 | `/home/…`, `/etc/…`, `../home/…` written |
| Only check = client MD5 | `memcmp` 0xc424 against request string | status 4 with own MD5, status 5 with a wrong one |
| Command injection | `popen("…md5sum " + path)` 0xc26c | `id` output `uid=0(root)` in the guest |
| Flasher armed through 5555 | `access()` on flag files 0x14a54/0x14a78 | `mtd_upgrade_func` log, `killall`, `reboot: Restarting system` |

Not verified: the actual flash write (the VM has no MTD device, so nothing was erased and the thread reported
"ALL_MTD upgrade succeed" without writing); which image names the flasher accepts on real hardware (its table is
built at start-up from `/proc/mtd`); the other commands (`B`, `Q`, `R`, `U`) and the UDP/multicast paths; other
firmware versions. `emulation_evidence/` holds an earlier recording of the same boot (listener and 401 web reply)
in which port 5555 was not contacted.

## Impact
A network attacker needs only TCP access to port 5555 (no account, no user interaction):
- **Root command execution** and **arbitrary file write as root** — e.g. overwrite `/home/vhd_start.sh` or the web
  credentials for persistence, read `/data/passwd.conf` and the configuration (full C/I/A of the camera).
- **Unsigned firmware flashing / downgrade / bricking**: the attacker supplies both the image and its digest; no
  trust anchor exists on any update path (batch verdict NO_VERIFY).
- **Denial of service**: any `.img` in `/dev` plus the flag file makes the camera kill its services and reboot.

## Suggested Remediation
1. Require mutual authentication for every command on TCP 5555 (per-device credential or token checked before any
   file is written), or disable the listener by default and bind it to a maintenance interface only.
2. Verify an RSA/ECDSA signature of every firmware image against a key stored on the device before anything is
   flashed or activated (daemon and boot loader), and reject downgrades.
3. Canonicalise the destination path and confine it to a dedicated directory; replace `popen()` string
   concatenation with `execve()` of a fixed argv.

## References
- Firmware URL: https://downloads.ptzoptics.com/firmware/ndi-sdi-g2-20x
- Firmware ID: B05-07
- Analysis report: `~/FirmwareUpdateAudit/analysis_batch_05/runs/B05-07/report.md` (verdict NO_VERIFY)
- Files: `/home/upgrade` (init_tcpsocket 0x9be8, waiting 0x1cf14, thread 0x19144, unpack 0xe5ec, 'D' handler
  0x10fd0, md5_verify 0xc198, mtd_upgrade_func 0x148b8), `/home/vhd_start.sh` (daemon start, cwd `/home`)

### Verification notes
Re-verified on 2026-12-29 against the firmware image (re-extracted with jefferson, hash unchanged) by capstone
disassembly and by the emulation above. Corrections to the original analysis report:
- The TCP-5555 `D` handler does not flash anything itself: it stores the file at the client-chosen path and runs
  `md5_verify()`; the erase/write is done by the separate `mtd_upgrade_func` thread once a flag file exists.
- Files are not saved under `/dev/<name>`: the client string is used verbatim (cwd-relative, `../`, absolute). This
  makes the issue an arbitrary file write as root, and it adds the `popen()` command injection — both not in the
  original report.
- The literal `"homefs"` (0x4dfd8) is not the name of the 5555 service; it is only an argument of `strcmp()` at
  0x1cb88 / 0x2a6d0 in a clean-up routine.
- `accept()` at 0x1cf84 runs in the main thread (`waiting()` called at 0x2df64); the per-connection thread starts
  at 0x19144 and the dispatcher is `unpack()` at 0xe5ec. The protocol, described as "not fully reversed", is
  documented above.
