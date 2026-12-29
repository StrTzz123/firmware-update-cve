#!/bin/sh
# /lab/mon2.sh <label> (run through /lab/ash): process watcher + uploaded-file watcher; output -> ttyS1
(
  last=""
  while :; do
    cur="$(ps w 2>/dev/null | grep -E 'upgrade-app|sysupgrade|mtd ' | grep -v grep)"
    if [ "$cur" != "$last" ]; then echo "--- [$1] ps @$(cut -d. -f1 /proc/uptime)s ---"; echo "$cur"; last="$cur"; fi
    sleep 1
  done
) &
(
  while [ ! -f /tmp/upgrade_sw.bin ]; do sleep 1; done
  sleep 5
  echo "--- [$1] /tmp/upgrade_sw.bin @$(cut -d. -f1 /proc/uptime)s ---"
  ls -l /tmp/upgrade_sw.bin
  md5sum /tmp/upgrade_sw.bin /lab/poc/img_B.bin
  echo "md5 of the first $(wc -c < /lab/poc/img_B.bin) bytes of the stored file (image size):"
  head -c $(wc -c < /lab/poc/img_B.bin) /tmp/upgrade_sw.bin | md5sum
  echo "head:"; hexdump -C -n 64 /tmp/upgrade_sw.bin | head -4
  echo "tail:"; tail -c 96 /tmp/upgrade_sw.bin | hexdump -C
) &
echo "mon2 started ($1)"
