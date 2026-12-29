#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-03/out/commands.sh'
# Each replay has its own output directory. Only the fixed sample below is supported.
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-03"
BASE="$PWD"; W="$BASE/_work"; O="$BASE/out"
export TMPDIR="$W/tmp" TEMP="$W/tmp" TMP="$W/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" PYTHONNOUSERSITE=1
umask 077; ulimit -c 0
S="$O"
sha256sum -c "$S/sample.sha256"
O="$S/replay-$(date +%Y%m%dT%H%M%S)-$$"
mkdir "$O"
echo "Output in $O"
pgrep -a qemu-system | awk '{print $1,$2}' >"$O/qemu-before.txt" || :
mkdir "$W"   # Never reuse or remove an existing work directory.
cleanup() {
  cd "$BASE"
  pgrep -a qemu-system | awk '{print $1,$2}' >"$O/qemu-after.txt" || :
  if pgrep -a qemu-system | grep -F -q -- "$W/"; then
      echo "Our QEMU still running; leaving _work intact" >&2
      return 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$S/sample.sha256" > "$O/integrity.txt"
}
trap cleanup EXIT
mkdir "$TMPDIR" "$W/cache" "$W/config" "$W/data"
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --help > "$O/probe-help.txt" 2>&1)
7z x -o"$W" sample.fw > "$O/unzip.log"
IMG=$(printf '%s' "$W"/*.ubin)
{ sha256sum sample.fw "$IMG"; file sample.fw "$IMG"; 7z l sample.fw; od -Ax -tx1z -N256 "$IMG"; HOME="$W" binwalk "$IMG"; } > "$O/layout.txt" 2>&1
dd if="$IMG" of="$W/firmware.ubi" bs=131072 iflag=skip_bytes skip=3184372 count=226 status=none
ubireader_display_info "$W/firmware.ubi" >> "$O/layout.txt" 2>&1
ubireader_extract_images -o "$W/vols" "$W/firmware.ubi" >> "$O/layout.txt" 2>&1
find "$W/vols" -type f -exec file {} + >> "$O/layout.txt"
R="$W/rootfs"
V="$W/vols/firmware.ubi"
for n in wifi_fw ubi_rootfs; do
  d="$W/wifi"; if [ "$n" = ubi_rootfs ]; then d="$R"; fi
  unsquashfs -ll "$V"/*_vol-"$n".ubifs >> "$O/layout.txt"
  unsquashfs -processors 4 -no-progress -d "$d" "$V"/*_vol-"$n".ubifs > "$O/unsquash-$n.log" 2>&1 || { cat "$O/unsquash-$n.log"; test "$n" = ubi_rootfs && test -x "$d/sbin/init" && grep -q 'dev/console' "$O/unsquash-$n.log" || exit 1; }
done
(
cd "$R"
for f in init sbin/init sbin/procd bin/busybox usr/sbin/{configmanager,configserver,systemconf,lighttpd} www/cgi-bin/parentcgi; do
  file "$f"
  if [ "$f" != init ]; then readelf -h "$f"; readelf -l "$f" | grep 'interpreter' || true; fi
done
sha256sum www/index.html
) >> "$O/layout.txt" 2>&1
# On early exit the helper prints JSON to stdout only.
(
cd "$HOME/IotAgentQemu"
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTELEMETRY=off
rc=0
~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -e "$O/boot.json" ]; then python -m json.tool "$O/boot.log" >/dev/null && cp "$O/boot.log" "$O/boot.json"; fi
)
cat "$O/boot.log"
# Use the matching arm64 installer kernel and kernel modules, never the installer userspace.
NET=https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images
(
cd "$W"
for file in SHA256SUMS netboot/debian-installer/arm64/linux netboot/debian-installer/arm64/initrd.gz; do
   curl -q -fSL --connect-timeout 12 --retry 2 --max-time 150 "$NET/$file" -o "${file##*/}"
done
grep -E ' netboot/debian-installer/arm64/(linux|initrd.gz)$| ./netboot/debian-installer/arm64/(linux|initrd.gz)$' SHA256SUMS | sed 's| .*/|  |' > "$O/debian.sha256"
test "$(wc -l < "$O/debian.sha256")" = 2
sha256sum -c "$O/debian.sha256"
if ! cmp -s "$S/debian.sha256" "$O/debian.sha256"; then
   echo "Mirror changed since the recorded run. See $O/debian.sha256"
