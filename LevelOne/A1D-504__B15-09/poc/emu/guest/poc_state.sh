#!/bin/sh
# Lab helper (not vendor code): print what the vendor update chain left behind on the emulated camera.
# $1 = step number (only used for the end marker).
echo "### PoC state $1"
echo "[state] uid=$(id)"
echo "[state] firmware: $(cat /etc/default/firmware_version.conf)"
P=$(pidof aistreamer)
if [ -n "$P" ]; then
  echo "[state] aistreamer pid $P, PATH: $(tr '\0' '\n' < /proc/$P/environ | grep ^PATH)"
else
  echo "[state] aistreamer not running"
fi
for m in /var/run/PWNED_INDEX_SOURCE /var/run/PWNED_AUTO_UPGRADE /var/run/PWNED_HTTP_UPLOAD; do
  if [ -f $m ]; then
    echo "[state] MARKER $m = '$(cat $m)'  <- written by attacker-supplied shell code"
  else
    echo "[state] marker $m : absent"
  fi
done
echo "[state] /var/run/Fail: '$(cat /var/run/Fail 2>/dev/null)'   /var/run/fw_status: '$(cat /var/run/fw_status 2>/dev/null)'"
if [ -f /tmp/check_new_fw_result ]; then
  echo "[state] /tmp/check_new_fw_result (what the CGI returns to the browser):"
  sed 's/^/[state]   /' /tmp/check_new_fw_result
fi
if [ -f /tmp/firmware_auto_download_index.txt ]; then
  echo "[state] index file as stored by wget (sha256 $(sha256sum /tmp/firmware_auto_download_index.txt | cut -d' ' -f1)):"
  head -8 /tmp/firmware_auto_download_index.txt | sed 's/^/[state]   /'
fi
if ls /tmp/poc_nand/* >/dev/null 2>&1; then
  echo "[state] images the vendor updater streamed into 'nandwrite -p <mtd> -' (captured by the stub; the stub"
  echo "[state] printed the sha256 on the console when the write finished):"
  for f in /tmp/poc_nand/*; do
    if [ $(wc -c < $f) -gt 1000000 ]; then
      echo "[state]   $f  $(wc -c < $f) bytes"
    else
      echo "[state]   $f  $(wc -c < $f) bytes  sha256=$(sha256sum $f | cut -d' ' -f1)"
    fi
  done
fi
ls -l /tmp/new_fw.bin /tmp/download.tgz /mtd_backup/firmware_backuptop* 2>&1 | sed 's/^/[state]   /'
echo "### END-STATE-$1"
