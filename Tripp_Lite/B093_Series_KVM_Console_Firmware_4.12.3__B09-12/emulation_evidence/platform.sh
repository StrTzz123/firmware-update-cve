#!/usr/bin/env bash
set -eu
{
    date -Is
    sha256sum sample.fw emu_boot_probe.py
    qemu-system-arm --version
    echo '== QEMU ARM board list =='
    qemu-system-arm -machine help
    echo '== Selected ARM kernel settings =='
    grep -E '^CONFIG_(AEABI|KUSER_HELPERS|VFP|ARCH_MULTI_V7|SERIAL_AMBA_PL011|VIRTIO|DEVTMPFS|BLK_DEV_INITRD|IP_PNP|NETFILTER_XTABLES|IP6?_NF_(IPTABLES|FILTER)|HW_RANDOM_VIRTIO)' "$HOME"/datasets/kernels/arm_virt/config-6.1.0-50-armmp
    echo '== Firmware configuration references =='
    cd "$W/rootfs"
    cat etc/version
    ls -l lib/ld-linux-armhf.so.3 lib/modules
    grep -nE '(/etc/config|/etc/scripts/migrate|/etc/scripts/gen-keys|/etc/netstart|/etc/rc.firewall|ioc -l|psmon )' etc/rc | grep -E 'mounting tmpfs|source |scripts/(migrate|gen-keys)|/etc/netstart|/etc/rc.firewall|ioc -l|psmon '
    cat etc/inittab etc/default/inittab
    grep -E '^(server!bind|vserver!1!directory_index|vserver!1!document_root)' etc/default/cherokee/{cherokee.conf,conf.d/https.conf}
} >"$O/platform.txt" 2>&1
