#!/usr/bin/env bash
# Build the root of an isolated Debian bookworm armhf guest (initramfs) inside the scratch dir.
# Packages are downloaded from deb.debian.org, checked against the signed InRelease index and
# only extracted (dpkg-deb -x) under $WORK/guest. Nothing is installed on the host.
set -eu -o pipefail
WORK="$1"
cd "$WORK/dl"
BASE=https://deb.debian.org/debian
ARCH=armhf
fetch() { curl -q -fsSL --proto '=https' --max-time 300 --retry 2 -o "$2" "$1"; }
[ -s InRelease ] || fetch "$BASE/dists/bookworm/InRelease" InRelease
[ -s archive-key.asc ] || fetch "https://ftp-master.debian.org/keys/archive-key-12.asc" archive-key.asc
[ -s archive-key.gpg ] || gpg --batch --dearmor -o archive-key.gpg archive-key.asc
gpgv --status-fd 1 --keyring "$WORK/dl/archive-key.gpg" InRelease > debian-signature.log 2>&1 || true
grep 'VALIDSIG .*B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8' debian-signature.log
[ -s Packages.$ARCH.xz ] || fetch "$BASE/dists/bookworm/main/binary-$ARCH/Packages.xz" "Packages.$ARCH.xz"
awk -v f="main/binary-$ARCH/Packages.xz" -v p=" Packages.$ARCH.xz" 'length($1)==64 && $3==f{print $1,p}' InRelease | sha256sum -c -
xz -dc "Packages.$ARCH.xz" > "Packages.$ARCH"
python3 -I - "$WORK" "$ARCH" openjdk-17-jre-headless busybox-static libc6 libstdc++6 libgcc-s1 zlib1g libatomic1 libnss3 libnspr4 libsqlite3-0 libjpeg62-turbo libfreetype6 libpng16-16 libbrotli1 libfontconfig1 libexpat1 fontconfig-config fonts-dejavu-core libharfbuzz0b libgraphite2-3 libglib2.0-0 libpcre2-8-0 liblcms2-2 libasound2 libselinux1 > "pkgs.$ARCH.txt" <<'PY'
import sys
work, arch, wanted = sys.argv[1], sys.argv[2], sys.argv[3:]
found = {}
for block in open(f'{work}/dl/Packages.{arch}', encoding='utf8').read().split('\n\n'):
    if not block.startswith('Package: '):
        continue
    pkg = block.split('\n', 1)[0].removeprefix('Package: ')
    if pkg in wanted:
        d = dict(l.split(': ', 1) for l in block.splitlines() if ': ' in l)
        found[pkg] = (d['SHA256'], d['Filename'])
for pkg in wanted:
    print(pkg, *found[pkg])
PY
mkdir -p "debs.$ARCH"
while read -r pkg sha src; do
  dest="debs.$ARCH/$pkg.deb"
  if [ ! -s "$dest" ] || ! echo "$sha  $dest" | sha256sum -c --status - 2>/dev/null; then
    fetch "$BASE/$src" "$dest"
  fi
  echo "$sha  $dest" | sha256sum -c -
done < "pkgs.$ARCH.txt"
R="$WORK/guest"
mkdir -p "$R"
for deb in "debs.$ARCH"/openjdk-17-jre-headless.deb "debs.$ARCH"/*.deb; do dpkg-deb -x "$deb" "$R"; done
mkdir -p "$R"/{dev,sys,proc,tmp,run,etc,var/tmp,root,sbin,usr/sbin,usr/bin,opt/wsmeasure,vendor,harness}
chmod 1777 "$R"/{tmp,var/tmp}
ln -s busybox "$R/bin/sh"
printf '127.0.0.1 localhost\n::1 localhost\n' > "$R/etc/hosts"
echo 'root:x:0:0:root:/root:/bin/sh' > "$R/etc/passwd"
echo 'root:x:0:' > "$R/etc/group"
echo 'hosts: files' > "$R/etc/nsswitch.conf"
printf 'NAME=Debian\nVERSION_ID=12\nID=debian\n' > "$R/etc/os-release"
file "$R/bin/busybox" "$R/usr/lib/jvm/java-17-openjdk-$ARCH/bin/java"
du -sh "$R"
echo GUEST_ROOT_DONE
