#!/usr/bin/env bash
# Pack the B15-04 guest root into an initramfs and boot it once in qemu-system-arm (full system, TCG).
# usage: pack_run.sh <work> <report_dir> <run-name>
set -eu -o pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"; RD="$2"; RUN="${3:-run1}"
R="$W/guest"; OUT="$W/emu/$RUN"; K=$HOME/datasets/kernels/arm_virt
rm -rf "$OUT"; mkdir -p "$OUT" "$R/harness" "$R/vendor" "$R/opt/wsmeasure/plugins"
cp "$RD/poc/emu/UploadHarness.java" "$W/harness/"
cp "$W/harness/harness.jar" "$R/harness/harness.jar"
cp "$W"/req/req1_zipslip.http "$W"/req/req2_jar_cp14.http "$W"/req/req3_jar_cp999999.http "$W"/req/req4_zipjar_cp14.http "$R/harness/"
cp "$W/payload/wsmeasure.jar" "$R/vendor/wsmeasure.jar"
cp "$W/payload/wsmeasure.jar" "$R/opt/wsmeasure/wsmeasure.jar"
cp "$W/payload/app/wsmeasure.manifest" "$R/opt/wsmeasure/wsmeasure.manifest"
cp "$RD/poc/emu/guest-init.sh" "$R/init"; chmod 755 "$R/init"
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 2>/dev/null | gzip -1 ) > "$W/emu/guest.cpio.gz"
ls -la "$W/emu/guest.cpio.gz"
cd "$W/emu"
ARGV=(qemu-system-arm -no-user-config -M virt -cpu cortex-a15 -m 1536 -smp 2 -accel tcg
      -display none -monitor none -no-reboot
      -kernel "$K/vmlinuz-6.1.0-50-armmp" -initrd "$W/emu/guest.cpio.gz"
      -append "console=ttyAMA0 earlycon=pl011,0x9000000 rdinit=/init panic=1 loglevel=4"
      -nic none -serial "file:$OUT/console.log" -pidfile "$OUT/qemu.pid")
printf '%s\n' "${ARGV[@]}" > "$OUT/qemu.cmd"
date -Is > "$OUT/started"
set +e
"${ARGV[@]}" > "$OUT/qemu.stderr" 2>&1
echo "qemu_rc=$?" | tee "$OUT/qemu.rc"
date -Is > "$OUT/finished"
pgrep -a qemu-system | grep -c "B15-04" || true
