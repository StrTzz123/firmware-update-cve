#!/usr/bin/env bash
set -euo pipefail
cd "$O"
for tag in observe storage full; do
  [[ -f "guest-$tag.log" ]] || continue
  echo "===== guest-$tag.log ====="
  awk '/^=== GUEST SNAPSHOT / {print;getline;print} /^=== netstat /,/^=== end netstat /' "guest-$tag.log"
done > netstat.txt
{
  for tag in observe storage full; do
    [[ -f "guest-$tag.log" ]] || continue
    echo "===== guest-$tag.log ====="
    awk '/^=== GUEST SNAPSHOT / {print;getline;print} /^=== guest wget /,/^wget exit=/' "guest-$tag.log"
  done
  for f in relay.log full.request full.curl.stderr full.curl.stdout; do
    [[ -f "$f" ]] || continue
    echo "===== $f ====="
    cat "$f"
  done
} > probes.txt
{
 for tag in console observe storage full; do
    echo "===== $tag.log ====="
    grep -anE 'Run /init as init process|systemd 247 running|nos.service: |mtdblock3|mount /mnt/flash failed|Restarting system|Starting nos server|Started Network Name Resolution|Statistics collection and monitoring daemon\.|B14-29\]|i2ctransfer:|ifconfig:|dcn.service:|poe uart|gpio (39|37|40) intvec|open /dev/mtd1|wdtDogInit|recv signal|comm="nos"|netconfd.service:|Startup finished|Power down' "$tag.log" || :
 done
} > milestones.txt
