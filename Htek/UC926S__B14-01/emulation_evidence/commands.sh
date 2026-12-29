#!/bin/sh
# Commands actually executed on the Tsinghua server for B14-01.
# R = /home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC926S__B14-01
# The extraction of 926/fw926.rom, the SquashFS (unsquashfs) and the UBIFS rootfs (ubireader, after restoring
# the node magic 31 18 10 06 -> "UBI#") was done by the interrupted earlier run; its logs were not kept.
# All regular files of the extracted rootfs were made executable (the extractor drops the mode bits).

set -e
R=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC926S__B14-01
W=$R/_work
V=$W/ubifs_out/usr/bin/voip

# --- static evidence
sha256sum ~/FirmwareUpdateAudit/downloads/batch_14/htek/fw926_2.42.6.7.123_20260306.zip $W/926/fw926.rom $V
readelf -h $V
readelf -lW $V
llvm-objdump -d $V > $W/evidence/voip_full.dis
strings -t x $V | grep -E "^ *[0-9a-f]+ /[A-Za-z_*]+$"
strings -a $V | grep -iE "rsa|ecdsa|ed25519|signature|sha256|sha1|md5|verify|public key" | sort | uniq -c | sort -rn | head -40
python3 -I $W/evidence/mkev.py            # writes ev1..ev5

# --- emulation (run from ~/IotAgentQemu with the conda env on PATH)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
clang --target=arm-linux-gnueabi -march=armv5te -mfloat-abi=soft -fPIC -O2 -fno-builtin -fno-stack-protector \
      -nostdlib -shared -fuse-ld=lld -Wl,--build-id=none -o $W/emu/segv.so $W/emu/segv.c
ln -sfn $W/emu /tmp/b1401emu
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python $W/emu/vm_run.py $W/emu/run.sh $W/emu/probes.json $W/emu/out1.txt
~/.conda/envs/iotverify/bin/python $W/emu/vm_run.py $W/emu/run.sh $W/emu/probes.json $W/emu/out2.txt $W/emu/post.sh

# --- screenshots
python3 -I $W/evidence/mkshots.py          # builds ev6 and renders image/1..5 with tools/shot/shot.py
