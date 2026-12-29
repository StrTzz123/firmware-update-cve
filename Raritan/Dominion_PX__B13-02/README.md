# Raritan Dominion PX — reported IPMI default credentials (`admin/admin`) traced to an unused sample file; RMCP+ listener bound on all interfaces by default

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) — reported issue **not confirmed**; filed for review (status `needs_review`) |
| CWE | CWE-1392 (Use of Default Credentials) — as reported; not confirmed (the cited configuration file is not used by any code) |
| CVSS 3.1 | Not scored — the reported unauthenticated chain does not hold on the verified evidence (see Impact) |
| Affected firmware | PX-1.5.13-11595.zip → `PX-1.5.13-11595-WUB.bin` (PX v1.5.13 build 11595, LARA image) |
| SHA-256 | 0fb17eae66b4e4cef3ca1d4e0c9dafec71652e0b168450a93617f2fd1b5ee996 (zip); b586971b6e2dd2b865a3cbc996ff4cf3b199f0f031826857c84dbaaae64b6d85 (.bin) |
| Vendor | Raritan (Legrand) |
| Firmware ID | B13-02 |
| Report date | 2026-12-29 |

## Summary

The batch analysis of this firmware reported that the Dominion PX ships IPMI-over-LAN accounts
`admin/admin`, `operator/operator` and `user/user` plus an anonymous administrator account allowed to
use "none" authentication, citing the factory file `appfs.tgz:etc/ipmi_lan.conf`. Because the OEM
firmware upload/flash commands of the same IPMI stack lead to an update chain that only checks a
self-embedded MD5, this was filed as an unauthenticated network → persistent root chain (CWE-1392).

Re-verification against the real image does **not** confirm that evidence. `etc/ipmi_lan.conf` is a
leftover OpenIPMI `lanserv` sample file: nothing in the firmware opens it, and none of its parser
keywords exist in any binary. The shipped LAN server resolves IPMI users through the device user
database (`pp_um`), with per-channel parameters stored in the configuration
(`user[%u].ipmi.channel[%u].*`). Full-system QEMU emulation of the vendor userland shows that the
RMCP+ listener is bound on `0.0.0.0:623` in the factory configuration and processes packets arriving
through the network interface, an RMCP presence ping sent inside the guest is answered with a real
presence pong by `libpp_bmc_lanserv`, but the probe's RMCP+ session exchange was rejected by the
vendor parser (payload size), so acceptance or rejection of the listed accounts could not be observed
dynamically. The finding is therefore filed as
`needs_review` rather than as a confirmed CVE; the earlier "needs dynamic confirmation of the UDP/623
binding" precondition is answered (it is bound on all interfaces), the credential claim is not.

## Vulnerability Details

### What the original report relied on

`appfs.tgz` (264 entries, inside the gzip/tar rootfs partition at image offset `0x40170`) is extracted
to `/` on every boot by `/etc/rc.sysinit` lines 13-20, which installs `/etc/ipmi_lan.conf`:

![image](image/1.png)

Lines 12-15 read exactly as the report quoted them. The file is byte-identical in layout to the
sample `ipmi_lan.conf` of the OpenIPMI `lanserv` user-space RMCP server (`#addr`, `priv_limit`,
`allowed_auths_*`, `chan_id`, `user` lines).

### Why it is not the live configuration

Verified read-only on the extracted rootfs (server commands in `poc/verify_static.sh`, outputs below):

![image](image/2.png)

1. No file in the whole image contains the string `ipmi_lan.conf`; no ELF under `lib/`, `bin/`,
   `sbin/` contains `allowed_auths`, `priv_limit` or `chan_id`. A parser for that file does not exist
   in the firmware.
2. The RMCP/RMCP+ server is `lib/libpp_bmc_lanserv.so.1.0` (source names `rmcp.c`, `lan_serv.c`,
   `lan_ipmi15.c`, `lan_ipmi20.c`, `lan_cipher.c`, `lan_cmds.c`, `lan_dev_conf.c`; config key
   `bmc.lan.port`). It reads its settings through `pp_cfg_get*` and hands IPMI commands to
   `lib/libpp_bmc_core.so.1.0` (`pp_bmc_core_handle_msg`).
3. `libpp_bmc_core.so.1.0` takes accounts and passwords from the user manager: it imports
   `pp_um_get_all_users`, `pp_um_user_get_password`, `pp_um_user_get_permission`,
   `pp_um_user_is_enabled`, `pp_um_user_get_uid`. IPMI parameters are configuration keys
   `user[%u].ipmi_uid`, `user[%u].ipmi.channel[%u].priv_level`, `.callback_only`, `.link_auth`,
   `.msg_enabled` and `bmc.channel_access[%u].authentication_type_enable[%s]` (schema in
   `etc/types_n_configs.cdl`, structs `ipmiuserparams`, `ipmi_channel_config`).
   `libpp_ipmi.so.1.0` is the IPMI *client* library (PEF alerting), not the server.

