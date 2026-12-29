#!/usr/bin/env bash
# Regenerate the javap listings used by static_shots.sh (the evidence behind image/1-3.png).
# usage: disasm.sh <jdk home (…/java-17-openjdk-amd64)> <extracted jar dir> <out dir>
set -eu -o pipefail
J="$1"; APP="$2"; OUT="$3"; mkdir -p "$OUT"
for c in plugins.wsmeasure.user com.hsyco.userBase com.hsyco.RequestProcessor com.hsyco.Access \
         com.hsyco.hsyco com.hsyco.FileServer com.hsyco.Configuration com.hsyco.user com.hsyco.userCode; do
  f=$(echo "$c" | tr . /).class
  "$J/bin/javap" -p -c -l -constants "$APP/$f" > "$OUT/$c.asm"
  echo "$c: $(wc -l < "$OUT/$c.asm") lines"
done
