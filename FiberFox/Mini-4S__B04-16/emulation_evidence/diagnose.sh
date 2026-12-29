echo __DIAG_BEGIN__
cd /mnt
ulimit -c 0
ls -l /dev/rtc* /dev/fb* /dev/ttyGS* /dev/i2c* /dev/plat*
cat /proc/fb
for app in appmain linuxcom; do
    echo "----- $app -----"
    /lib/ld-linux.so.3 --list "./$app"
    if pidof "$app"; then
        echo "$app already running"
    else
        ./$app &
        pid=$!
        sleep 3
        if kill -0 "$pid" 2>/dev/null; then
            echo "$app still present after 3s, PID $pid"
        else
            wait "$pid"
            echo "$app exit=$?"
        fi
    fi
done
sleep 12
cat /proc/uptime
ps
netstat -lntup
echo __DIAG_END__