fi
file linux initrd.gz
gzip -dc initrd.gz | cpio -it > debian.list
) > "$O/kernel-download.log" 2>&1
{
echo '--- Firmware release and FIT metadata ---'
cat "$R/etc/openwrt_release"
strings "$V"/*_vol-kernel.ubifs | grep -E '^(ARM64 OpenWrt (Linux|FIT)|Qualcomm Technologies, Inc. IPQ|fdt@)'
echo '--- Actual extracted rootfs names (does not follow links) ---'
(cd "$R"; find . -printf '%y %p %l\n' | LC_ALL=C sort)
} >> "$O/layout.txt"
{
date -Is
hostname
uname -srm
qemu-system-aarch64 --version
qemu-system-aarch64 -machine help | grep -Ei 'virt +|ipq6018' || true
sha256sum emu_boot_probe.py
cat "$O/debian.sha256"
} > "$O/environment.txt"
(
cd "$W"
mkdir -p di lab
cd di
gzip -dc ../initrd.gz | cpio -id --no-absolute-filenames --no-preserve-owner '*/virtio_mmio.ko' '*/virtio_net.ko' '*/failover.ko' '*/net_failover.ko' '*/virtio-rng.ko' '*/llc.ko' '*/stp.ko' '*/bridge.ko' '*/8021q.ko' '*/garp.ko' '*/mrp.ko'
find . -type f -name '*.ko' -exec cp {} ../lab/ \;
for m in ../lab/*.ko; do echo "$m"; strings "$m" | grep '^depends='; done
) > "$O/modules.log" 2>&1
# Run VMs sequentially. On this sample the helper reports UnsupportedArch. vm.py logs the exact QEMU and curl commands and reaps each child.
cp "$S/start" "$W/lab/start"
cp "$S/watch-01" "$W/lab/watch"
chmod 755 "$W/lab/start" "$W/lab/watch"
python "$S/pack.py" > "$O/pack-01.log"
python "$S/vm.py" 01 "$O"
cp "$S/start-02" "$W/lab/start"; cp "$S/watch-02" "$W/lab/watch"; cp "$S/network" "$W/lab/network"
chmod 755 "$W/lab/start" "$W/lab/watch"
python "$S/pack.py" > "$O/pack-02.log"
python "$S/vm.py" 02 "$O"
cp "$S/watch-03" "$W/lab/watch"
chmod 755 "$W/lab/watch"
python - <<'PY'
from pathlib import Path
# A locally administered address matching the VM and three consecutive lab addresses.
b=b''.join(bytes.fromhex('5254000203')+bytes([i]) for i in range(1,5))
Path('_work/lab/nic.bin').write_bytes(b.ljust(131072,b'\xff'))
PY
python "$S/pack.py" > "$O/pack-03.log"
python "$S/vm.py" 03 "$O"
(
cd "$R"
echo '--- Init and LAN requirements (selected lines only) ---'
cat init etc/inittab
grep -nE 'config_get ifnames .* device|operstate|while .*all_ifaces|sleep 1$|mcs_get_bridge_iface br_device' etc/init.d/mcsd
grep -nE '(macmanage |checkmac_agent |/dev/mtdblock12|configserver|systemconf init)' etc/init.d/configinit
strings usr/sbin/macmanage | grep '^/dev/mtdblock' || :
echo '--- Document root and frontend paths (static evidence only) ---'
grep -nE '^server\.(port|document-root)|cgi-bin/sys_dev' etc/lighttpd/lighttpd.conf
grep -nE 'url: |method: |requestApi\(|location.href[[:space:]]*=' www/index.html
grep -nF 'window.location.origin+"/cgi-bin/"' www/public/js/common.js
ls -l www/cgi-bin/sys_dev
sha256sum www/index.html etc/lighttpd/lighttpd.conf usr/sbin/lighttpd
) > "$O/boot-context.txt"
for f in console.log netstat.txt interfaces.txt ps.txt probes.txt headers.raw body.raw http.raw result.json qemu.cmd curl.cmd; do
    if [ -f "$O/run-03/$f" ]; then cp "$O/run-03/$f" "$O/$f"; fi
done
python - "$O" > "$O/verification.txt" <<'PY'
import json,pathlib,sys,hashlib,datetime
o=pathlib.Path(sys.argv[1])
prev=None
for d in sorted(o.glob('run-??')):
    r=json.loads((d/'result.json').read_text())
    start,end=[datetime.datetime.fromisoformat(r[k]) for k in ('start','end')]
    assert not prev or start>=prev
    prev=end
    print(d.name, start, end, 'PID',r['pid'],'curl exit',r.get('curl_exit'),r.get('status'),'index match',r.get('index_match'))
    assert r['stop_reason']=='observation complete'
    assert b'LAB: DONE' in (d/'console.log').read_bytes()
    assert all((d/f).is_file() for f in ('probes.txt','netstat.txt','interfaces.txt','ps.txt','qemu.cmd','curl.cmd'))
    if r.get('status','').startswith('HTTP/1.1 200'):
        assert r['index_match'] and (d/'body.raw').read_bytes()==pathlib.Path('_work/rootfs/www/index.html').read_bytes()
        assert (d/'http.raw').read_bytes()==(d/'headers.raw').read_bytes()+(d/'body.raw').read_bytes()
        print('Response matches firmware www/index.html, SHA256:',r['body_sha256'])
print('Sequential VM execution and raw logs verified.')
PY
cat "$O/verification.txt"
