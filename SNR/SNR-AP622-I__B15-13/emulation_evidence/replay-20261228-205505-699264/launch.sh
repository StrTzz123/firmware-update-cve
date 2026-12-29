#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-13"
. out/virt.sh
[[ ${1:?run label required} =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
T=$PWD/out/$1
mkdir -p "$T"
python out/pack.py
read -r PORT TLS < <(python -c 'import socket; a,b=socket.socket(),socket.socket(); a.bind(("127.0.0.1",0)); b.bind(("127.0.0.1",0)); print(a.getsockname()[1],b.getsockname()[1])')
test "$TLS" != "$PORT"
echo "$TLS" >"$T/host_tls_port.txt"
echo "$PORT" >"$T/host_port.txt"
ARGS=("${QEMU[@]}" -machine "$MACHINE" -dtb _work/board.dtb -kernel _work/debian/linux
    -initrd _work/boot.cpio -append 'console=ttyAMA0,115200 rdinit=/init rootfstype=ramfs panic=0 loglevel=7 net.ifnames=0'
    -serial "file:$T/console.log" -serial "file:$T/guest.log"
    -netdev "user,id=n0,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:$PORT-10.0.2.15:80,hostfwd=tcp:127.0.0.1:$TLS-10.0.2.15:443" "${NETDEV[@]}")
printf '%q ' "${ARGS[@]}" >"$T/qemu.cmd"
printf '\n' >>"$T/qemu.cmd"
date -Is >"$T/timing.txt"
"${ARGS[@]}" >"$T/qemu.log" 2>&1 &
vm=$!
stop() {
  if kill -0 "$vm" 2>/dev/null; then kill -TERM "$vm" 2>/dev/null || :; fi
  rc=0; wait "$vm" || rc=$?
  echo "pid=$vm exit=$rc" >>"$T/timing.txt"; date -Is >>"$T/timing.txt"
}
trap stop EXIT
trap 'exit 130' HUP INT TERM
echo "$vm" >_work/vm.pid
probed=0
probe() {
  ss -lntp "sport = :$PORT" >"$T/host-ss.txt"
  if ! grep -q "pid=$vm," "$T/host-ss.txt"; then echo "missing QEMU listener" >&2; return 1; fi
  ss -lntp "sport = :$TLS" >"$T/host-ss-tls.txt"
  grep -q "pid=$vm," "$T/host-ss-tls.txt" || return 1
  rc=0
  curl -q --noproxy '*' -ksS -i --raw --http1.1 --connect-timeout 5 --max-time 12 -H 'Host: 192.168.0.1' -H 'Connection: close' "https://127.0.0.1:$TLS/" >"$T/$1-tls.txt" 2>"$T/$1-tls.stderr" || rc=$?
  echo "$1-tls curl_exit=$rc" >> "$T/timing.txt"
  head -c 220 "$T/$1-tls.txt"; cat "$T/$1-tls.stderr"
  rc=0
  curl -q --noproxy '*' -sS -i --raw --connect-timeout 3 --max-time 10 -H 'Host: 192.168.0.1' -H 'Connection: close' "http://127.0.0.1:$PORT/" >"$T/$1.txt" 2>"$T/$1.stderr" || rc=$?
  echo "$1 curl_exit=$rc" >> "$T/timing.txt"
  head -c 200 "$T/$1.txt"; cat "$T/$1.stderr"
}
for ((i=0; i<135; i++)); do
  kill -0 "$vm" 2>/dev/null || { cat "$T/qemu.log"; exit 1; }
  sleep 1
  if grep -q 'Kernel panic' "$T/console.log"; then tail -30 "$T/console.log"; exit 2; fi
  if [[ $probed == 0 ]] && grep -qF '[lab] ready for curl' "$T/guest.log"; then
    probe probes; probed=1
  fi
  if grep -qF '[lab] done' "$T/guest.log"; then
    probe probes-final; break
  fi
done
sed -n '/^=== listeners final/,/^=== end listeners final/{ /^===/!p; }' "$T/guest.log" >"$T/netstat.txt"
cat "$T/netstat.txt"
grep -qF '[lab] done' "$T/guest.log" || { echo "Guest collection did not finish" >&2; exit 3; }
