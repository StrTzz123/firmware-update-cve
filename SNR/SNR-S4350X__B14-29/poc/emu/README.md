# Reproducing the emulation (B14-29, SNR-S4350X-24(48)FC_V707R401C008)

All steps run on the server from the `report_dir` (paths below are relative to it). Nothing is
written outside `report_dir/_work/`; delete `_work/` afterwards.

```sh
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_14/snr/SNR-S4350X-24(48)FC_V707R401C008.zip
mkdir -p _work/emu
# 1. unpack (stdlib only): ZIP -> .img -> FIT kernelos gzip -> ARM64 Image -> newc initramfs
python3 -I poc/unpack_fw.py "$FW" _work
#    sha256 _work/Image          78986e9d6a461f75449f4a1cf4c02dd782e70ad5641e864deb73b5e1e48d9b7c
#    sha256 _work/initramfs.cpio 3c9981630554e450c27c5f7e2563a68ccdd62730d1cc8bb33d562e66553d82ae
# 2. build the -initrd overlay (patched /etc/init.sh, lab control unit, helper scripts)
python3 -I poc/emu/console_session.py overlay _work/rootfs _work/emu
# 3. boot the vendor kernel + initramfs and drive the serial console (about 4-5 min under TCG)
python3 -I poc/emu/console_session.py run _work _work/emu \
    e32eb42fd5afe918e08ad1aea90af4a413b4c4c850223a1312ea8872ed29a209
#    -> _work/emu/transcript.txt, console_raw.log (ttyAMA0), ctl_raw.log (ttyAMA1), qemu.stderr
pgrep -a qemu-system | grep B14-29        # must print nothing afterwards
```

What is and is not vendor code in the VM:

| Item | Origin |
|---|---|
| kernel `Image` (Linux 5.4.210, ARM64) + built-in initramfs | vendor, unmodified |
| PID 1 = systemd 247, `serial-getty@ttyAMA0`, `/etc/profile`, `/etc/profile.d/dcn.sh`, `/nos`, `/nos_console`, `/etc/init.d/S50telnet`, busybox | vendor, unmodified |
| `/etc/init.sh` | vendor file, except the two storage blocks (SPI-NOR `/dev/mtdblock3`, `/dev/mtd1`; eMMC `/dev/mmcblk0p1`) replaced by tmpfs mounts - QEMU `virt` has no CN9130 NOR/eMMC and the vendor script otherwise reboots after 5 failed mounts |
| `b14-ctl.service` (`/bin/sh -i` on ttyAMA1) | lab: control channel to list processes / stop `/nos_console` |
| stand-in TCP listener on 127.0.0.1:8686, `/tmp/nos_pid` | lab: `/nos` crashes in QEMU (SIGSEGV, no switch silicon); the vendor `/nos_console` client otherwise loops in `connect()` or takes its "nos exit!" branch (`kill(pid, 0)` check in `sig_ctrl` when its peer is gone) |
| `/b14_telnet_client.py`, `/b14_proc.py` | lab helpers |

`evidence/` holds the logs of the run shown in the README, `evidence_run2/` an earlier run in which
`/nos_console` was never given a peer (wrong stand-in port, 60961 instead of 8686), so it stayed in
its `connect()` loop and the console fell back to the auto-login shell only after it was stopped.

Static disassembly of `/nos_console`: `llvm-objdump -d --no-show-raw-insn --start-address=0x402214
--stop-address=0x4022e8 _work/rootfs/nos_console` (the host `objdump` cannot decode AArch64).
