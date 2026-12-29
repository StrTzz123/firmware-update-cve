#!/usr/bin/env bash
set -eu
k="$HOME/datasets/kernels/arm_virt"
{
    date -Is
    hostname
    uname -srm
    command -v python binwalk 7z unsquashfs qemu-system-arm curl file readelf ss
    python --version
    qemu-system-arm --version
    curl -q --version
    sha256sum emu_boot_probe.py "$k"/{vmlinuz-6.1.0-50-armmp,config-6.1.0-50-armmp,modules/{virtio_mmio,virtio_net,failover,net_failover}.ko}
    echo '=== QEMU ARM boards ==='
    qemu-system-arm -machine help
    echo '=== vendor uImage ==='
    file _work/latest/uImage
    strings _work/latest/uImage | grep -aiE 'hi3536|arm,cortex-a7' || :
    echo '=== driver metadata ==='
    for mod in _work/latest/rootfs/driverfile/{plat,hal,comm}.ko; do
        file "$mod"; readelf -p .modinfo "$mod" | grep vermagic
    done
    echo '=== Debian guest kernel modules available in arm_virt ==='
    ls -1 "$k"/modules
    grep -E '^(CONFIG_(NETFILTER_XTABLES|IP_NF_IPTABLES|IP_NF_FILTER|IP_NF_RAW|NETFILTER_XT_MATCH_CONNLIMIT|IP_NF_TARGET_REJECT|IPV6|VIRTIO_NET|VIRTIO_MMIO|SERIAL_AMBA_PL011|DEVTMPFS|SQUASHFS|MTD|BLK_DEV_LOOP))=' "$k"/config-6.1.0-50-armmp
    echo '=== firmware startup references (line numbers in original files) ==='
    cd _work/latest/rootfs
    for src in etc/inittab sbin/rc usr/bin/{initme.sh,sh_lib.sh,driverinit.sh}; do
        echo "=== $src ==="
        grep -anE 'sysinit:|respawn:|initme.sh|mtdblock|SH_LIB_CfgFireWall|SH_LIB_RunProgress|SH_LIB_GetHttpAndHttpsPort|gszPortCfg|Http_Port=|Https_Port=|WEB_PATH=|cgi_pattern|document_root|eqtest|ifconfig |insmod .*hal.ko' "$src"
    done
    sha256sum bin/busybox program/bin/{core,daemon,mmi_client,mongoose} program/www/{cgi-bin/main-cgi,index.html}
} >out/platform.txt 2>&1
