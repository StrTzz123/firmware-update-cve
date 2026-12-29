#!/bin/bash
set -euo pipefail
umask 077
# Per-run loopback certificate and standard DH parameters for the isolated VM.
openssl req -new -x509 -newkey rsa:2048 -noenc -keyout "$w/server.key" -out "$w/server.crt" -days 2 \
  -subj '/CN=localhost' -addext 'subjectAltName=IP:127.0.0.1,DNS:localhost' -addext 'extendedKeyUsage=serverAuth' \
  2>"$w/openssl.log"
openssl genpkey -genparam -algorithm DH -pkeyopt group:ffdhe2048 -out "$w/dh1024.pem"
{ openssl x509 -in "$w/server.crt" -noout -subject -dates -ext subjectAltName
  openssl pkeyparam -in "$w/dh1024.pem" -noout -text
} > "$out/lab-tls.txt"
