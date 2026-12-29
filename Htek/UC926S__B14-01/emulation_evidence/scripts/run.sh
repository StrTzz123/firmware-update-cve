echo "--- guest: stub the DECT baseband loader (no 8000000.css in QEMU)"
/ro_verifier/busd --mount-bind /ro_verifier/cssload.sh:/css/cssload.sh 2>&1
mount --bind /ro_verifier/cssload.sh /css/cssload.sh 2>&1
echo "--- guest: provide a placeholder for the DSPG voice device /dev/voice0"
mount -o remount,rw /dev 2>&1
mknod /dev/voice0 c 240 0 2>&1
ls -l /dev/voice0
echo "--- guest: mount tmpfs on /hlfs"
mount -t tmpfs tmpfs /hlfs 2>&1
mkdir -p /hlfs/user /hlfs/rom/head /hlfs/hlcfg /tmp/rom_unpack
echo "--- guest: start /usr/bin/voip with the tracer shim"
(export LD_PRELOAD=/ro_verifier/segv.so; /usr/bin/voip > /tmp/voip.log 2>&1 </dev/null; echo "voip exit=$?" >> /tmp/voip.log) &
i=0
while [ $i -lt 30 ]; do
  if netstat -ltn 2>/dev/null | grep -q ":80 "; then break; fi
  sleep 2
  i=$((i+1))
done
echo "--- waited $((i*2)) s"
ps | grep -v grep | grep -c voip
netstat -ltn 2>/dev/null | head -20
echo "--- crash lines (first 8)"
grep -n "CRASH\|PARKED\|voip exit\|tracer: main" /tmp/voip.log | cut -c1-200 | head -8
echo "--- log tail"
tail -n 6 /tmp/voip.log | cut -c1-200
