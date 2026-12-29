set -eu
7z l sample.fw
cat out/partitions.txt out/binwalk.txt
file _work/{ker,fs,fs.raw,cmd}
readelf -h _work/cmd
(
cd _work/rootfs
ls -ld etc sbin/init opt/app/bin/main; file init
for x in bin/busybox opt/app/bin/{mscore,daemon,boa,nginx,msupdate,update,sysconf} opt/app/www/cgi-bin/main; do
  printf '\n--- %s ---\n' "$x"
  file "$x"; readelf -h "$x"; readelf -d "$x" |grep NEEDED || :
done
)
printf '\n--- fs tar, original permissions ---\n'
cat out/files.txt
printf '\n--- opt/app/www/web.tar.gz ---\n'
tar -tzvf _work/rootfs/opt/app/www/web.tar.gz
