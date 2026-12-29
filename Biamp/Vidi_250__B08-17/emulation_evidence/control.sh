# shellcheck shell=sh
sleep 55
snapshot 4
sleep 5
echo '== End of firmware-only sampling. Isolated httpd comparison =='
if ! netstat -lnt | grep -q ':80 '; then
    mkdir -p /lab/empty
    /usr/sbin/httpd -f -p 80 -h /lab/empty &
    controlpid=$!
    sleep 2
    snapshot 5
    sleep 5
    kill "$controlpid" 2>/dev/null
    wait "$controlpid" 2>/dev/null
    echo '== End of comparison =='
else
    echo 'Web port already in use. Skip comparison.'
fi
