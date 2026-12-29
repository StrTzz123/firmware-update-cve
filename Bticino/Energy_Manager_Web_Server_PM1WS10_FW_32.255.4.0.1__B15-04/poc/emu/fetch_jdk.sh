#!/usr/bin/env bash
# Fetch Debian bookworm OpenJDK 17 (jre-headless + jdk-headless = java/javac/javap) for the HOST
# architecture into the scratch dir. Packages are checked against the signed InRelease index and
# only extracted with dpkg-deb -x under $WORK/jdk; nothing is installed on the host.
# usage: fetch_jdk.sh <work-dir> [amd64|armhf]
set -eu -o pipefail
WORK="$1"; ARCH="${2:-amd64}"
cd "$WORK/dl"
BASE=https://deb.debian.org/debian
fetch() { curl -q -fsSL --proto '=https' --max-time 300 --retry 2 -o "$2" "$1"; }
[ -s InRelease ] || fetch "$BASE/dists/bookworm/InRelease" InRelease
[ -s archive-key.asc ] || fetch "https://ftp-master.debian.org/keys/archive-key-12.asc" archive-key.asc
[ -s archive-key.gpg ] || gpg --batch --dearmor -o archive-key.gpg archive-key.asc
gpgv --status-fd 1 --keyring "$WORK/dl/archive-key.gpg" InRelease > debian-signature.log 2>&1 || true
grep 'VALIDSIG .*B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8' debian-signature.log
[ -s "Packages.$ARCH.xz" ] || fetch "$BASE/dists/bookworm/main/binary-$ARCH/Packages.xz" "Packages.$ARCH.xz"
awk -v f="main/binary-$ARCH/Packages.xz" -v p=" Packages.$ARCH.xz" 'length($1)==64 && $3==f{print $1,p}' InRelease | sha256sum -c -
xz -dc "Packages.$ARCH.xz" > "Packages.$ARCH"
python3 -I - "$WORK" "$ARCH" openjdk-17-jre-headless openjdk-17-jdk-headless > "jdkpkgs.$ARCH.txt" <<'PY'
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
mkdir -p "debs.$ARCH" "$WORK/jdk"
for pkg in openjdk-17-jre-headless openjdk-17-jdk-headless; do     # jre first, jdk replaces lib/modules
  read -r _ sha src < <(grep "^$pkg " "jdkpkgs.$ARCH.txt")
  dest="debs.$ARCH/$pkg.deb"
  [ -s "$dest" ] || fetch "$BASE/$src" "$dest"
  echo "$sha  $dest" | sha256sum -c -
  dpkg-deb -x "$dest" "$WORK/jdk"
done
# Debian ships conf files in /etc and links them by absolute path; repoint them inside the copy
python3 -I - "$WORK/jdk" <<'PY'
import os, sys
root = sys.argv[1]
for d, _, files in os.walk(root):
    for f in files:
        p = os.path.join(d, f)
        if os.path.islink(p):
            t = os.readlink(p)
            if t.startswith('/etc/java-17-openjdk/') and not os.path.exists(p):
                newt = os.path.join(root, t.lstrip('/'))
                if os.path.exists(newt):
                    os.unlink(p); os.symlink(os.path.relpath(newt, d), p)
PY
J="$WORK/jdk/usr/lib/jvm/java-17-openjdk-$ARCH"
"$J/bin/java" -version; "$J/bin/javap" -version; "$J/bin/javac" -version
echo "JDK_HOME=$J"
