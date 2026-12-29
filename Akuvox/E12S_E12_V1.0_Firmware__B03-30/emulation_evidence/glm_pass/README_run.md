# B03-30 · emulation pass for the CVE report (2026-12-29, local time 03:30–04:02 CST)

Purpose of this pass: the earlier full-system run in `../README_run.md` proved that the vendor userland boots and
serves its web UI, but never exercised the update path. The runs below drive the **unmodified vendor updater**
(`appfs:/bin/upgradetool`, sha256 `fe877c6915fca26168acbb312b5d1a01a7ef7465ced7b3016e18f23fecf7fc55`) on a
forged image. Scripts as used are in `poc/` of the report; nothing here touched a real device.

## Test images (built with `poc/forge.py`)

| image | sha256 | meaning |
|---|---|---|
| `12.30.2.102.rom` (vendor) | `c49d69cd8036c2b320d936e19b4fd1e109557843d3fc6e3f771acfa9591f55c8` | baseline |
| `forged.rom` | `c210e0e2c816448571aba7fffa22366fda9ea9c3d2e8aa3adc8d7432c962d6e7` | appfs partition rebuilt with three injected lines in `scripts/app.sh`; `TAPR[4].size`, `rom_size`, body XOR and header XOR updated |
| `tampered_body.rom` | `f06ad9ce38a0294fadc2393a8771fb9b48d637c051c95ee73991c5a401e0717a` | same body, body XOR left at the vendor value (header XOR consistent) |
| `tampered.rom` | `80fc38332ab264f5d6627c892839966ce37e78b82d1023d5ec1909f8797971af` | same body, both stored XOR values left as in the vendor image |

## Level 1 — full-system QEMU (mipsel)

`qemu-system-mipsel -M malta -cpu 24Kf -m 384 -nodefaults -no-reboot -serial file:console.log -serial file:lab.log
-kernel ~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta -initrd guest.cpio -append 'console=ttyS0,115200
rdinit=/lab/start rootfstype=ramfs panic=-1 loglevel=7' -netdev user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24
-device pcnet,netdev=lan,mac=52:54:00:03:30:01` (`qemu-argv.txt` in each run directory; exact argv per run).
`guest.cpio` = vendor rootfs + appfs as `/app` + `/lab/{start,test,bootcheck,fake_mtd}` + the image under test.
`/lab/start` mounts proc, loads the PCnet modules, binds `/etc` and `/app` read-only, starts the test runner on
ttyS1 and `exec`s the vendor `/sbin/init`. One VM at a time; every VM was stopped or rebooted itself before the
next one started.

The emulated kernel has no MTD, so `/proc/mtd` does not exist and the updater crashes before checking
(`OnUpdatePartitionInfo fail` + SIGSEGV, seen in two preliminary boots). The updater is therefore started in
`chroot /tmp/jail /app/bin/upgradetool /lab/<image>`, where `/tmp/jail` is a bind of the guest root (+ `/app`,
`/dev`) whose `/proc` is a private tmpfs holding a stand-in `mtd` (partition table taken from the u-boot
`mtdparts` string) and copies of `stat cpuinfo uptime meminfo`. No `/dev/mtd*` node exists anywhere in the guest.

| run (`l1/…`) | image | result (from `lab.log` / `console.log`) |
|---|---|---|
| `00_orig_upgradetool` | vendor | lighttpd 80/443 + fcgi up at 17 s; `check sum` → `check process_type` → 5 partitions → `open /dev/mtd0/2/3/4/5 fail` (erase and write attempt each) → `rebooted ..` → `reboot: Restarting system` at 28.9 s (VM exit) |
| `01_forged_upgradetool` | forged.rom (md5 `2d309552f184a81fb65f358d47eb2c1f`) | identical to the vendor run; `partition_id:5 … partition_size:9416704` is the attacker-built appfs; reboot at 28.1 s |
| `02_tampered_body_upgradetool` | tampered_body.rom (md5 `ce1aeda0f07ee21652dc02631ebd5163`) | `nRomCheckSum:0x2eb22365 old:0x7e04c8d3`, no partition list, no flash attempt; caller runs `reboot -f` → restart at 24.7 s |
| `03_boot_forged_appfs` | boot with the forged appfs tree as `/app` | normal boot (lighttpd 80/443, fcgiserver 9000); console line 158: `LAB-B03-30 FORGED-APPFS: line from the attacker-built partition executed (uid 0, uptime 8s)`; `/tmp/lab_forged_appfs` exists; VM stopped by the driver after 150 s |

Noise in the raw logs: the vendor logger repeats `connect N failed` (no log daemon socket in the chroot) and
`open /proc/misc0/led_* fail` (no LED driver). They are untouched in the archived logs; the screenshots in
`image/` filter them with the grep shown in the image header.

## Level 2 — qemu-user (mipsel)

`ROOTFS=<squashfs #4> APP=<squashfs #5> poc/emu/l2_run.sh <rom> <log>` = `bwrap --die-with-parent --ro-bind
<rootfs> / --ro-bind <app> /app --dev /dev --ro-bind /proc /proc --ro-bind <fake_mtd> /proc/mtd --tmpfs /tmp
--ro-bind /usr/bin/qemu-mipsel /tmp/qemu --ro-bind <rom> /tmp/poc.rom --chdir / --unshare-net --unshare-ipc --
/tmp/qemu -cpu 24Kf /app/bin/upgradetool /tmp/poc.rom` (45 s timeout). `system()` inside qemu-user cannot
exec the guest `/bin/sh`, so the flash stage only reports the failed `open /dev/mtdN` and then loops on `reboot`.

| log (`l2/…`) | result | exit |
|---|---|---|
| `orig.log` | accepted, flash stage (`open /dev/mtd0..5 fail`), `rebooted ..` | 124 (timeout) |
| `forged.log` | accepted, same path, `partition_id:5 … partition_size:9416704` | 124 (timeout) |
| `tampered_body.log` | `nRomCheckSum:0x2eb22365 old:0x7e04c8d3` | 0 |
| `tampered.log` | `nCheckSum Fail 84EBFE1 calc:84E4FE1` | 0 |

`host/poc_recheck_from_poc_dir.txt` is a second execution of the packaged `poc/` scripts (forge is reproducible,
L2 forged/tampered and L1 forged repeat the results above).

## Limits

- No flash is emulated: the erase/write ioctls and the boot from the written partitions were not exercised. The
  forged-content execution was shown by booting the forged appfs tree as `/app`, not from NOR.
- `/app/bin/upgrader` (dynamic, reads the image from SysV shared memory; the program the Web servlet, `autop`
  and `dclient` launch) was not executed; `upgradetool` file mode was used. Both binaries carry the same check
  code and strings (static), but this equivalence is a static conclusion.
- The Web upload, Autoprovision download and cloud push paths were not driven.
- Vendor kernel (3.10.14, Ingenic T30) and hardware drivers are not emulated (Debian 4.19 Malta kernel).
- A timed-out qemu-user run leaves the updater's SysV semaphore (key 0x0000c002) in the host IPC namespace and
  later runs fail with `lock upgrader_process failed`; the harness now uses `bwrap --unshare-ipc`, and the one
  semaphore created during this pass was removed (`ipcs -s` shows no key 0x0000c002 afterwards).
