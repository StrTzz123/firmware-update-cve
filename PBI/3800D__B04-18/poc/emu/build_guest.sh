#!/usr/bin/env bash
# Build an SH4 initramfs guest for the PBI 3800D (B04-18) web-UI PoC.
#
# Recipe follows Codex's emulation_evidence/build.sh (mode "target"): TuxBoot SH4 zImage +
# Debian sh4 BusyBox/libs + the UNMODIFIED vendor Apache 1.3.39 tree, httpd.conf, cgi-bin and
# htdocs taken from target.tgz inside 38DR003F.zip. No vendor ELF or config is patched.
#
# Usage: build_guest.sh <firmware.zip> <evidence_runtime_dir> <work_dir>   (output: <work_dir>/emu)
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
ZIP=$1; RT=$2; W=$3
G=$W/emu
PY=$HOME/.conda/envs/iotverify/bin/python
rm -rf "$G"
mkdir -p "$G"/{deps,kernel,zip,tmp,cache,out,root}
export TMPDIR=$G/tmp XDG_CACHE_HOME=$G/cache PYTHONDONTWRITEBYTECODE=1
r=$G/root
cd "$G"

( cd "$RT" && sha256sum -c "$RT/../packages.sha256" ) > "$G/out/packages-check.txt"
while read -r hash file; do
    case "$file" in
        *.deb) dpkg-deb -x "$RT/$file" "$G/deps" ;;
        zImage) cp "$RT/$file" "$G/kernel/" ;;
    esac
done < "$RT/../packages.sha256"

# --- user-land from the verified runtime packages (kernel + initramfs, no disk image) ---
mkdir -p "$r"/{bin,sbin,dev,proc,sys,tmp,run,etc,lib,root,var,usr/local,usr/bin,usr/sbin}
chmod 755 "$r" "$r"/{bin,sbin,etc,lib,usr,usr/local,usr/bin,usr/sbin}
chmod 1777 "$r/tmp"
cp deps/usr/bin/busybox "$r/bin/"
chmod 755 "$r/bin/busybox"
ln -sfn busybox "$r/bin/sh"
for so in ld-linux.so.2 libc.so.6 libm.so.6 libcrypt.so.1 libexpat.so.1 libgcc_s.so.1 libstdc++.so.6 libpthread.so.0 librt.so.1 libdl.so.2 libresolv.so.2; do
    cp -L "deps/usr/lib/sh4-linux-gnu/$so" "$r/lib/"
done

# --- vendor web tree from target.tgz (unmodified) ---
unzip -q -o "$ZIP" -d "$G/zip"
tar -xzf "$G/zip/target.tgz" --no-same-owner --same-permissions --strip-components=2 -C "$r/usr/local" target/web/apache
tar -xzf "$G/zip/target.tgz" --no-same-owner -C "$G"
cp "$G/target/config/libiconv.so.0" "$r/lib/"
V=$G/target
rm -f "$r/usr/local/apache/logs/httpd.pid"      # stale pid shipped inside the tar

# byte-for-byte proof that the guest runs the vendor files
: > "$G/out/guest-files.sha256"
for f in web/apache/bin/httpd web/apache/conf/httpd.conf web/apache/cgi-bin/upgrade.cgi web/apache/htdocs/.passwd web/apache/htdocs/.oem-passwd web/apache/htdocs/index.html; do
    cmp "$r/usr/local/${f#web/}" "$V/$f"
    { sha256sum "$r/usr/local/${f#web/}" | sed "s#$r/usr/local/#guest:#"; sha256sum "$V/$f" | sed "s#$V/#firmware:#"; } >> "$G/out/guest-files.sha256"
done
cat "$G/out/guest-files.sha256"

printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:99:99:nobody:/:/bin/false\n' > "$r/etc/passwd"
printf 'root:x:0:\nnobody:x:99:\n' > "$r/etc/group"
printf '127.0.0.1 localhost\n10.10.70.48 dxp3800d\n' > "$r/etc/hosts"
printf 'hosts: files\npasswd: files\ngroup: files\n' > "$r/etc/nsswitch.conf"
chmod 644 "$r/etc/"*
chmod 755 "$r/lib/"* "$r"/{dev,proc,sys,sbin,var,run}
install -m 755 "$(cd "$(dirname "$0")" && pwd)/guest-init" "$r/init"

# two device nodes via newc headers (no privileged host operation needed)
"$PY" -I - > "$G/devices.cpio" <<'PYEOF'
import sys, stat
for ino, (name, major, minor) in enumerate([('dev', 0, 0), ('dev/console', 5, 1), ('dev/null', 1, 3)], 1):
    b = name.encode() + b'\0'
    fields = [ino, (stat.S_IFDIR | 0o755 if name == "dev" else stat.S_IFCHR | 0o666), 0, 0, 1, 0, 0, 0, 0, major, minor, len(b), 0]
    rec = b'070701' + (''.join('%08x' % v for v in fields)).encode() + b
    sys.stdout.buffer.write(rec + b'\0' * (-len(rec) % 4))
PYEOF

cd "$r"
{ cat "$G/devices.cpio"; find . -print0 | LC_ALL=C sort -z | cpio -o -0 -H newc --owner=0:0; } | gzip -1n > "$G/guest-poc.cpio.gz"
ls -l "$G/guest-poc.cpio.gz"
echo "build OK"
