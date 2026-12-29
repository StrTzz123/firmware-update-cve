#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
E=out/qt242
{
  echo '--- QT242 boot package ---'
  od -Ax -tx1z "$PKG/card.cfg"
  readelf -Ws "$APP" | grep -E ' (CardApp|web_Init|websvxmain|websOpenListen|websOpenServer|fpga_init|fpga_init_altera_rbf_arm|fpga_init_xilinx_bin_fpga)$'
  echo '--- board I/O tables, .data in IPQAM_QT242.out ---'
  od -Ax -tx4 -j $((0x2110c4+0x42a04)) -N 176 "$APP"
  od -Ax -tx4 -j $((0x2110c4+0x43558)) -N 8 "$APP"
  echo '--- CPU, filesystem and init symbols, VxWorks ROM zlib +0x3045 ---'
  python "$E/rominfo.py" 'match=^usrRoot$|^usrAppInit$|^load$|^ldgz$|^ifShow$|^inetstatShow$|^ftpdInit$|^telnetdInit$|^cardBootCfgInit$|^at9g20PioWrite$|^at9g20PioReadBit$|^TaskUpdata$|^sysTffsFormat$'
  sha256sum _work/qt242/ram.bin
  echo '--- boot config names in ROM; no boot.cfg in archive ---'
  strings _work/qt242/ram.bin | grep -E '^(/tffs0/card.cfg|%s/boot.cfg|cardParaPath|cardType|entryFunc|appPath|mcuFileName|kernelFile|/mHostRoot)$'
  echo '--- separate lab fixture ---'
  cat "$E/fixture/boot.cfg"
  sha256sum "$E/fixture/boot.cfg"
} > "$E/boot-material.txt"
