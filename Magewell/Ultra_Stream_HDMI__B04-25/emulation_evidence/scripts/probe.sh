#!/bin/bash
source out/scripts/env.sh
test -s "$W/e/rootfs/usr/sbin/nginx"
guard_vm
{ date -Is; project_vms; echo "no B04-25 qemu-system process"; } > "$O/before-probe.txt"
(
  for (( n=0; n<180; n++ )); do
    line=$(pgrep -a qemu-system | grep -F "$TMPDIR/mvp_microvm_" | head -n 1 || true)
    port=$(echo "$line" | sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:8080([ ,].*)?$/\1/p')
    if [[ -n "$port" ]]; then
      pid=${line%% *}
      { date -Is; echo "$line"; ss -ltnp | grep -F "pid=$pid," || true; } > "$O/helper-8080.txt" 2>&1
      for delay in 9 12; do
        sleep "$delay"
        if pgrep -a qemu-system | grep -Fqx "$line"; then
          { date -Is; echo "curl GET / 127.0.0.1:$port"
            curl -q --noproxy '*' -siS --max-time 4 "http://127.0.0.1:$port/" || echo "curl exit=$?"
            echo
          } >> "$O/helper-8080.txt" 2>&1
          for err in "$TMPDIR"/mvp_microvm_*/qemu.stderr.log; do
            if [[ -f "$err" ]]; then cp "$err" "$O/helper-stderr.log" || true; fi
          done
        else break; fi
      done
      break
    fi
    if [[ -e "$W/end-probe" ]]; then break; fi
    sleep 1
  done
) &
watcher=$!
rc=0
(
  cd "$HOME/IotAgentQemu" || exit 1
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-25/emu_boot_probe.py \
    --rootfs "$W/e/rootfs" --probe "GET /" --json "$O/boot.json" \
    > "$O/boot.log" 2>&1
) || rc=$?
touch "$W/end-probe"
{ date -Is; echo "emu_boot_probe.py exit=$rc"; project_vms; } > "$O/after-probe.txt"
wait "$watcher" || :
guard_vm
cat "$O/boot.log"
