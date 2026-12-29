#!/bin/sh
# start/stop the UC923U emulation driver (B14-02)
D=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC923U__B14-02/_work
C=$D/emu/ctl
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
stop() {
  for p in $(ps -eo pid,comm,args | awk '$2=="python" && /UC923U__B14-02\/_work\/emu_daemon.py/ {print $1}'); do kill -TERM "$p" 2>/dev/null; done
  for p in $(ps -eo pid,comm,args | awk '$2 ~ /^qemu-system-mip/ && /b14_02_emu/ {print $1}'); do kill -TERM "$p" 2>/dev/null; done
  sleep 4
  for p in $(ps -eo pid,comm,args | awk '$2 ~ /^qemu-system-mip/ && /b14_02_emu/ {print $1}'); do kill -KILL "$p" 2>/dev/null; done
}
start() {
  rm -f /tmp/b14_02_emu/vmstate.qcow2 /tmp/b14_02_emu/qemu.stderr.log /tmp/b14_02_emu/qemu.pid
  rm -rf "$C"; mkdir -p "$C"
  cd "$HOME/IotAgentQemu" || exit 1
  setsid nohup "$PY" "$D/emu_daemon.py" "$D/emu/rootfs" /tmp/b14_02_emu "$C" > "$D/emu/daemon.log" 2>&1 < /dev/null &
  sleep 40
  cut -c1-110 "$C/status.json"; echo
}
case "$1" in
  stop) stop ;;
  start) start ;;
  restart) stop; start ;;
esac
