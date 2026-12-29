echo '--- auto_update config now:'; uci show auto_update
echo '--- strings of lib/apps/auto_update.so (the cloud auto-updater that this switch enables):'
strings /lib/apps/auto_update.so | grep -E 'no-check-certificate|sysupgrade -c|md5_checksum|nowifi.cn' | cut -c1-120
