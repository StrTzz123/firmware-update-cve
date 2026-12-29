echo "### guest: emulated DIR-842S rootfs (QEMU malta, mipsel)"
cat /VERSION
echo "### bytes at file offset 0x380000 (official vs forged)"
hexdump -s 3670016 -n 32 /_emu/official.bin
hexdump -s 3670016 -n 32 /_emu/forged.bin
echo "### last 24 bytes = 16-byte stored digest + trailer (official / tampered / forged)"
hexdump -s 8982543 -n 24 /_emu/official.bin
hexdump -s 8982543 -n 24 /_emu/tampered.bin
hexdump -s 8982543 -n 24 /_emu/forged.bin
echo "### (syslogd cannot start on the read-only /dev; vendor syslog messages go to the console)"
for f in official tampered forged; do
  cp /_emu/$f.bin /tmp/fw_test.bin
  echo "/tmp/fw_test.bin" > /tmp/fwverify_target
  echo "### test image: $f.bin"
  LD_PRELOAD=/_emu/fwverify_shim.so /usr/bin/dmsc
  rm -f /tmp/fw_test.bin
done
echo "### control run: official image, real d_mtd_get_size() (no MTD flash on this board)"
cp /_emu/official.bin /tmp/fw_test.bin
echo "/tmp/fw_test.bin" > /tmp/fwverify_target
LD_PRELOAD=/_emu/fwverify_shim_nostub.so /usr/bin/dmsc
rm -f /tmp/fw_test.bin
