#!/usr/bin/env bash
set -eu
name=$1
dir="$O/$name"
mkdir -p "$dir"
cd "$dir"
read -r http https < <(python - <<'PY'
import socket
a,b=socket.socket(),socket.socket()
for s in a,b: s.bind(('127.0.0.1',0))
print(a.getsockname()[1],b.getsockname()[1])
PY
)
echo "$http $https" > ports.txt
cmd=(qemu-system-aarch64 -name "B10-30-$name" -machine virt,gic-version=2 -cpu cortex-a72 -accel tcg -m 1024M -smp 3 -display none -no-user-config -nodefaults -no-reboot -monitor none
 -kernel "$W/linux" -initrd "$W/$name.cpio" -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/lab/boot loglevel=7 panic=-1'
 -netdev "user,id=lan,restrict=on,ipv6=off,net=192.168.10.0/24,host=192.168.10.2,dhcpstart=192.168.10.15,hostfwd=tcp:127.0.0.1:$http-192.168.10.1:80,hostfwd=tcp:127.0.0.1:$https-192.168.10.1:443"
 -device virtio-net-device,netdev=lan,mac=52:54:00:10:30:01 -device virtio-rng-device
 -serial file:"$dir/console.log" -serial file:"$dir/observe.log")
printf '%q ' "${cmd[@]}" > command.txt; echo >> command.txt
date -Is > timeline.txt
"${cmd[@]}" > qemu.log 2>&1 </dev/null &
pid=$!
echo "$pid" > pid.txt
finish_vm() {
 trap - EXIT INT HUP TERM
 if kill -0 "$pid" 2>/dev/null; then
   kill -TERM "$pid" || :
   for t in {1..40}; do kill -0 "$pid" 2>/dev/null || break; sleep .25; done
   if kill -0 "$pid" 2>/dev/null; then kill -KILL "$pid" || :; fi
 fi
 rc=0; wait "$pid" || rc=$?
 echo "QEMU exit=$rc" >> timeline.txt; date -Is >> timeline.txt
}
trap finish_vm EXIT
trap 'exit 1' INT HUP TERM
for i in $(seq 1 240); do
 kill -0 "$pid" 2>/dev/null || break
 [ ! -e "$W/stop-$name" ] || break
 sleep 1
done
