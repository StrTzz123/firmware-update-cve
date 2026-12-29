#!/bin/bash
source "$HOME/lab_runs/B09-29/out/verify/env.sh"
mkdir -p "$O" "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$W/rootfs" "$W/apps"
date -u -Is
sha256sum sample.fw >"$O/sample.sha256"
sha256sum emu_boot_probe.py >"$O/helper.sha256"
qemu-system-aarch64 --version
"$PY" emu_boot_probe.py --help >"$O/helper-help.txt" 2>&1
gzip -dc sample.fw > "$W/layer.tar"
tar -xf "$W/layer.tar" -C "$W" --no-same-owner ./image
tail -c +65 "$W/image/smg500_initrd" >"$W/initrd.gz"
gzip -dc "$W/initrd.gz" > "$W/root.ext2"
debugfs -R "rdump / $W/rootfs" "$W/root.ext2" >"$O/rdump.log" 2>&1
test -x "$W/rootfs/bin/busybox"
test -f "$W/rootfs/etc/config/cfg.yaml"
for p in fs fs_upd; do
  gzip -dc "$W/image/smg500_$p" > "$W/$p.tar"
  tar -xf "$W/$p.tar" --no-same-owner --same-permissions -C "$W/apps"
done
{
  date -u -Is; cat "$O/sample.sha256"; file sample.fw
  cd "$W"
  file layer.tar image/* initrd.gz root.ext2 fs.tar fs_upd.tar
  cat image/{version,buildinfo}; strings image/smg500_kernel | grep -m 1 '^Linux version ' || :
  sha256sum image/* root.ext2
  tar -tvf layer.tar
  debugfs -R stats root.ext2
  debugfs -R 'ls -l /dev' root.ext2
  echo '--- binaries and ELF headers ---'
  file rootfs/sbin/init
  for p in rootfs/{bin/busybox,usr/bin/fr,usr/bin/cf} apps/fs/{webspp,mgapp,libwebs.so,cfgmngr,msgcore,networkd,swctrl,sysmon,mod_conf,snmpd,pa_h323,pa_ipnet,update_dhcp}; do
    file "$p"
    readelf -h "$p"
  done
  echo '--- rdump inventory under rootfs (no symlink traversal) ---'
  find rootfs -printf '%M %s %p %l\n' | sort
  for p in fs.tar fs_upd.tar apps/fs/{app.tar,webs.tar.gz,rclnt.tar.gz,clish/*.tar.gz}; do
    echo "--- $p ---"; file "$p"; tar -tvf "$p"
  done
} >"$O/layout.txt" 2>&1
echo "rootfs=$W/rootfs"
rc=0
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-29/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
) || rc=$?
echo "$rc" > "$O/boot.exit"
tail -n 4 "$O/boot.log"
if [ ! -s "$O/boot.json" ]; then
  "$PY" - <<'PY'
from pathlib import Path
import os,json
o=Path(os.environ['O'])
log=(o/'boot.log').read_text(errors='replace').strip()
try:
    obj=json.loads(log)
    obj['source']='Copied from helper stdout'
except ValueError:
    obj={'source':'prepare.sh, derived from boot.log and boot.exit. The helper did not emit JSON.',
         'outcome':'HelperException' if 'Traceback' in log else 'MissingJSON',
         'exit':int((o/'boot.exit').read_text()), 'error':log.splitlines()[-1] if log else None,
         'host_port':None, 'probes':[]}
(o/'boot.json').write_text(json.dumps(obj,indent=2)+'\n')
PY
fi
date -u -Is
