#!/bin/sh
# Lab helper (not vendor code). It runs exactly the two commands the vendor web daemon issues when the
# administrator uses the firmware page, because the CGI entry itself returns 401 in the emulated camera
# (no account database: "ERROR: 401, authentication settings are not set"):
#   CHECK_NEW_FIRMWARE -> usr/sbin/aistreamer string "/etc/init.d/auto_check_new_fw %s %d"  (%s = FW_INDEX_URL, %d = 0)
#   FIRMWARE_NETWORK   -> usr/sbin/aistreamer string "/etc/init.d/fw_auto_upgrade ENCODER"
# PATH is the one the vendor daemon runs with (from /proc/<aistreamer pid>/environ).
export PATH=/bin/:/sbin/:/usr/bin/:/usr/sbin:/usr/local/sbin:/usr/local/bin
IDX=$(sed -n "s/^FW_INDEX_URL='\(.*\)'$/\1/p" /etc/default/default.conf)
echo "[poc] vendor index URL (etc/default/default.conf:1195): $IDX"
echo "[poc] step 1: /etc/init.d/auto_check_new_fw \"$IDX\" 0"
/etc/init.d/auto_check_new_fw "$IDX" 0
echo "[poc] auto_check_new_fw exit=$?"
echo "[poc] step 2: /etc/init.d/fw_auto_upgrade ENCODER"
/etc/init.d/fw_auto_upgrade ENCODER
echo "[poc] fw_auto_upgrade exit=$?"
echo "### AUTO-DONE-1"
