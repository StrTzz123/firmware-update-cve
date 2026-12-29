curl -q --noproxy '*' --max-time 10 -ksSv --http1.1 --connect-to 192.168.0.200:443:127.0.0.1:37245 -D out/serial1/logo.headers -o out/serial1/logo.body 'https://192.168.0.200/img/logo.png?v=1'
