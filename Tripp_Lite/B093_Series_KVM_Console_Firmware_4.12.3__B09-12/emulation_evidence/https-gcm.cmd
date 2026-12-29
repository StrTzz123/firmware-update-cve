curl -q --noproxy \* -vsS --http1.1 -i --raw --connect-timeout 4 --max-time 10 -H Host:\ 192.168.0.1 -H Connection:\ close -k --ciphers ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384:AES128-GCM-SHA256:AES256-GCM-SHA384 https://127.0.0.1:33621/ 
exit=0
