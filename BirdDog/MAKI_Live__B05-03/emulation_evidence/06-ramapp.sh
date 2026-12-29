set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
mkdir -p _work/extra/etc/init.d
sed -e 's|^srv_upgrade .*|echo "QEMU: /app from extracted UBI, skip srv_upgrade"|' -e 's|^guide_param .*|echo "QEMU: empty RAM parameter directories, skip guide_param"|' _work/rootfs/etc/init.d/rcS >_work/extra/etc/init.d/rcS
chmod 755 _work/extra/etc/init.d/rcS
diff -u _work/{rootfs,extra}/etc/init.d/rcS >out/rcS.diff || test $? -eq 1
bash out/05-pack.sh
