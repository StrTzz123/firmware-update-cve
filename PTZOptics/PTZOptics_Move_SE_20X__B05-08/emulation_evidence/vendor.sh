set -u
qemu=(qemu-system-arm -name B05-08-vendor -machine virt,highmem=off -cpu cortex-a15 -accel tcg -smp 1 -m 768 -no-user-config -nodefaults -no-reboot -monitor none -display none -serial stdio -nic none -kernel "$W/Image" -initrd "$W/system.cpio" -append "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1")
printf '%q ' timeout -k 3 15 "${qemu[@]}" > "$O/vendor.cmd"
echo >> "$O/vendor.cmd"
date -Ins >"$O/vendor.time"
timeout -k 3 15 "${qemu[@]}" </dev/null >"$O/vendor-console.log" 2>"$O/vendor-stderr.log"
echo "$?" >"$O/vendor.exit"
date -Ins >>"$O/vendor.time"
