#!/bin/bash
set -eu
mkdir -p _work/extra/etc/rc.d/rc3.d
install -m 755 out/S98observe _work/extra/etc/rc.d/rc3.d/S98observe
(cd _work/extra && printf '%s\n' etc/rc.d/rc3.d/S98observe | cpio --quiet -o -H newc --owner=0:0) >_work/observe.cpio
cat _work/iso/images/initrd.img _work/observe.cpio >_work/observed.img
