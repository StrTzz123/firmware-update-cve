#!/usr/bin/env bash
# Tsinghua: bash ~/lab_runs/B06-16/out/commands.sh [--with-failures]
# Default: reproduce the successful harness + vendor-init runs sequentially.
# --with-failures adds the two historical diagnostic trials in their original order.
# All new logs go into a fresh directory so the original captures remain unchanged.
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-16"
base="$PWD"
src="$base/out"
work="$base/_work"
py="$HOME/.conda/envs/iotverify/bin/python"
export PYTHONDONTWRITEBYTECODE=1
if [[ ${1:-} == --check ]]; then
  sha256sum -c "$src/sample.sha256"
  "$py" "$src/verify.py"
  exit 0
fi
history_run=0
if [[ ${1:-} == --with-failures ]]; then history_run=1; fi
check_vm() {
  if pgrep -a qemu-system | grep -F "$base/"; then
    echo 'Task VM still active, aborting the next boot.' >&2
    return 1
  fi
}
check_vm
sha256sum -c "$src/sample.sha256"
mkdir -m 700 "$work"  # only remove _work if created by this run
out=$(mktemp -d "$src/replay-XXXXXXXX")
echo "New captures: $out"
export TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache" XDG_CONFIG_HOME="$work/config"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
cleanup_on_error() {
  if [[ -d "$work" && ! -L "$work" ]] && check_vm; then rm -rf -- "$work"; fi
}
trap cleanup_on_error EXIT
cp "$src"/{pack.py,run_vm.py,verify.py,guest-observe.sh,guest-start.sh} "$out/"
date -Is >"$out/start.txt"
pgrep -a qemu-system | grep -F "$base/" >"$out/qemu_before.txt" || true
sha256sum sample.fw >"$out/sample.sha256"
"$py" emu_boot_probe.py --help >"$out/probe_help.txt" 2>&1
file sample.fw >"$work/prefix"
7z l sample.fw >>"$work/prefix"
7z e -y -o_work sample.fw >"$out/unpack.log"
img="$work/Bivocom463-63.1.0.21.img"
root="$work/rootfs"
{ file "$img"; sha256sum "$img"; xxd -l 128 "$img"; HOME="$work" binwalk "$img"; } >>"$work/prefix" 2>&1
rc=0
unsquashfs -s -o 2097152 "$img" > "$out"/superblock.log 2>&1 || rc=$?
echo "$rc" >"$out"/superblock.status
cat "$out/superblock.log" >>"$work/prefix"
unsquashfs -lln -o 2097152 "$img" >"$out/squashfs.txt" 2>>"$out/unpack.log"
extract_layout() {
  local mask="$1" dest="$2"
  ( umask "$mask"; unsquashfs -processors 2 -no-progress -o 2097152 -d "$root" "$img" ) >>"$out/unpack.log" 2>&1
  cp "$work/prefix" "$dest/layout.txt"
  ( cd "$root"; LC_ALL=C find . -printf '%M %9s %p %l\n' | LC_ALL=C sort -k3 ) >>"$dest/layout.txt"
  ( cd "$root"; for bin in sbin/init sbin/procd sbin/ubusd bin/busybox sbin/netifd usr/sbin/confd usr/sbin/uhttpd usr/bin/lua usr/sbin/firmware_verify usr/sbin/verify_image lib/ld-uClibc-0.9.33.2.so; do
    echo "=== /$bin ==="; file "$bin"; readelf -h "$bin"
  done
  file www/cgi-bin/luci sbin/sysupgrade
  printf '\n== Web entry ==\n'; cat www/index.html
) >>"$dest/layout.txt" 2>&1
}
harness() {
  local dest="$1" rc=0
  check_vm
  (
    cd "$HOME/IotAgentQemu" || exit 1
    "$HOME/.conda/envs/iotverify/bin/python" "$HOME/lab_runs/B06-16/emu_boot_probe.py" --rootfs "$root" --probe "GET /" --json "$dest/boot.json" >"$dest/boot.log" 2>&1
  ) || rc=$?
  echo "$rc" >"$dest/boot.status"
  pgrep -a qemu-system | grep -F "$work/" >"$dest/qemu_after_probe.txt" || true
  test ! -s "$dest/qemu_after_probe.txt"
}
if (( history_run )); then
  mkdir "$out/initial"
  extract_layout 077 "$out/initial"
  harness "$out/initial"
  mv "$root" "$work/masked"
