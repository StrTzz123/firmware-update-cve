#!/bin/sh
# Run in the emulated device (vendor BusyBox sh): feed one PoC package to the vendor recovery-mode
# CGI exactly as the vendor httpd would (multipart/form-data, part "System") and keep its HTTP
# response.  The vendor's own log lines go to /dev/console.
# usage: cgi_run.sh <package.z> <tag>
B=----B16PoCBoundary7f3a9c
printf '%b' "--$B\r\nContent-Disposition: form-data; name=\"System\"; filename=\"firmware.z\"\r\nContent-Type: application/octet-stream\r\n\r\n" > /tmp/body_$2
cat "$1" >> /tmp/body_$2
printf '%b' "\r\n--$B--\r\n" >> /tmp/body_$2
cd /tmp
echo "CGI_$2 start: $(wc -c < /tmp/body_$2) bytes on stdin, sha256 $(sha256sum "$1" | cut -c1-16)"
REQUEST_METHOD=POST QUERY_STRING='page=upgrade&action=submit' CONTENT_TYPE="multipart/form-data; boundary=$B" \
CONTENT_LENGTH=$(wc -c < /tmp/body_$2) REMOTE_ADDR=192.168.1.100 \
/webroot/cgi-bin/ota-upgrade-cgi < /tmp/body_$2 > /tmp/cgi_$2.out 2>&1
echo "CGI_$2_rc=$? response_bytes=$(wc -c < /tmp/cgi_$2.out)"
echo "CGI_$2 response:"; tr -d '\r' < /tmp/cgi_$2.out | grep -aoE '<h2[^>]*>[^<]*</h2>|OTA Error[^<]*|OTA: [^<]*|Successful[^<]*|Failed[^<]*|<title>[^<]*</title>' | head -6
echo "CGI_$2 done"
