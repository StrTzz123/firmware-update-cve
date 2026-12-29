#!/bin/sh
# This file is carried inside the forged firmware image and started by upload_firmware.
id > /tmp/poc_proof.txt 2>&1
echo "started by: upload_firmware (uid $(id -u)) as $0" >> /tmp/poc_proof.txt
