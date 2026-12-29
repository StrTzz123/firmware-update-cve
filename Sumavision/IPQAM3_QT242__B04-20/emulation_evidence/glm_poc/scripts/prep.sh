#!/usr/bin/env bash
# Rebuild the volatile lab NOR (format -> populate) exactly as in the Codex evidence
# (emulation_evidence/commands.sh), relocated under report_dir/_work/lab.
# One QEMU at a time; all state is in this directory and deleted at the end of the job.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
LAB=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Sumavision/IPQAM3_QT242__B04-20/_work/lab
cd "$LAB"
if pgrep -af '^([^ ]*/)?qemu-system-.*(QT242|B04-20)'; then echo 'QT242 already running'; exit 1; fi
echo '2f174977c5420b4f2a7c5792f8976fc273e5f841c5d2155c0824a9b1e45c4835  sample.fw' | sha256sum -c -
mkdir -p _work/qt242/tmp _work/qt242/home _work/qt242/cache
source out/qt242/env.sh
echo "== $(date -Is) unpack"
HOME="$LAB/_work/qt242/home" 7z x -y -o_work/qt242/unpack sample.fw >out/qt242/extract.log 2>&1
for gz in "$TREE"/IPQAM_QT242/*.gz; do gzip -dc "$gz" > "${gz%.gz}"; done
cmp "$ROM" "$PKG/vxworks file/vxWorks_romCompress.bin" && echo 'ROM copies identical'
echo "== $(date -Is) format"
NOR_SAVE=1 DELAYS='0.3 2 10 12' bash out/qt242/vm.sh format
grep -aF 'loaded = 0' out/qt242/format/usart0.log
sha256sum _work/qt242/flash.bin > out/qt242/format/flash.sha256
echo "== $(date -Is) reboot"
NOR_RESTORE=1 DELAYS='0.25 2 4 5' bash out/qt242/vm.sh reboot
grep -aF 'Attached to DosFs done' out/qt242/reboot/usart0.log
echo "== $(date -Is) inspect"
NOR_RESTORE=1 DELAYS='0.25 2 5 6' SCRIPT="$LAB/out/qt242/inspect.uart" bash out/qt242/vm.sh inspect
echo "== $(date -Is) install"
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 DELAYS='0.25 1.9 5 7.5' SCRIPT="$LAB/out/qt242/install.uart" bash out/qt242/vm.sh install
grep -aF 'find cardId 80' out/qt242/install/usart0.log
sha256sum _work/qt242/flash.bin > out/qt242/install/flash.sha256
echo "== $(date -Is) fixturetest"
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 WITH_CONFIG=1 DELAYS='0.25 2 6 9' SCRIPT="$LAB/out/qt242/fixture.uart" bash out/qt242/vm.sh fixturetest
grep -aF 'value = 163 =' out/qt242/fixturetest/usart0.log
echo "== $(date -Is) populate"
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 WITH_LOGIC=1 DELAYS='0.25 3 10 22 24 7' SCRIPT="$LAB/out/qt242/populate.uart" bash out/qt242/vm.sh populate
sha256sum _work/qt242/flash.bin > out/qt242/populate/flash.sha256
for num in 1222005 3984200 1127292 521032; do grep -q "value = $num =" out/qt242/populate/usart0.log; done
echo "== $(date -Is) PREP_DONE"
