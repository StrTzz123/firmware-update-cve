#!/bin/bash
set -euo pipefail
cd "$LAB"
python out/check-libs.py > out/link-check.txt
G=_work/guest
for name in libubox libuci libspiarm; do
  target=$name
  if [ "$name" != libspiarm ]; then target=$name.quad; fi
  # No implementations, no exports, no modifications to the firmware ELF.
  clang --target=armv7-linux-gnueabihf -mfloat-abi=hard -fuse-ld=lld -nostdlib -shared \
    -fPIC -Wl,-soname,"$name.so" -x c /dev/null -o "$G/flash/apps/$target.so"
  file "$G/flash/apps/$target.so"
  readelf --dyn-syms -W "$G/flash/apps/$target.so"
  cp "$G/flash/apps/$target.so" "$G/lib/$name.so"
done
