#!/usr/bin/env bash
# Run from the sample directory with the environment from commands.sh.
set -eu
B=$PWD
O=${B10_OUT:-$B/out}
R=$B/_work/rootfs
D=$R/mnt/mtd/ipc
mkdir -p _work/unpacked
sha256sum -c out/sample.sha256
7z l sample.fw > "$O/archive.txt" 2>&1 || test $? = 2
rc=0
7z x -y -o_work/rootfs sample.fw >"$O/extract.log" 2>&1 || rc=$?
echo "$rc" >"$O/extract.status"
# The ZIP is missing its central directory. Check each recovered member with the local header.
python - <<'PY' >"$O/crc.txt"
import binascii, struct
from pathlib import Path
buf=Path("sample.fw").read_bytes()
off=ok=bad=dirs=0
while off<len(buf):
    sig,ver,flags,method,tm,dt,crc,compressed,size,n,m=struct.unpack_from('<4s5H3I2H',buf,off)
    assert sig==b'PK\x03\x04' and not (flags&9)
    name=buf[off+30:off+30+n].decode()
    assert name.startswith('mnt/') and '..' not in name.split('/')
    path=Path('_work/rootfs')/name
    end=off+30+n+m+compressed
    if name.endswith('/'):
        dirs+=1
    else:
        data=path.read_bytes() if path.is_file() else b''
        valid=(end<=len(buf) and len(data)==size and binascii.crc32(data)==crc)
        print('OK' if valid else 'INCOMPLETE',off,name,len(data),size,f'crc_expected={crc:08x}',f'crc_extracted={binascii.crc32(data):08x}')
        if valid:
            ok+=1
        else:
            bad+=1
            assert name=='mnt/mtd/ipc/web/plugin.exe' and end>len(buf)
    off=end
print('valid_files',ok,'incomplete_files',bad,'dirs',dirs,'bytes_missing_in_final_member',off-len(buf))
print('central_directory_signature',buf.rfind(b'PK\x01\x02'),'end_of_central_directory_signature',buf.rfind(b'PK\x05\x06'))
assert (ok,bad)==(200,1)
PY
{
    file sample.fw
    cat out/sample.sha256 "$O/extract.log"
    tail -3 "$O/crc.txt"
    echo '--- extracted paths / bytes (incl. truncated file) ---'
    find _work/rootfs -printf '%y %s %p\n' | sort -k3
    echo '--- top level of application ---'
    file _work/rootfs/mnt/mtd/ipc/*
    for name in ipc_server onvif; do
        unzip -t "$D/$name"
        unzip -o "$D/$name" -d _work/unpacked
    done
    for prog in _work/unpacked/ipc_server _work/unpacked/onvif _work/rootfs/mnt/mtd/ipc/{upgrade,mdns,libNetLib.so,libiconv_plug.so}; do
        file "$prog"
        sha256sum "$prog"
        readelf -h -A -d "$prog"
    done
    echo '--- module and network settings ---'
    strings "$D/modules/videograph.ko" | grep '^vermagic='
    grep -iE 'port|dhcp|ipaddr|ovenable' "$D"/conf/config_{net,onvif}.ini
    echo '--- sample startup scripts ---'
    for name in run load_drv load_media platform.sh; do echo "== $name =="; cat "$D/$name"; done
} >"$O/layout.txt" 2>&1
(
    cd "$HOME/IotAgentQemu"
    rc=0
    "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
    echo "$rc" >"$O/boot.status"
    # The tool returns before --json on UnsupportedArch, NoWebDaemon and KernelMissing.
    if [ "$rc" -eq 1 ] && python -m json.tool "$O/boot.log" >/dev/null; then
        cp "$O/boot.log" "$O/boot.json"
    fi
)
cat "$O/boot.log"
