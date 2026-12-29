#!/bin/bash
# Host-side replay of the B13-08 upgrade PoC (server manakaao, one VM at a time). ~10 min incl. the QEMU build.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
RD=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/NETGEAR/ProSAFE_FVS336Gv3__B13-08
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_13/netgear/fvs336gv3_v4.3.3-6.zip
echo "529fb53ea126274d47c3af90eb7a7f6a7eb38907675f3fd69344cfb8bda2699b  $FW" | sha256sum -c -
bash "$RD/poc/emu/build_qemu.sh"                                   # Debian Malta kernel + patched qemu-system-mips64 -> _work/emu
mkdir -p "$RD/_work/root" && cd "$RD/_work/root"
unzip -o -q "$FW" -d . && tail -c +65 fvs336gv3_v4.3.3-6.img > root.cramfs
python3 "$RD/poc/emu/prepare_rootfs.py" "$RD/_work/root"           # base initramfs + CramFS -> _work/root/rootfs
python3 "$RD/poc/emu/pack_guest.py"                                # -> _work/emu/guest.cpio
python3 "$RD/poc/emu/vm.py" "$RD/_work/emu/run" "$RD/_work/emu/lab.pipe" &   # boots the guest, root shell on 2nd serial port
FIFO=$RD/_work/emu/lab.pipe
sleep 75
echo 'netstat -lntp | grep -E ":443|:80 "; cat /proc/mtd' > "$FIFO"; sleep 3
echo "@file $RD/poc/emu/poc_firmware_upgrade.sh" > "$FIFO"; sleep 60   # the PoC, output in _work/emu/run/ttyS1.log
echo '@quit' > "$FIFO"; wait
cat "$RD/_work/emu/run/ttyS1.log" | tr -d '\r'
