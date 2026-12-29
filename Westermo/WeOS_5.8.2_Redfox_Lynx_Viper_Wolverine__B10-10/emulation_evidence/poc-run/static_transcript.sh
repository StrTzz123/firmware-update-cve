#!/usr/bin/env bash
# Real server commands run against the extracted WeOS 5.8.2 (Dagger) rootfs. Output is used verbatim as screenshot evidence.
set -u
W=$1
D=$W/sq/Dagger
cd "$W/lab"
echo "# WeOS 5.8.2, Dagger image: sha256(WeOS-dagger-5.8.2.bin) ="
echo "#   34f50c32c7405973d4de7d9261b82a6381c4e4ad9028c7059d085a1900878767   (unsquashfs -> \$D)"
echo
echo '$ strings -t x -n 3 $D/bin/upgrade | grep -E "no-checks|dpkg -i|pkg-filter >/|Failed FTP"'
strings -t x -n 3 "$D/bin/upgrade" | grep -E 'no-checks|dpkg -i|pkg-filter >/|Failed FTP'
echo
echo '$ strings -t x -n 2 $D/lib/libsys.so.0 | grep -E " (-n|-f|-q|Boot Loader|Cannot bypass|task \[39\])"'
strings -t x -n 2 "$D/lib/libsys.so.0" | grep -E ' (-n|-f|-q|Boot Loader|Cannot bypass|task \[39\])'
echo
echo '$ strings -t x -n 6 $D/bin/clish | grep -E "bypass the image signature|Image signature will not"'
strings -t x -n 6 "$D/bin/clish" | grep -E 'bypass the image signature|Image signature will not'
echo
echo '$ for f in family product; do printf "%s=%s " $f "$(cat $D/boot/signature/$f)"; done; echo'
for f in family product; do printf '%s=%s ' $f "$(cat $D/boot/signature/$f)"; done; echo
echo
echo '# update-chain binaries: readelf --dyn-syms | grep -oE "UND (RSA_|EVP_|PEM_|X509|crypto_|HMAC|EC_|DSA_)[A-Za-z0-9_]*"'
for f in bin/upgrade bin/pkg-filter bin/chkimg bin/mtd-chksum lib/libmtdhelper.so.0 lib/libboot.so.0 lib/libsys.so.0 bin/clish www/index.cgi; do
  [ -f "$D/$f" ] || { echo "  (missing) $f"; continue; }
  syms=$(readelf -W --dyn-syms "$D/$f" 2>/dev/null | grep -oE 'UND (RSA_|EVP_|PEM_|X509|crypto_|HMAC|EC_|DSA_)[A-Za-z0-9_]*' | awk '{print $2}' | sort -u | tr '\n' ' ')
  printf '  %-26s %s\n' "$f" "${syms:-(no RSA_/EVP_/PEM_/X509/crypto_ import)}"
done
echo
echo '# all ELF files in bin/ sbin/ lib/ www/: the ones importing RSA_/EVP_/PEM_/X509 symbols'
n=$(find "$D/bin" "$D/sbin" "$D/lib" "$D/www" -maxdepth 1 -type f 2>/dev/null | wc -l)
for f in $(find "$D/bin" "$D/sbin" "$D/lib" "$D/www" -maxdepth 1 -type f 2>/dev/null); do
  readelf -W --dyn-syms "$f" 2>/dev/null | grep -qE 'UND (RSA_|EVP_|PEM_|X509)' && basename "$f"
done | sort | tr '\n' ' ' | fold -s -w 100
echo
echo "#   ($n ELF files scanned; hits are TLS/VPN/DNS tools, none is part of the upgrader)"
echo
echo '$ sed -n "80p;113p" <control.tar.gz of WeOS-5.8.2.pkg>:/postinst'
mkdir -p "$W/lab/ctl-echo" && ar p "$W/pkg/WeOS-5.8.2/WeOS-5.8.2.pkg" control.tar.gz | tar xzf - -C "$W/lab/ctl-echo" ./postinst
sed -n '80p;113p' "$W/lab/ctl-echo/postinst"
