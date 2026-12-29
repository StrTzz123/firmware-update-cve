#!/bin/sh
# B09-02 proof-of-concept marker. It is installed as /bin/wti_lab_marker.sh by forge_image.py and
# started once a minute by the added /etc/crontab line, i.e. by cron as root.
echo "B09-02 PoC payload ran as uid=$(id -u) on $(cat /etc/hostname) at $(date)" >> /tmp/b09-02-pwned.txt