fi
extract_layout 000 "$out"
if (( history_run )); then
  stat -c '%A %n' "$work"/{masked,rootfs}/{www/index.html,www/cgi-bin/luci,usr/sbin/uhttpd} >"$out/modes.txt"
fi
export B06_OUT="$out"
{
  echo '== Firmware =='
  cat "$root"/etc/{hw_model,openwrt_release}
  echo '== Startup =='
  cat "$root"/etc/inittab
  grep -n -E 'sys_booting|System boot complete' "$root"/etc/init.d/done
  echo '== Network selection =='
  grep -e 'ifname' -e 'ipaddr' -e 'netmask' "$root"/etc/config/network
  echo '== HTTP configuration =='
  grep -E '^[[:space:]]*(list listen_|option (home|cgi_prefix|ubus_prefix|key[[:space:]]|cert[[:space:]]))' "$root"/etc/config/uhttpd
  grep -nE 'libustream|UHTTPD_(KEY|CERT)|command -s ' "$root"/etc/init.d/uhttpd
  for dependency in lib/libustream-ssl.so etc/uhttpd.crt etc/uhttpd.key usr/sbin/px5g; do
    if [[ -e "$root/$dependency" || -L "$root/$dependency" ]]; then echo "$dependency present"; else echo "$dependency absent"; fi
  done
  echo '== Firmware web entry point =='
  cat "$root/www/cgi-bin/luci"; echo
  sha256sum "$root/www/index.html"
} >"$out"/firmware.txt
"$py" - <<'VERIFY_LAYOUT' >"$out"/layout_check.txt
import os,stat,pathlib
root=pathlib.Path('_work/rootfs')
entries=(pathlib.Path(os.environ['B06_OUT'])/'squashfs.txt').read_text().splitlines()
errors=[]
for line in entries:
    expected,owner,nbytes,date,time,entry=line.split(maxsplit=5)
    name,_,link=entry.partition(' -> ')
    p=root/pathlib.Path(name).relative_to('squashfs-root')
    s=p.lstat()
    if expected!=stat.filemode(s.st_mode) or owner!='0/0' or (stat.S_ISREG(s.st_mode) and int(nbytes)!=s.st_size) or (stat.S_ISLNK(s.st_mode) and link!=os.readlink(p)):
        errors.append(line)
print('SquashFS entries including root:',len(entries))
print('Mode / size (regular file) / symlink target mismatches or archive uid:gid other than 0:0:',len(errors))
print(*errors[:10],sep='\n')
assert len(entries)==2180 and not errors
VERIFY_LAYOUT
harness "$out"
vendor_boot() {
  local dest="$1"
  check_vm
  K="$HOME/datasets/kernels"
{
  date -Is
  qemu-system-mipsel --version
  file "$K/vmlinux-4.19.0-21-4kc-malta"
  sha256sum "$K/vmlinux-4.19.0-21-4kc-malta" "$K"/malta_419_modules/{mii,pcnet32}.ko
  "$py" "$dest"/pack.py
  sha256sum "$work/vendor.cpio.gz"
} > "$dest"/pack.log 2>&1
  "$py" -u "$dest/run_vm.py" >"$dest/vm.log" 2>&1
  pgrep -a qemu-system | grep -F "$work/" >"$dest/qemu_after_vm.txt" || true
  test ! -s "$dest/qemu_after_vm.txt"
}
if (( history_run )); then
  mkdir "$out/no_nic"
  cp "$src"/{pack.py,run_vm.py,guest-observe.sh} "$src/no_nic/guest-start.sh" "$out/no_nic/"
  vendor_boot "$out/no_nic"
fi
vendor_boot "$out"
"$py" "$out/verify.py" | tee "$out/verify.txt"
{
  date -Is
  echo 'pgrep -a qemu-system (filtered to this task only)'
  matches=$(pgrep -a qemu-system | grep -F "$base/" || true)
  if [[ -n "$matches" ]]; then echo "$matches"; exit 1; fi
  echo 'matching VMs: 0'
  sha256sum -c "$out/sample.sha256"
  test "$work" = "$HOME/lab_runs/B06-16/_work" && test -d "$work" && test ! -L "$work"
  rm -rf -- "$work"
  test ! -e "$work"
  echo '_work removed'
  date -Is
} >"$out/cleanup.txt"
trap - EXIT
cat "$out/cleanup.txt"
