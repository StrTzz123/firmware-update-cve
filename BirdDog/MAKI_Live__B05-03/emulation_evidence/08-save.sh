set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
"$PY" out/verify.py plus >out/validation.txt
for f in console.log netstat.txt probes.txt host-ss.txt ps.txt requests.json state.json integrity.json; do cp "out/plus/$f" "out/$f"; done
{
  date -u
  uname -srm
  "$PY" -V
  git -C "$HOME/IotAgentQemu" rev-parse HEAD
  sha256sum emu_boot_probe.py
  cat out/qemu-version.txt
  head -n1 out/arm-machines.txt
  cat out/parts.txt
  for f in out/{vendor,aligned}.qmp; do echo "$f"; grep -o 'R15=[a-f0-9]*' "$f" || true; done
  echo '== guest ABI =='
  grep 'Flags:.*hard-float ABI' out/layout.txt | sort | uniq -c
  echo '== file type counts in staged tree =='
  awk '/^== rootfs/{v=1;next}v{n[$1]++}END{for(k in n)print k,n[k]}' out/layout.txt
  echo '== template and user space inputs =='
  sha256sum _work/rootfs/{init,etc/init.d/rcS,app/shell/start.sh,app/service/appmain,app/bin/httpd,app/bin/lighttpd}
  echo '== image and kernel module check =='
  sha256sum -c out/images.sha256
} >out/environment.txt
sha256sum -c out/sample.sha256 >out/sha256-after.txt
