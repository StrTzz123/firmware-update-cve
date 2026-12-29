#!/usr/bin/env bash
set -euo pipefail
cd "$RUN"
(
    date -u
    sha256sum sample.fw
    file sample.fw
    unzip -l sample.fw
    for n in 3800D target; do
        echo "=== $n.tgz ==="
        tar -tzvf "_work/zip/$n.tgz"
    done
    cd "$W"
    echo '=== files, headers, interpreters, dependencies ==='
    file 3800D/target/{main/*,modules/*,kernel/*,versionc} target/target/{kernel/*,main/*,snmp/snmpd,web/apache/bin/*,web/apache/cgi-bin/*.cgi,config/*}
    for f in 3800D/target/main/5200p.bin target/target/{main/CB7102.bin,web/apache/bin/httpd,web/apache/cgi-bin/{login,upgrade}.cgi,snmp/snmpd}; do
        echo "=== $f ==="; readelf -h "$f"; readelf -l "$f" | grep interpreter; readelf -d "$f" | grep NEEDED
    done
    echo '=== versions from different packages ==='
    cat 3800D/target/version target/target/main/version
    echo; echo '=== target.tgz config/rcS ==='
    cat target/target/config/rcS
    echo; echo '=== active HTTP settings, not runtime evidence ==='
    grep -Ei '^[[:space:]]*(ServerRoot|ServerName|Port |User |Group |Listen|DocumentRoot|DirectoryIndex|ScriptAlias|PidFile)' target/target/web/apache/conf/httpd.conf
) >"$O/layout.txt"
cd "$W"
(
    qemu-system-sh4 --version
    qemu-system-sh4 -machine help; qemu-system-sh4 -cpu help || :
    for n in target 3800D; do
        echo "--- $n ---"
        tail -c +65 "$n/target/kernel/vmlinux.ub" | gzip -dc > "$n.raw"
        strings "$n.raw" | grep -E 'Linux version|arch/sh/boards|STMicroelectronics PDK'
        od -Ax -tx1z -N48 -j4096 "$n.raw"
    done
) >"$O/kernel.txt"
"$PY" - <<'PY' > "$O/builtin-initramfs.txt"
import re,zlib,subprocess,pathlib
for f in ['target.raw','3800D.raw']:
    d=pathlib.Path(f).read_bytes()
    for m in re.finditer(b'\x1f\x8b\x08',d):
        try: raw=zlib.decompress(d[m.start():],31)
        except zlib.error: continue
        if raw.startswith(b'070701'):
            print(f,m.start(),len(raw),flush=True)
            subprocess.run(['cpio','-itv'],input=raw,stderr=subprocess.STDOUT,check=True)
PY
