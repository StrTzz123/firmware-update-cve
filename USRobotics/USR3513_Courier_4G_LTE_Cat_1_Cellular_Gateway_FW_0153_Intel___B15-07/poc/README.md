# PoC — USRobotics USR3513 (FW 0153): unsigned firmware update behind default credentials

Vendor code exercised (unmodified): `/www/pages/cgi-bin/upload.py` → `/etc/custscripts/firmup_mon.sh`
→ `/etc/custscripts/writefw.sh` → GRUB boots the new kernel / rootfs from the SD card.

| File | Purpose |
|---|---|
| `build_poc_fw.py` | builds `poc_fw.zip`: the genuine vendor ZIP with one systemd unit added to the ext3 image (`debugfs -w`); the other four members stay byte-identical |
| `b1507-poc-marker.service` | the planted unit: logs a line and writes `/media/realroot/POC_MARKER.txt` as root at boot |
| `poc_upload.py` | attacker-side client: login checks with the default credentials + multipart `POST /cgi-bin/upload.py` (Python 3 stdlib only, HTTP or HTTPS) |
| `emu/reproduce.sh` | end-to-end QEMU reproduction (unpack → build → stage 1 → read SD card → stage 2) |
| `emu/run_vm.sh`, `emu/make_sd.py`, `emu/make_initrd.py`, `emu/observe1.sh`, `emu/observe2.sh`, `emu/b1507-observe.service` | lab harness: FAT32 SD card image, vendor initramfs extended by `/init-lab` (installs a transient observation unit in `/run`), QEMU start/stop |
| `emu/extract_sd.py`, `emu/unzip_fw.py` | read evidence back from the SD card image; unpack the vendor ZIP |
| `emu/make_shots.py`, `emu/emu_shots.py`, `shots/*.json` | render the report screenshots (specs embed the exact excerpts) |

## 1. Build the crafted package

```sh
python3 -I build_poc_fw.py USR3513-0153-1640326108.zip b1507-poc-marker.service /tmp/b1507 /tmp/b1507/poc_fw.zip
```
Output of the documented run (`emulation_evidence/poc_run/build_poc_fw.txt`): vendor image SHA-256
`d1108d97e64276098f1354e35637b286c515993088a6efee212432a21b57a8c0`, crafted image
`76e1949fd2ed2106f76b63582a9cdc69c19753b0f71f74014d35eaf878ec393a`, `poc_fw.zip` 62,614,158 bytes.
The image hash is not reproducible across builds (debugfs stamps the new inode with the current
time), so compare against the value the script prints.

## 2. Reproduce in QEMU (no hardware needed, ~20 minutes with TCG)

```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH     # python3, 7z, cpio; also needs qemu-system-i386, debugfs
bash emu/reproduce.sh USR3513-0153-1640326108.zip /tmp/b1507/run /tmp/b1507/evidence
```
Needs a free loopback port 18057 (override with `PORT=`) and about 2.5 GiB in the work directory.
One QEMU VM is started at a time and stopped at the end. The vendor `dosfsck` alone takes about
8.5 minutes inside the emulated device, so stage 1 needs roughly 15 minutes.

What is emulated and what is not:

- QEMU 10.2.1 `qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 1024 -smp 1 -no-reboot` loads
  the **vendor** `bzImage` and the **vendor** initramfs (plus the lab unit), the rootfs is the
  **vendor** `image-lspeed-quark.ext3` on an emulated SD card (`sdhci-pci` + `sd-card`, FAT32 image
  built from the five package files), the NIC is `usb-net` attached to the firmware's `br0`
  (`192.168.10.250`), forwarded to `127.0.0.1:18057`. The PoC reaches the device only through this
  HTTP port, like a LAN client would.
- The lab unit (`observe1.sh` stage 1, `observe2.sh` stage 2) only observes: it attaches the NIC to
  the bridge, copies a few config files to the SD card, mirrors the updater log to the kernel log
  and switches the VM off in stage 2. No firmware script or binary is modified.
- Not emulated: GRUB and the Quark EDKII firmware (stage 2 loads `bzImage` and the initramfs that
  were read back from the updated card, i.e. the files of the `default 2` GRUB entry), the board
  GPIO/modem services, HTTPS (port 80 of the same lighttpd is used).

Expected results: `stage1_http_poc.txt` ends with `no-credentials=401, wrong-password=401,
default-credentials=200` and `< 200` for the upload; `stage1_extract.log` lists
`/media/realroot/image-lspeed-quark.ext3` with the crafted image hash; stage 2 prints
`Starting B15-07 PoC marker ...`, `Result=success ExecMainStatus=0`, and `run2/sd/POC_MARKER.txt`
contains `B15-07 POC MARKER: attacker-supplied firmware booted on ...`.

Notes from the documented run (`emulation_evidence/poc_run/`): stage 1 there was driven in two
steps on the same booted VM — `run_vm.sh` booted the device, and `poc_upload.py` was started by
hand after the first client version sent a duplicate `Host` header (lighttpd answered `400`). The
`bootp1` backup-slot copy does not take place on a card built from the stock layout (the directory
does not exist; `writefw.sh` neither creates it nor checks `cp`), the main slot is overwritten.
A second run of `reproduce.sh` as a single command (2026-12-28 17:16-17:35 UTC, exit 0) reproduced
everything with the same results (`emulation_evidence/poc_run/rerun/`).

## 3. Against a real device (authorized lab only)

```sh
python3 poc_upload.py --host 192.168.10.250 --https --insecure --firmware poc_fw.zip
# add --check-only to stop after the three login requests (nothing is uploaded)
```
The device reboots after the upgrade; afterwards `POC_MARKER.txt` is on its SD card. The unit is
harmless (it only writes one file), but any other change to the ext3 image is installed the same way.
