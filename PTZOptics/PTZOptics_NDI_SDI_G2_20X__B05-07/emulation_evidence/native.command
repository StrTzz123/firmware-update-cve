+ timeout -k 3s 12s qemu-system-arm -name B05-07-native -M virt,highmem=off -cpu cortex-a7 -accel tcg -m 512 -nodefaults -no-user-config -display none -monitor none -nic none -serial file:/home/tangzhizhuo/lab_runs/B05-07/out/native.console.log -no-reboot -kernel /home/tangzhizhuo/lab_runs/B05-07/_work/firmware.zImage -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1'
+ rc=124
+ set +x
