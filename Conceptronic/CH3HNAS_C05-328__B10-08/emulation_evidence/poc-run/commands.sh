#!/bin/bash
# Commands actually executed for the B10-08 PoC run (2026-12-29 11:33-11:43 CST), relative to the report directory.
# Only the last two lines boot the VM; run them on a server that has the firmware, 7z/debugfs/mke2fs/cpio, Go,
# the conda env iotverify and ~/datasets/kernels/arm_virt. Delete _work/ afterwards.
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_10/conceptronic/C05-328_CH3HNAS_Firmware_Update_v2.4.11_Funplug.zip
bash poc/emu/build_lab.sh "$FW" _work/lab
bash poc/emu/run_poc.sh _work/lab _work/lab/_work/unpack/Firmware/CH3HNAS-Funplug.2.4.11.bin _work/run
python3 -I poc/make_shots.py . /home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py
