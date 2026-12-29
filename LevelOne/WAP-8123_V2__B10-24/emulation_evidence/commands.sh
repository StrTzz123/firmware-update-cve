#!/usr/bin/env bash
set -eu -o pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-24"
umask 077
B="$PWD"; W="$B/_work"; O="$B/out"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_RUNTIME_DIR="$W/tmp" PYTHONDONTWRITEBYTECODE=1
export HISTFILE=/dev/null
ulimit -c 0
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTOOLCHAIN=local GOFLAGS="-p=4 -buildvcs=false" GOMAXPROCS=4
export IOT_QEMU_MIPSEB="$W/qemu-system-mips"
export TZ=Asia/Shanghai
# Replay on Tsinghua. Each invocation writes its own directory and keeps the original evidence.
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-24/out/commands.sh'
scripts="$B/out"
O="$B/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
export B10_LOGDIR="$O"
case "${1:-all}" in all|--final-only) ;; *) echo "usage: $0 [--final-only]" >&2; exit 2;; esac
mkdir "$O"
echo "Run directory: $O"
cp "$scripts"/{guest-init.sh,observer.sh,observer-board.sh,observer-late.sh,run_vm.py,mkinitramfs.py} "$O/"
# Only the virtual machines launched by this job carry these names and work paths.
check_ours(){
  pgrep -a qemu-system | awk -v w="$W/" 'index($0,w) && / -name B10-24-/ {print}'
}
cleanup(){
  set +e
  cd "$B" || return 1
  {
    date -Is
    echo 'pgrep -a qemu-system (only lines belonging to this run)'
    check_ours
    if [[ -n "$(check_ours)" ]]; then
      echo 'Residual process, preserving work tree for inspection'
      return 1
    fi
    echo 'No matching QEMU process'
    sha256sum -c "$O/sample.sha256"
    if [[ "$W" = "$HOME/lab_runs/B10-24/_work" && ! -L "$W" ]]; then
      rm -rf -- "$W"
    fi
    [[ ! -e "$W" && ! -L "$W" ]] && echo '_work removed'
  } >"$O/cleanup.txt" 2>&1
}
if [ -e "$W" ] || [ -L "$W" ]; then echo 'Existing _work, refusing to overwrite' >&2; exit 1; fi
mkdir "$W"
mkdir -p "$W"/{tmp,data,config,cache}
trap cleanup EXIT
[[ -z "$(check_ours)" ]] || exit 1
date -Is >"$O/start.time"
sha256sum sample.fw >"$O/sample.sha256"
echo "73b2cb5148c75b40d952a1883f17928c2dd2735081595afb022d7b9c0b579ebe  sample.fw" | sha256sum -c -
7z x -o_work sample.fw >"$O"/unpack.log
binwalk _work/*.ubin >"$O"/binwalk.txt
err=0
unsquashfs -no-progress -processors 4 -d _work/rootfs _work/*.ubin >>"$O"/unpack.log 2>&1 || err=$?
if (( err )); then
  [ "$err" = 2 ] && grep -q 'dev/console' "$O"/unpack.log && [ -f _work/rootfs/sbin/init ] || exit "$err"
fi
{
  echo '## Source and container'
  file sample.fw
  sha256sum sample.fw
  7z l sample.fw
  file _work/*.ubin
  sha256sum _work/*.ubin
  cat "$O"/binwalk.txt
  unsquashfs -s _work/*.ubin
  echo '## Executables in extracted rootfs'
  (cd _work/rootfs
   for f in sbin/init sbin/procd bin/busybox sbin/ubusd sbin/netifd usr/sbin/configmanager usr/sbin/configserver usr/sbin/systemconf usr/sbin/lighttpd www/cgi-bin/parentcgi; do
     echo "### /$f"
     file "$f"
     readelf -h "$f"
   done
   sha256sum www/index.html
  )
  echo '## Original SquashFS directory, including device nodes and symbolic links'
  unsquashfs -ll _work/*.ubin
} >"$O"/layout.txt 2>&1
{
 date -Is
 hostname
 uname -srmo
 echo "cwd=$PWD"
 echo "TMPDIR=$TMPDIR"
 for c in python binwalk unsquashfs 7z qemu-system-mips curl readelf go; do command -v "$c"; done
 qemu-system-mips --version
 python -V
 go version
 curl --version
 unsquashfs -version || true
 sha256sum emu_boot_probe.py ~/datasets/kernels/mipseb/{vmlinux-4.19.0-21-4kc-malta,modules/{mii,pcnet32}.ko}
 sha256sum ~/IotAgentQemu/experiments/mvp_guardrailed_harness/{vm_substrate,family_live_backend,env_paths,resource_closure,run_dcal37_emulation_benchmark}.py
 file ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta
} >"$O"/environment.txt 2>&1
mkdir -p "$W/lab"
install -m 755 "$O"/guest-init.sh "$W/lab/init"
if [[ "${1:-all}" = all ]]; then
# Preserve harness arguments, adding local network isolation and serial logging.
cat >"$IOT_QEMU_MIPSEB" <<'WRAPPER'
#!/usr/bin/env bash
set -eu
dir="$B10_LOGDIR"
args=(-name B10-24-probe)
while [[ $# -gt 0 ]]; do
 case "$1" in
   -nic) args+=(-nic "${2/user,/user,restrict=on,ipv6=off,}"); shift 2;;
   -serial) spec=$2; path=${spec#unix:}; path=${path%%,*}
      [[ "$spec" = unix:* && "$path" = "$TMPDIR/"* ]]
      args+=(-chardev "socket,id=labserial,path=$path,server=on,wait=off,logfile=$dir/probe-console.log" -serial chardev:labserial); shift 2;;
   *) args+=("$1"); shift;;
 esac
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" >"$dir/probe-qemu.cmd"
printf '\n' >>"$dir/probe-qemu.cmd"
exec /usr/bin/qemu-system-mips "${args[@]}" 2> "$dir/probe-qemu.stderr"
WRAPPER
chmod 700 "$IOT_QEMU_MIPSEB"
rc=0
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-24/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O"/boot.json > "$O"/boot.log 2>&1) || rc=$?
echo "$rc" >"$O"/boot.exit
if [[ ! -s "$O"/boot.json ]]; then
  python -m json.tool "$O"/boot.log >"$W/from_stdout.json" && cp "$W/from_stdout.json" "$O"/boot.json || true
fi
[[ -z "$(check_ours)" ]] || exit 1
mkdir -p "$O/system"
install -m 755 "$O"/observer.sh "$W/lab/observe"
python "$O"/mkinitramfs.py >"$O"/system/pack.log
python -u "$O"/run_vm.py system 2>&1 | tee "$O"/system/run.log
fi
# Extract with original file permissions inside the private staging directory.
rc=0
(umask 000; unsquashfs -no-progress -processors 4 -d _work/original _work/*.ubin) >"$O"/unpack-original.log 2>&1 || rc=$?
if (( rc )); then
  [ "$rc" = 2 ] && grep -q 'dev/console' "$O"/unpack-original.log && [ -x _work/original/sbin/init ] || exit "$rc"
fi
mv _work/rootfs _work/first-tree
mv _work/original _work/rootfs
python - <<'PY'
from pathlib import Path
addresses=b''.join(bytes.fromhex('5254001024')+bytes([i]) for i in (1,2))
Path('_work/lab/board-mac.bin').write_bytes(addresses.ljust(65536,b'\0'))
PY
if [[ "${1:-all}" = all ]]; then
mkdir -p "$O"/board
install -m 755 "$O"/observer-board.sh "$W/lab/observe"
python "$O"/mkinitramfs.py >"$O"/board/pack.log
python -u "$O"/run_vm.py board 2>&1 | tee "$O"/board/run.log
fi
mkdir -p "$O"/late
install -m 755 "$O"/observer-late.sh "$W/lab/observe"
python "$O"/mkinitramfs.py >"$O"/late/pack.log
python -u "$O"/run_vm.py late 2>&1 | tee "$O"/late/run.log
(
 echo '### Files used by firmware boot and browser startup (rootfs relative)'
 cd _work/rootfs
 sha256sum sbin/init sbin/procd etc/init.d/configinit usr/sbin/{macmanage,systemconf,configserver,lighttpd} etc/lighttpd/lighttpd.conf www/index.html www/public/js/common.js www/desktop/views/{fit,login}/login.html www/cgi-bin/parentcgi
 echo '### Boot order and normal configuration path'
 cat etc/inittab
 ls -l etc/rc.d/S98configinit
 grep -nE 'macmanage get|^\s*\. /var/macaddr.conf|checkmac_agent|macmanage genfile|service_start /usr/sbin/(configserver|systemconf)' etc/init.d/configinit
 echo '### Board storage path referenced by macmanage'
 strings usr/sbin/macmanage | grep '^/dev/mtdblock'
 echo '### LAN and Web settings'
 grep -nE '^(lan_name|eth_phy_name|ipaddr|subnet)=' etc_ro/defconfig/def_lan.conf
 grep -nE '^server\.(document-root|port|pid-file|errorlog)' etc/lighttpd/lighttpd.conf
 echo '### Browser entry page and read-only startup query'
 grep -nE "url: 'sys_dev'|funname:'info'|action:'info'|views/(login|fit)/login.html" www/index.html
 sed -n '115,136p;568,574p' www/public/js/common.js
) >"$O"/boot-context.txt 2>&1
# Short paths are byte-for-byte copies. Keep the actual per-stage artifacts.
for pair in console.log:console.log observer.log:observer.log netstat-final.txt:netstat.txt ss-host.txt:ss-host.txt probes.txt:probes.txt probes.stderr:probes.stderr startup-info.txt:startup-info.txt summary.json:summary.json; do
  src="late/${pair%:*}"; dst="${pair#*:}"
  if [[ -f "$O/$src" ]]; then
    cp "$O/$src" "$O/$dst"
    cmp "$O/$src" "$O/$dst"
  fi
done
