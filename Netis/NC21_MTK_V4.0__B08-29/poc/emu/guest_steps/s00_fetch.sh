ip addr show eth0 | grep "inet " | cut -c1-60
route | head -4
mkdir -p /tmp/gs; cd /tmp/gs
for n in s00_fetch s01_env s02_board s03_checks s04_trace s05_writable s06_firstboot s07_stack s08_state s09_final s10_auto s11_initialized s13_init_first s14_acl; do wget -q -O /tmp/gs/$n.sh http://192.168.0.2:45547/gs/$n.sh || echo "fetch $n FAILED"; done
ls /tmp/gs | tr '\n' ' '; echo
echo "--- test images:"
cd /tmp
for f in official restamped crafted_fwtool crafted_full no_metadata; do
  wget -q -O /tmp/$f.bin http://192.168.0.2:45547/$f.bin
  echo "$f.bin: wget rc=$?"
done
md5sum /tmp/*.bin
