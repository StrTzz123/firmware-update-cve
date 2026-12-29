curl -q --noproxy \* -vsS --http1.1 -i --raw --connect-timeout 4 --max-time 10 -H Host:\ 192.168.0.1 -H Connection:\ close -k https://127.0.0.1:35649/ 
exit=35
