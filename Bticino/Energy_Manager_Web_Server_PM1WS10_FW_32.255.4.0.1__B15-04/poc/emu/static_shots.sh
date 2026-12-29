#!/usr/bin/env bash
# Render the three static-evidence screenshots (image/1-3.png) from the real javap listings produced by disasm.sh.
# usage: static_shots.sh <report_dir>      (listings expected in <report_dir>/_work/asm/)
set -eu -o pipefail
RD="$1"; W="$RD/_work"; RP=$W/asm/com.hsyco.RequestProcessor.asm; AC=$W/asm/com.hsyco.Access.asm
A=$W/asm/plugins.wsmeasure.user.asm
IMG=$RD/image; mkdir -p "$IMG" "$W/shots"
MS="python3 -I $RD/poc/emu/mkshot.py"
SH="python3 $HOME/FirmwareUpdateAudit/tools/shot/shot.py"

# 1.png - upload(): *.zip branch (no validation) and firmware-jar branch (checkpoint only, rename result discarded)
$MS "$W/shots/s1.json" "$IMG/1.png" \
  "wsmeasure.jar!plugins/wsmeasure/user.class - upload() offsets 364-459 and 524-592; validateJarUpload() offsets 24-35 and 113-135" \
  --hl "$A:43417-43420" --hl "$A:43447-43459" --hl "$A:43498-43499" --hl "$A:43516-43519" --hl "$A:16435-16444" \
  "$A:43233-43234" "$A:43417-43461" "$A:43490-43518" "$A:16379-16380" "$A:16383-16390" "$A:16435-16445"
$SH "$W/shots/s1.json"

# 2.png - unzip(): the Zip-Slip (entry name used verbatim in new File("plugins", name))
$MS "$W/shots/s2.json" "$IMG/2.png" \
  "wsmeasure.jar!plugins/wsmeasure/user.class - unzip() javap offsets 8-175 (user.java:10506-10534): Zip-Slip" \
  --hl "$A:43679-43693" --hl "$A:43701" "$A:43651-43652" "$A:43657-43738" "$A:43742-43758"
$SH "$W/shots/s2.json"

# 3.png - request path and gates: handler dispatch, session-only gate, no role parameter
$MS "$W/shots/s3.json" "$IMG/3.png" \
  "request path: user.httpRawEvent() offsets 295-303/381-393 -> RequestProcessor.httpRaw() 0-30 -> authorizationCheck() 11-38,149-170 -> Access.checkFilesRequest()" \
  --hl "$A:4163-4166" --hl "$A:4201-4206" --hl "$RP:26819-26825" --hl "$RP:6551-6554" --hl "$RP:6614-6615" --hl "$AC:1443-1446" \
  "$A:4163-4166" "$A:4201-4206" "$RP:26811-26825" "$RP:6544-6554" "$RP:6604-6615" "$AC:1437-1443"
$SH "$W/shots/s3.json"
rm -f "$IMG"/*.html
ls -la "$IMG"
