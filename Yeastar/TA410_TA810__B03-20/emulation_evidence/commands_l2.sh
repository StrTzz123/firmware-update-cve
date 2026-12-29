# B03-20 report job, 2026-12-29 (runs on the Tsinghua server itself, hostname manakaao) - what was really executed.
# 0) the password: public PoC of CVE-2021-27328 shows /bin/firmware_detect of a Yeastar TG400
#    (https://github.com/SQSamir/CVE-2021-27328, https://packetstormsecurity.com/files/161560/...):
#        /bin/ysunzip -q -P qazxcvvfrewsd321 %s -d %s/dev/shm/upgrade
unzip -P qazxcvvfrewsd321 -o Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin -d ext      # -> firmware.tar
tar -xf ext/firmware.tar -C tar                                                       # firmware/{firmware_update,firmware.ext2,updata.tgz,defaults.tgz,firmware_info}
python3 -I tools/uimage_split.py tar/firmware/firmware.ext2 img                        # kernel zImage gz + 40 MiB ext2 ramdisk (length table + parts)
debugfs -R "rdump / rootfs" img/1_ramdisk                                             # device rootfs; strings -a -t x rootfs/bin/firmware_detect -> 10fc ysunzip -q -P qazxcvvfrewsd321
python3 -I poc/decode_info.py decode tar/firmware/firmware_info                       # version / info / kernel_md5 / update_bin_md5
# 1) PoC packages (host side)
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
bash poc/make_poc.sh "$PWD/cleanrun" /home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_03/yeastar/Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin
# 2) user-mode QEMU jail: unmodified vendor /bin/ysunzip + /bin/firmware_detect
bash poc/emu/jail_build.sh "$PWD/cleanrun"
for i in official poc poc_wrongpw poc_stalemd5; do bash poc/emu/jail_run.sh "$PWD/cleanrun" $i; done
# 3) screenshots
python3 -I tools/make_shots.py <report_dir> "$PWD"
pgrep -a qemu-system | grep -c TA410_TA810_B03-20      # 0 (no full-system VM was started)
