#!/usr/bin/env bash
set -eu
cd "$O/$1"
read -r hp sp < ports.txt
ss -ltnp "( sport = :$hp or sport = :$sp )" > host-ss.txt
grep -q "pid=$(cat pid.txt)," host-ss.txt || exit 1
mkdir -p "$2"; cd "$2"
: > probes.txt; : > summary.txt
probe_url() {
  local scheme=$1 port=$2 path=$3 label=$4 rc=0
  local -a cmd=(curl -q --noproxy '*' -sS -i --http1.1 -H 'Host: 192.168.10.1' -H 'Connection: close' --connect-timeout 4 --max-time 18)
  if [ "$scheme" = https ]; then cmd+=(-k); fi
  cmd+=("$scheme://127.0.0.1:$port$path")
  date -Is >> probes.txt; printf '%q ' "${cmd[@]}" >> probes.txt; echo >> probes.txt
  "${cmd[@]}" > "$label.http" 2> "$label.err" || rc=$?
  cat "$label.http" "$label.err" >> probes.txt
  echo >> probes.txt; echo "curl exit=$rc" >> probes.txt
  printf '%s %s rc=%s bytes=%s ' "$scheme" "$path" "$rc" "$(wc -c < "$label.http")" >> summary.txt
  head -n1 "$label.http" | tr -d '\r\n' >> summary.txt
  cat "$label.err" >> summary.txt
  echo >> summary.txt
}
probe_url http "$hp" / http-root
probe_url https "$sp" / https-root
if [ "${3:-}" = luci ]; then
 for proto in http https; do
  port="$hp"; [ "$proto" = http ] || port="$sp"
  if grep -aEq 'URL=/cgi-bin/luci|^Location: (/cgi-bin/luci|https?://192\.168\.10\.1/cgi-bin/luci)' "$proto-root.http"; then
   probe_url "$proto" "$port" /cgi-bin/luci "$proto-luci"
  fi
 done
fi
cat summary.txt
