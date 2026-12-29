#!/bin/sh
# Level-2 (qemu-user) check: run the firmware's OWN openssl (MIPS32 BE, /bin/openssl) under
# qemu-mips to prove that /etc/ssl/certs/device.key is the private key of device.crt.
# No device is involved; the rootfs is only used as the -L sysroot (read-only).
# Usage: sh qemu_user_keymatch.sh <extracted_rootfs>
set -u
R=${1:?extracted rootfs directory}
Q=$(command -v qemu-mips)
echo "# $(basename "$Q") version: $("$Q" -version | head -1)"
echo "# vendor binary: $R/bin/openssl  sha256 $(sha256sum "$R/bin/openssl" | cut -d' ' -f1)"
echo
echo "\$ qemu-mips -L $R $R/bin/openssl version"
"$Q" -L "$R" "$R/bin/openssl" version
echo
echo "\$ qemu-mips -L $R $R/bin/openssl x509 -in etc/ssl/certs/device.crt -noout -subject -issuer -dates -fingerprint -sha256"
"$Q" -L "$R" "$R/bin/openssl" x509 -in "$R/etc/ssl/certs/device.crt" -noout -subject -issuer -dates -fingerprint -sha256
echo
echo "\$ qemu-mips -L $R $R/bin/openssl x509 -in etc/ssl/certs/device.crt -noout -modulus | sha256sum     # public modulus N of the certificate"
"$Q" -L "$R" "$R/bin/openssl" x509 -in "$R/etc/ssl/certs/device.crt" -noout -modulus | sha256sum
echo "\$ qemu-mips -L $R $R/bin/openssl rsa  -in etc/ssl/certs/device.key  -noout -modulus | sha256sum     # modulus N taken from the private key"
"$Q" -L "$R" "$R/bin/openssl" rsa -in "$R/etc/ssl/certs/device.key" -noout -modulus | sha256sum
echo "\$ qemu-mips -L $R $R/bin/openssl rsa  -in etc/ssl/certs/device.key  -noout -text | head -2     # key type (no passphrase prompt: unencrypted)"
"$Q" -L "$R" "$R/bin/openssl" rsa -in "$R/etc/ssl/certs/device.key" -noout -text 2>&1 | head -2
echo "\$ qemu-mips -L $R $R/bin/openssl rsa  -in etc/ssl/certs/device.key  -noout -check"
"$Q" -L "$R" "$R/bin/openssl" rsa -in "$R/etc/ssl/certs/device.key" -noout -check 2>&1
