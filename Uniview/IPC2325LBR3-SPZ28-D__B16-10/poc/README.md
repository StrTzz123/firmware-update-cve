# B16-10 PoC — Uniview IPC2325LBR3-SPZ28-D, unsigned firmware update (CWE-494)

All scripts were run on the server with the iotverify conda env first in `PATH`
(`export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH`). Run Python with `-I`.
The firmware itself is only read; every change is made to copies in `report_dir/_work/` (delete it afterwards).

## Layout

| Path | Purpose |
|---|---|
| `forge_b16_10.py` | attacker side: plant the boot hook in the rootfs tree, `mksquashfs` it to `Program.tampered.bin`, write `VERSION.forged` (vendor file with the `program.bin` MD5 replaced) |
| `rootfs_hook/S99b1610poc.sh` | the file planted at `/etc/init.d/` (executed by the vendor `rcS` at boot, as root) |
| `strings_off.py`, `armdis.py` | stdlib/capstone helpers: strings with file offsets, Thumb-2 disassembly with resolved `movw/movt` strings, code cross references |
| `static_evidence.sh` | prints the static evidence transcript from the unzipped package (`emu/evidence/static_evidence.txt`) |
| `emu/build_poc.sh` | forge + repack + build the two initramfs images from `<work>/image` and `<work>/outer` |
| `emu/gen_adds.py` | lab file list for the initramfs and the two store-mode zips served by the stand-in cloud |
| `emu/make_initramfs.py` | newc initramfs from an extracted userland plus lab files (vendor ELFs untouched; `etc/inittab` gets one appended line) |
| `emu/run_vm.py` | boots one `qemu-system-arm -M virt` VM, logs the serial console, always terminates the VM (`--net` adds the virtio NIC) |
| `emu/netns_run.sh`, `emu/fake_cloud.py` | loopback-only network namespace (`unshare -Urn`) with a stand-in for `ezcloud.uniview.com` on 127.0.0.1:80 that logs each request |
| `emu/guest/*.sh`, `emu/guest/hosts` | guest side: `init.sh` (rdinit), `poc.sh` (tests A-G), `poc_boot.sh` (boot #2), `reboot.sh` (shim), hosts entry |
| `emu/run_all.sh` | everything in sequence: build, boot #1 (tests), boot #2 (accepted image boots) |
| `emu/evidence/` | raw captures of the final run (2026-12-29 02:46-02:48 CST) |
| `make_shots.py` | renders `image/1.png` .. `image/5_emulation.png` from the real artifacts via `tools/shot/shot.py` |

## Run

```sh
FW=$HOME/FirmwareUpdateAudit/downloads/batch_16/uniview/IPC_D1202-B0007P72D1904C82.zip
mkdir _work && cd _work && 7z x -oouter "$FW" && (umask 0; unsquashfs -d image outer/program.bin) && \
  unsquashfs -d rootfs outer/program.bin && cd ..
bash poc/emu/run_all.sh                 # ~2.5 min, one VM at a time
python3 -I poc/make_shots.py "$PWD"
rm -rf _work
```

## What the guest driver does (`emu/guest/poc.sh`)

| Test | Staged in `/tmp/update` | Guest command | Observed |
|---|---|---|---|
| A | vendor `VERSION`, `uimage.bin`, `program.bin` | `update -tftp 0.0.0.0 all -f -nf` | `Program.bin chkSum OK` x2, `flashwrite /tmp/update/uimage.bin /dev/mtd_kernel ...` attempted, exit 0 |
| B | modified `program.bin`, vendor `VERSION` | same | `Program.bin chkSum Fail`, `program checksum fail`, exit 1 |
| C | modified `program.bin`, `VERSION` with the new MD5 | same | `Program.bin chkSum OK` x2, flash stage reached, exit 0 |
| D | as C | `update -tftp 0.0.0.0 program.bin -f -nf` | `flashwrite /tmp/update/program.bin /dev/mtd_program ...` attempted, exit 0 |
| F | nothing | `/program/bin/update_http http://ezcloud.uniview.com/B16-10/update_http.zip /tmp/update/update_http.zip`, BusyBox `unzip`, then the verbatim `sdk_update` command `update -tftp 0.0.0.0 all -f -nf 1>>/var/log/update.log 2>&1` | plain `GET` seen by the stand-in server, 15076853 bytes, `chkSum OK`, flash stage, exit 0 |
| G | nothing | `update -http http://ezcloud.uniview.com/B16-10/update_stale.zip all -f` | zip with the modified image and the *stale* vendor `VERSION`: no checksum line, `flashwrite ...` attempted, exit 0 |

Boot #2 uses the initramfs built from `Program.tampered.bin` re-extracted with `unsquashfs`: the vendor
`rcS` runs the planted script and prints `B16-10-POC-HOOK: running as uid 0 (0 = root)`.

## Limits of the emulation
- The harness kernel has no MTD map driver: `/dev/mtd_program` and `/dev/mtd_kernel` do not exist, so the
  vendor `flashwrite` fails after being invoked ("Is a directory"). The flash write itself is not emulated.
- `mwareserver` (Web UI, EzCloud polling) does not start without the board driver (`/dev/manuparse`), see
  `emulation_evidence/`. The cloud's "new version" answer is therefore replaced by serving the zip directly;
  the downloader, the unpack step and the updater command are the vendor's own.
- The `unzip` step in test F was done with the BusyBox applet of the image; which component performs it on a
  real device was not traced.
- Lab additions inside the guest: `/lab/*` scripts, one `inittab` line, `/etc/hosts` (absent in the firmware),
  a `reboot` shim first in `PATH` of the driver so that the VM survives between tests.
