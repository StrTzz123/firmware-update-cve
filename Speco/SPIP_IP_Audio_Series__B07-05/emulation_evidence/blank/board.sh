# Guest only. An erased 16 MiB storage file, with no emulated device ioctl.
echo '== LAB erased file at /dev/flash0 (no vendor driver) =='
dd if=/dev/zero bs=65536 count=256 2>/dev/null | tr '\000' '\377' > /dev/flash0
ls -l /dev/flash0
od -An -N16 -tx1 /dev/flash0
