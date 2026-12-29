#!/usr/bin/env bash
set -euo pipefail
cd "$W"
mode=${1:-target}
case "$mode" in target|3800D) ;; *) exit 2;; esac
r=$W/root-$mode
mkdir "$r"
mkdir -p "$r"/{bin,sbin,dev,proc,sys,tmp,run,etc,lib,root,var,usr/{local,bin,sbin}}
chmod 755 "$r" "$r"/{bin,sbin,etc,lib,usr,usr/local,usr/bin,usr/sbin}
chmod 1777 "$r/tmp"
cp deps/usr/bin/busybox "$r/bin/"
chmod 755 "$r/bin/busybox"
ln -sfn busybox "$r/bin/sh"
for so in ld-linux.so.2 libc.so.6 libm.so.6 libcrypt.so.1 libexpat.so.1 libgcc_s.so.1 libstdc++.so.6 libpthread.so.0 librt.so.1 libdl.so.2 libresolv.so.2; do
    cp -L "deps/usr/lib/sh4-linux-gnu/$so" "$r/lib/"
done
if [[ $mode == target ]]; then
    cp target/target/config/libiconv.so.0 "$r/lib/"
    tar -xzf zip/target.tgz --no-same-owner --same-permissions --strip-components=2 -C "$r/usr/local" target/web/apache
    rm -f "$r/usr/local/apache/logs/httpd.pid"
    cp target/target/main/{CB7102.bin,version} "$r/root/"
    cp target/target/main/*.rbf target/target/main/{aa,bb,iptv}.bin "$r/root/"
    chmod 755 "$r/root/CB7102.bin"
    files=(usr/local/apache/{bin/httpd,htdocs/index.html,conf/httpd.conf,cgi-bin/top_menu0.cgi} root/CB7102.bin)
    vendor=(target/target/web/apache/{bin/httpd,htdocs/index.html,conf/httpd.conf,cgi-bin/top_menu0.cgi} target/target/main/CB7102.bin)
else
    cp 3800D/target/{main/5200p.bin,version,fpga/fpga.rbf} "$r/root/"
    chmod 755 "$r/root/5200p.bin"
    files=(root/5200p.bin root/version root/fpga.rbf)
    vendor=(3800D/target/{main/5200p.bin,version,fpga/fpga.rbf})
fi
for i in "${!files[@]}"; do
    cmp "$r/${files[i]}" "${vendor[i]}"
    sha256sum "$r/${files[i]}" "${vendor[i]}"
done > "$O/guest-files.sha256"
chmod 755 "$r/lib/"* "$r"/{dev,proc,sys,sbin,var,run}
printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:99:99:nobody:/:/bin/false\n' > "$r/etc/passwd"
printf 'root:x:0:\nnobody:x:99:\n' > "$r/etc/group"
printf '127.0.0.1 localhost\n10.10.70.48 dxp3800d\n' > "$r/etc/hosts"
printf 'hosts: files\npasswd: files\ngroup: files\n' > "$r/etc/nsswitch.conf"
chmod 644 "$r/etc/"*
install -m 755 "$S/guest-init" "$r/init"
# Use newc headers for two device nodes so no privileged host operations are needed.
"$PY" - <<'PY' > "$W/devices.cpio"
import sys,stat
for ino,(name,major,minor) in enumerate([('dev',0,0),('dev/console',5,1),('dev/null',1,3)],1):
 b=name.encode()+b'\0'
 fields=[ino,(stat.S_IFDIR|0o755 if name=="dev" else stat.S_IFCHR|0o666),0,0,1,0,0,0,0,major,minor,len(b),0]
 rec=b'070701'+(''.join('%08x'%v for v in fields)).encode()+b
 sys.stdout.buffer.write(rec+b'\0'*(-len(rec)%4))
PY
cd "$r"
{ cat "$W/devices.cpio"; find . -print0 | LC_ALL=C sort -z | cpio -o -0 -H newc --owner=0:0; } | gzip -1n >"$W/guest-$mode.cpio.gz"
ls -lh "$W/guest-$mode.cpio.gz"
