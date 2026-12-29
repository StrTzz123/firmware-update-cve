# The original concurrent sample used port 44591. Resolve it from the new VM on replay.
set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
while kill -0 "$1" 2>/dev/null; do
  line=$(pgrep -a qemu-system | grep -F "$W/tmp/mvp_" | head -1 || true)
  if [ -n "$line" ]; then
    printf '%s\n' "$line" >out/helper-qemu.txt
    port=$(printf '%s' "$line" | sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:80(,| ).*/\1/p')
    if [ -n "$port" ]; then
      ss -lntp "sport = :$port" >out/helper-ss.txt
      if grep -q "pid=${line%% *}," out/helper-ss.txt; then
        curl -q --noproxy '*' --max-time 6 -siS -H 'Host: 192.168.0.1' "http://127.0.0.1:$port/" >out/helper-curl.txt 2>&1 && break
      fi
    fi
  fi
  sleep 1
done
