# B02-08 PoC — Victron Cerbo GX, Venus OS v2.94 (build 20230412212730)

Benign proof-of-concept: it plants marker files only. It was run exclusively inside QEMU on the
analysis server; no real device was touched.

## What is shown

| # | Finding | Mechanism | Emulation |
|---|---|---|---|
| 1 | `/etc/init.d/update-data.sh` runs `rc/pre-hook.sh` and `rc/post-hook.sh` of a `venus-data.tar.gz` found on automounted removable media with `sh`, as root, and unpacks the archive over `/data` | full system: vendor kernel + vendor `/sbin/init` + vendor udev rules boot with an emulated USB stick attached |
| 2 | `/usr/bin/swupdate` (v2016.10.0 build without signature support) installs any `.swu` whose `sw-description` is not signed and declares no hash | user mode: the vendor `swupdate` under `qemu-arm` installs a forged `.swu` |

## Files

```
run.sh                 complete run: extract -> build media -> full-system boot -> swupdate (user mode)
extract.sh             unpack the vendor .swu with cpio / gzip / debugfs (read-only on the firmware)
build_poc.sh           emulated eMMC (card.img: A/B rootfs = vendor image bytes, /data) + USB stick (usb.img) + DTB
build_card.py          1 GiB eMMC image, MBR layout p2/p3/p5 as used by the firmware's fstab and sw-description
h3-poc.py              device tree for QEMU `-M orangepi-pc` (adds the EHCI controller used by the USB stick)
make_venus_data.py     builds venus-data.tar.gz: rc/pre-hook.sh, rc/post-hook.sh, poc-unpacked-marker.txt
poc_vm.py              starts ONE qemu-system-arm, waits for the PoC markers, always terminates the VM
poc-observe.sh         lab observer on the second serial port (started through the firmware's own /data/rcS.local hook)
poc-rcS.local.sh       -> becomes /data/rcS.local (instrumentation only, not part of the attack)
l2_run.sh              finding 2: forge the .swu, run the vendor swupdate, verify the written bytes, tamper control
l2_make_swu.py         writes sw-description + attacker-rootfs.ext4.gz (plain reference copy kept outside the package)
l2_tamper.py           flips one payload byte without touching the archive check field (negative control)
cpio_list.py           lists .swu members with the container check field vs. the real byte sum
evidence/              raw logs of the recorded run and the verbatim excerpts used for the screenshots
```

## Run

```sh
# <scratch> must be an empty directory with ~2 GB free (everything is written there)
bash poc/emu/run.sh <scratch> /path/to/venus-swu-cerbosgx-20230412212730-v2.94.swu
```

Tools: `qemu-system-arm` and `qemu-arm` 10.2.1, GNU cpio, gzip, `debugfs`, `mkfs.ext4`, `bwrap`, python3.
One VM is started at a time and is terminated by `poc_vm.py`; results:

- `<scratch>/run-poc/console.log` — serial console (kernel + init messages), contains `Updating /data with /media/sda/venus-data.tar.gz`
- `<scratch>/run-poc/guest.log` — observer output: `id` of the hook, its parent chain, files written under `/data`
- `<scratch>/l2/transcript.txt` — `swupdate` output for the forged package, the byte comparison, the tamper control

The full-system part takes about 2.5–3 minutes (153–154 s wall clock), the user-mode part a few seconds.

## On a real device (not performed)

1. Format a USB stick or microSD card (any filesystem the firmware automounts).
2. Put `venus-data.tar.gz` in its root: `tar czf venus-data.tar.gz rc poc-unpacked-marker.txt` with
   `rc/pre-hook.sh` and `rc/post-hook.sh` from `make_venus_data.py` (replace the marker writes by the
   payload of your choice).
3. Insert the medium and boot (or reboot) the Cerbo GX. No credentials and no confirmation are needed:
   `rc5.d/S30update-data.sh` runs at every boot and also waits 30 s for a medium to appear.
4. The scripts run as root; anything left in `/data/rcS.local`, `/data/rc.local` or `/data/initscript`
   is executed by `/etc/init.d/custom-rc-early.sh` / `custom-rc-late.sh` at every following boot.
