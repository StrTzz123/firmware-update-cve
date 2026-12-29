curl -q --noproxy '*' --http1.1 -sS --raw -i --connect-timeout 5 --max-time 150 -H 'Host: 192.168.0.1' -H 'Connection: close' -H Expect: -w '%{http_code} %{size_download} %{time_total}
' -u admin:airlive http://127.0.0.1:46349/
