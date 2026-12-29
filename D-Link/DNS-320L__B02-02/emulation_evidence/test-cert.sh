#!/usr/bin/env bash
set -eu
umask 077
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=b02.test \
    -addext 'subjectAltName=IP:127.0.0.1,IP:192.168.0.32' \
    -keyout _work/key.pem -out _work/test.pem
cat _work/key.pem _work/test.pem >_work/certificate_https_all.pem
openssl x509 -in _work/test.pem -noout -subject -dates -fingerprint -sha256
