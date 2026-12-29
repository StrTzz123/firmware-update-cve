#!/bin/bash
set -euo pipefail
{
  echo '=== additional ELF files ==='
  for i in _work/apps/fs/{cfgmngr,swctrl,snmpd,mod_conf,pa_h323,pa_ipnet} _work/rootfs/{usr/bin/fr,usr/bin/cf}; do
    file "$i"; readelf -h "$i"
  done
  echo '=== nested archives ==='
  for i in _work/apps/fs/{webs.tar.gz,rclnt.tar.gz,clish/*.tar.gz}; do
    echo "=== $i ==="; tar -tvzf "$i"
  done
  echo '=== image component digests ==='
  sha256sum _work/image/* _work/ramdisk
} >> "$O/layout.txt" 2>&1