Consequences for the original issue list:

- Issue 2 as written ("factory accounts admin/admin, operator/operator, user/user; anonymous admin
  with none auth") has no code path behind it: the quoted lines are inert data.
- Issue 1 (unsigned update chain, self-embedded MD5 in `libpp_firmware.so.1.0`) was re-checked only
  at the image level and holds (MD5 of `file[16:]` equals the 16-byte header), but every entry point
  (Web UI session, IPMI OEM commands, serial U-Boot menu) requires a device account or physical
  access. Without Issue 2 there is no unauthenticated path to it.

## Proof of Concept

Static verification (read-only, stdlib only, no firmware code executed on the host):

```sh
python3 poc/extract.py PX-1.5.13-11595.zip <out>      # zip -> LARA image -> rootfs (+ appfs.tgz)
bash poc/verify_static.sh <out>/rootfs                 # the greps / readelf shown in image 2
```

Dynamic check of the IPMI listener (lab VM only, never a real device):

```sh
python3 poc/emu_vm_ipmi.py PX-1.5.13-11595.zip <work> <out> 215 poc/guest-init-goprobe.sh
# boots the vendor userland, runs poc/rmcp_probe_guest.go (cross-compiled, inside the guest)
# against 127.0.0.1:623 / 192.168.77.10:623 and logs the transcript on the serial console
```

`poc/rmcp_probe.py` is the host-side variant of the same RMCP+ credential test (presence ping, Open
Session Request with cipher suite 3, RAKP Message 1 keyed with the password under test).

## Emulation Verification

Level: **full_system** (QEMU `virt`, Cortex-A15 TCG, 512 MiB; unmodified vendor `/bin/init`, SysV
runlevel 3, vendor `eric` daemon with its own `libpp_bmc_lanserv`/`libpp_bmc_core`). The vendor
2.6.23.1 kernel targets a Faraday KIRA100 board that QEMU cannot emulate, so the lab kernel from the
earlier Codex run (`emulation_evidence/runtime/zImage`, Linux 6.6.166 with OABI_COMPAT,
COMPAT_32BIT_TIME, PL031) is used; no vendor ELF is patched. The stock `emu_boot_probe.py` returns
`NoWebDaemon` for this `armel`/uClibc image (`emulation_evidence/boot.json`), which is why the
manual boot path is used.

| Check | Evidence (real captured output) | Result |
|---|---|---|
| Vendor userland boots, e-RIC starts | `INIT: Entering runlevel: 3`, `e-RIC server started.`, HTTP `302` from `GoAhead-Webs` | ok |
| RMCP listener in factory config | guest `netstat -lntu`: `udp 0 0 0.0.0.0:623`, socket owned by `eric` ("bmc thread") | bound on all interfaces |
| RMCP handler sees network packets | console: `[LAN] ASF: no IANA msg` (`libpp_bmc_lanserv`, `rmcp.c:126`) for each ping forwarded from the host into `eth0` | reachable |
| RMCP answers without configuration | in-guest probe: `ASF presence ping -> presence pong` (28-byte pong from `libpp_bmc_lanserv`) | confirmed |
| RMCP+ credential test | `[LAN] IPMIv20 message with incorrect payload size - ignored` (`lan_ipmi20.c:214`) for the probe's Open Session Request; every test times out | not verified |

Runs of this pass (scripts in `poc/`, raw captures in `emulation_evidence/glm_ipmi_rerun/`):

```sh
# 1. boot, vendor userland unmodified, e-RIC started (6 boots, same result each time)
python3 poc/emu_vm_ipmi.py PX-1.5.13-11595.zip <work> <out> 215 poc/guest-init-goprobe.sh
#    qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M -kernel <lab zImage 6.6.166>
#      -initrd <vendor rootfs as RAM initramfs> -append "rdinit=/lab/start ..." -nic user,restrict=on
# 2. from the host: RMCP presence ping through the slirp forward hostfwd=udp:127.0.0.1:<p>-192.168.77.10:623
python3 poc/rmcp_probe.py 127.0.0.1 <p> --ping-only
# 3. inside the guest (static ARMv7 build of poc/rmcp_probe_guest.go)
/lab/rmcpprobe -target 127.0.0.1:623 -t 20s      # presence ping, Open Session, RAKP 1 per credential
```

Observed: the guest reaches runlevel 3 and logs `e-RIC server started.`; `netstat -lntu` shows
`udp 0 0 0.0.0.0:623` in every snapshot; a ping forwarded from the host into `eth0` is logged by
`rmcp.c:126` (`[LAN] ASF: no IANA msg` when the probe still had the wrong IANA byte order, a reply
emitted once fixed — guest `OutDatagrams` 0 → 4 for four pings); from inside the guest the vendor
server returns a 28-byte presence pong (`...000011be 40000010 be110000 ...`). The RMCP+ Open Session
Request of the probe is classified as IPMI 2.0 but dropped with
`[LAN] IPMIv20 message with incorrect payload size - ignored` (`lan_ipmi20.c:214`), so no RAKP
Message 2 status code was obtained for `admin/admin`, `admin/raritan`, `operator/operator`,
`user/user` or the empty user name: **the credential behaviour is not dynamically verified**. The
pong's capability byte is `0x10` (bit 6 "RMCP+ supported" not set as decoded by the probe).
Replies to host-originated packets were never delivered back through the slirp UDP forward (the
guest counts them as sent), which is why the probe was moved into the guest.

![image](image/3_emulation.png)

Not verified in emulation: the actual OEM firmware upload/flash commands over IPMI (they need a
working session plus flash devices that the lab VM does not have), and the Web UI login (the device
redirects HTTP to HTTPS with a TLS version the host curl refuses).

## Impact

As reported — an unauthenticated adjacent attacker obtains persistent root through hidden IPMI
default accounts — **the impact does not stand on the verified evidence**: the quoted accounts come
from a file no code reads, and the IPMI LAN server authenticates against device accounts that an
operator configures.

What remains true after verification:

- IPMI over LAN is enabled and bound on all interfaces (`0.0.0.0:623`) in the factory configuration;
  any host that can reach UDP/623 can talk RMCP to the BMC emulator (confirmed in emulation).
- IPMI users are the device users. On a device whose factory `admin` password was never changed, the
  same credential is expected to work over IPMI (not verified dynamically here); from an
  administrator-level IPMI session the OEM firmware upload/flash commands reach the unsigned update
  chain (Issue 1: U-Boot, kernel and rootfs replaced with only a self-embedded MD5 check).
- `etc/ipmi_lan.conf` misstates the product's credential model and will keep producing false
  audit findings.

Whether the factory `admin` password reuse across services qualifies for a CVE is a judgement call
left to the reviewer; the hidden-accounts claim of the original report should be withdrawn.

## Suggested Remediation

1. Remove `etc/ipmi_lan.conf` from `appfs.tgz`; it documents accounts that do not exist and
   misleads auditors and customers.
2. Make IPMI over LAN opt-in (or bound to a configured address) instead of enabled and listening on
   `0.0.0.0:623` on an unconfigured device; force a change of the factory `admin` password.
3. Sign firmware images and verify the signature in `pp_firmware_erla_validate` before
   `pp_firmware_erla_update` flashes U-Boot and the rootfs (Issue 1, independent of this report).

## References

- Firmware URL: https://d3b2us605ptvk2.cloudfront.net/download/PX/v1.5.13/PX-1.5.13-11595.zip
- Firmware ID: B13-02
- OpenIPMI `lanserv` sample configuration (format reference for `ipmi_lan.conf`)
- IPMI 2.0 specification, RMCP+ / RAKP (sections 13)

## Verification notes

- Re-extracted the original zip (sha256 matches the queue entry) with Python stdlib only
  (`poc/extract.py`); LARA header MD5 and gzip boundaries match the earlier report.
- Confirmed: `etc/ipmi_lan.conf` lines 1, 5-8, 12-15 are quoted correctly; the file is shipped by
  `appfs.tgz` and installed by `rc.sysinit` lines 13-20.
- Correction: the file is never read by any code. `libpp_bmc_lanserv.so.1.0` does not call
  `pp_bmc_lanserv_init` "unconditionally from `pp_bmc_fw_update_init` at 0x9ba0" as a firmware-update
  hook; the LAN channel is started as a BMC device (`[LAN] channel initialized`, `lan_serv.c:211`).
  IPMI users come from `pp_um`, not from this file.
- Correction: `libpp_ipmi.so.1.0` strings quoted in the earlier analysis (`ipmi_lanplus_rakp1`,
  "NULL user name not enabled") belong to the IPMI client library, not the LAN server.
- Emulation evidence: earlier Codex run in `emulation_evidence/` (boot, `netstat.txt`, HTTP probes);
  this pass re-ran the boot six times and added RMCP probes (`emulation_evidence/glm_ipmi_rerun/`).
  Note: the `lan_ipmi20.c:214` (`incorrect payload size`) drop observed during probing reflects a framing/length mismatch in the custom RMCP+ test probe rather than disabled RMCP+ support on the BMC, so RAKP credential acceptance remains dynamically unverified (`status: needs_review`).
