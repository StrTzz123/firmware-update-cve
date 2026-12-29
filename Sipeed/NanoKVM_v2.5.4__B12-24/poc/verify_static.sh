#!/usr/bin/env bash
# B12-24 static verification: re-derives every static claim of the README from the firmware
# (read-only) and prints the commands with their real output.
# usage: verify_static.sh <report_dir>        (needs report_dir/_work/{rootfs,boot} from emu/prep.sh)
set -u
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
base=${1:?report_dir}
R=$base/_work/rootfs; B=$R/kvmapp/server/NanoKVM-Server; A=$R/kvmapp/server/web/assets
fw=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_12/sipeed/nanokvm-20261217-2.5.4.img.xz
py=~/.conda/envs/iotverify/bin/python
echo "# B12-24 static verification - $(date -u +%FT%TZ) - $0 (firmware opened read-only)"
echo
echo '$ sha256sum nanokvm-20261217-2.5.4.img.xz'; sha256sum "$fw"
echo; echo '$ cat rootfs/kvmapp/version; cat boot/ver'; cat "$R/kvmapp/version"; cat "$base/_work/boot/ver"
echo; echo '$ head -1 rootfs/etc/shadow'; head -1 "$R/etc/shadow"
echo; echo "\$ $py -c 'import crypt; ...  # which password produces the hash in /etc/shadow?"
"$py" -I -W ignore - "$R/etc/shadow" <<'EOF'
import crypt, sys
h = open(sys.argv[1]).readline().split(':')[1]
salt = '$5$VLrvc0P0Ij$'
for p in ('root', 'admin', 'nanokvm', 'sipeed', 'toor', 'password'):
    print('%-9s crypt("%s") == /etc/shadow hash: %s' % (p, p, crypt.crypt(p, salt) == h))
EOF
echo; echo '$ sha256sum rootfs/kvmapp/server/NanoKVM-Server rootfs/kvmapp/system/init.d/S95nanokvm rootfs/etc/init.d/S95nanokvm'
(cd "$base" && sha256sum _work/rootfs/kvmapp/server/NanoKVM-Server _work/rootfs/kvmapp/system/init.d/S95nanokvm _work/rootfs/etc/init.d/S95nanokvm)
echo; echo '$ go tool nm NanoKVM-Server | <functions cited in the README>   # t = package-local text symbol'
go tool nm "$B" | "$py" -I -c '
import sys
want = sys.argv[1:]
for l in sys.stdin:
    p = l.split()
    if len(p) == 3 and p[1] in ("T", "t") and p[2].replace("NanoKVM-Server/", "", 1) in want:
        print(p[0], p[2])
' authn.defaultDatabase authn.passwordMatches 'authn.(*Store).Authenticate' 'authn.(*Store).loadLocked' utils.DecodeDecrypt 'service/auth.(*Service).Login' 'service/auth.(*Service).IsPasswordUpdated' service/application.offlineUpdate service/application.parseSHA256Checksum service/application.verifySHA256Checksum service/application.processUpload service/application.inspectUpdateArchive service/application.validateExtractedPackage service/application.installPreparedPackage service/application.backupCurrentApp service/application.applyUpdate service/application.restartServices
echo; echo '$ printf "<addr>..." | go tool addr2line NanoKVM-Server   # embedded Go source positions'
printf '0x3a3cd0\n0x3a3d04\n0x3a3690\n0x4ea6c8\n0x3986c0\n0x4e58a8\n0x4e61f0\n0x4e4774\n' | go tool addr2line "$B" | sed 's#/home/build/NanoKVM/server/##' | paste - - | awk '{print $1, $2}'
obj() { echo; echo "\$ llvm-objdump -d --no-show-raw-insn --start-address=$2 --stop-address=$3 NanoKVM-Server   # $4"; llvm-objdump -d --no-show-raw-insn --start-address="$2" --stop-address="$3" "$B" | grep -E '^\s+[0-9a-f]+:' | sed 's/NanoKVM-Server\///'; }
obj x 0x3a3cc0 0x3a3d08 'authn.defaultDatabase: copy "admin" (rodata 0x962d55, 5 bytes) and call bcrypt.GenerateFromPassword(pw, len=5, cost=10)'
obj x 0x3a3690 0x3a369c 'authn.(*Store).loadLocked: jal authn.defaultDatabase (used when no account file exists yet)'
obj x 0x4e5898 0x4e58ac 'service/application.offlineUpdate: a1 = rodata 0x9769fb "X-SHA256-Checksum" (len 0x11) -> MIMEHeader.Get -> parseSHA256Checksum'
obj x 0x4e4754 0x4e4780 'service/application.restartServices: "/kvmapp/system/init.d/S95nanokvm" "restart" -> os/exec.Command'
echo; echo "\$ $py - <<EOF   # bytes behind the rodata addresses + the package-name regex literal"
"$py" -I - "$B" <<'EOF'
import re, struct, sys
b = open(sys.argv[1], 'rb').read()
phoff = struct.unpack_from('<Q', b, 0x20)[0]
pe, pn = struct.unpack_from('<HH', b, 0x36)
def v2o(va):
    for i in range(pn):
        t, fl, off, v, pa, fsz, msz, al = struct.unpack_from('<IIQQQQQQ', b, phoff + i * pe)
        if t == 1 and v <= va < v + fsz:
            return va - v + off
for va, n, what in ((0x962d55, 5, 'default password literal'), (0x9769fb, 17, 'header name'), (0x978c7e, 19, 'AES passphrase'),
                    (0x96b648, 7, 'restartServices arg 1'), (0x98b5a1, 32, 'restartServices arg 0')):
    print('vaddr 0x%x (%s): %r' % (va, what, b[v2o(va):v2o(va) + n]))
lit = b'^nanokvm_[0-9]+\\.[0-9]+\\.[0-9]+\\.tar\\.gz$'
i = b.find(lit)
print('package-name regex literal at file offset 0x%x: %s' % (i, b[i:i + len(lit)].decode()))
EOF
echo; echo '$ cat -n rootfs/etc/init.d/S95nanokvm | sed -n "77p;85,87p;106,108p"'; cat -n "$R/etc/init.d/S95nanokvm" | sed -n '77p;85,87p;106,108p'
echo; echo '$ sed -n 2p rootfs/etc/fstab; grep -n remount,rw rootfs/etc/inittab; ls -la rootfs/etc/kvm'; sed -n 2p "$R/etc/fstab"; grep -n 'remount,rw' "$R/etc/inittab"; ls -la "$R/etc/kvm"
echo; echo "\$ $py - <<EOF   # vendor web UI literals (file, byte offset, verbatim excerpt)"
"$py" -I - "$A" <<'EOF'
import sys
from pathlib import Path
a = Path(sys.argv[1])
d = (a / 'login-DP50xx1F.js').read_text(errors='replace')
i = d.index('e(`auth.tips.reset3`)'); j = d.index('`root/root`') + len('`root/root`')
print('login-DP50xx1F.js @0x%x: %s' % (i, d[i:j]))
for f, s, e in (('index-D0qehOoP.js', 'reset3:`Web default account:`', 'SSH default account:`'),
                ('auth-DDoUn759.js', 'function t(t,n){let r={username:t,password:n}', '/api/auth/login`,r)}'),
                ('encrypt-DZrGFrb4.js', 'Jt=`nanokvm-sipeed-2024`', 'encodeURIComponent(t)}')):
    t = (a / f).read_text(errors='replace'); k = t.index(s); j = t.index(e, k) + len(e)
    print('%s @0x%x: %s' % (f, k, t[k:j]))
EOF
