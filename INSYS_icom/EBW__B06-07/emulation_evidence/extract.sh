#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$WORK/zip"
sha256sum sample.fw > "$OUT/sample.sha256"
7z l sample.fw > "$OUT/layout.txt"
7z x -y -o"$WORK/zip" sample.fw > "$OUT/unpack.log"
(
cd "$WORK/zip"
file *
sha256sum *
for f in data* system* Monitoring*; do
  echo "== $f =="
  od -Ax -tx1z -N128 "$f"
  tail -c 96 "$f" | od -Ax -tx1z
  HOME="$WORK" binwalk "$f" || :
done
) >> "$OUT/layout.txt" 2>&1
unsquashfs -processors 2 -o 64 -d "$WORK/data" "$WORK/zip/data_EBW_2.12.22" >> "$OUT/unpack.log" 2>&1
(
cd "$WORK"
find data -printf '%M %s %p %l\n' | sort
for f in zip/system_EBW*; do
  k="${f#zip/}.Image"
  tail -c +65 "$f" | gzip -dc > "$k"
  file "$k"
  strings "$k" | grep -E '^Linux version|^console=|^root=/dev|^AT91|^at91sam' | head -35 || :
  HOME="$WORK" binwalk "$k" | grep -iE '(linux kernel|xz compressed|gzip compressed|cpio|squashfs)' || :
done
) >> "$OUT/layout.txt" 2>&1
python - <<'PY' >> "$OUT/layout.txt"
import lzma, zlib, re, pathlib, stat
w=pathlib.Path('_work')
for p in sorted(w.glob('*.Image')):
    flavor='lte' if '_L_' in p.name else 'ebw'
    d=p.read_bytes()
    config=zlib.decompress(d[d.index(b'IKCFG_ST')+8:],31)
    (w/(flavor+'.config')).write_bytes(config)
    print(p, 'kernel platform and ABI')
    print('\n'.join(x for x in config.decode().splitlines() if re.match(r'^(# )?CONFIG_(AEABI|OABI|ARCH_AT91|MACH_|CPU_ARM|INITRAMFS|CMDLINE)',x)))
    for m in re.finditer(b'\xfd7zXZ\x00',d):
        try: arc=lzma.LZMADecompressor().decompress(d[m.start():])
        except lzma.LZMAError: continue
        if not arc.startswith(b'070701'): continue
        print(p, 'XZ newc',m.start(),hex(m.start()),'unpacked length',len(arc))
        (w/(flavor+'.cpio')).write_bytes(arc)
        break
    else: raise ValueError(p)
PY
for flavor in ebw lte; do
  echo "=== $flavor initramfs ===" >> "$OUT/layout.txt"
  cpio -itv < "$WORK/$flavor.cpio" >> "$OUT/layout.txt" 2>> "$OUT/unpack.log"
done
for flavor in ebw lte; do
  mkdir -p "$WORK/$flavor"
  (cd "$WORK/$flavor"
   cpio --no-absolute-filenames --no-preserve-owner -idm < "$WORK/$flavor.cpio" >> "$OUT/unpack.log" 2>&1
   echo "=== $flavor programs ==="
   for f in init bin/busybox usr/bin/thttpd usr/bin/startup_qlmw usr/bin/daemon_start lib/ld-2.3.5.so lib/libc-2.3.5.so lib/libmoros.so ../data/dnsmasq; do
     file "$f"
     if file "$f" | grep -q 'ELF'; then
       readelf -h "$f"
       readelf -d "$f" | grep NEEDED || :
     fi
   done
  ) >> "$OUT/layout.txt" 2>&1
done
(
cd "$WORK"
echo '== data partition, excluding the uImage header =='
unsquashfs -s -o 64 zip/data_EBW_2.12.22
echo '== executable architecture and ABI evidence =='
for f in ebw/lib/libmoros.so ebw/usr/bin/thttpd ebw/lib/ld-2.3.5.so; do
  echo "$f"
  llvm-objdump -d --triple=arm "$f" | grep -E '\bsvc[[:space:]]+#0x90' | head -5 || :
done
file ebw/{init,sbin/init,usr/bin/check,usr/bin/startup_rsmall,var/web/index.cgi}
echo '== local boot and web defaults (selected lines only) =='
cat ebw/etc/inittab ebw/etc/rc
grep -E '^THTTPD_|^HTTP(S)?_LOCAL=' ebw/etc/httpd
grep -E '^IP_ETH0=|^NETMASK_ETH0=' ebw/etc/net
grep -E '^(cert|key|accept|connect)=' ebw/etc/stunnel.conf
grep -E '^(CONFIG_(ARCH_AT91|CPU_ARM|MACH_|FPE_NWFPE|XZ_DEC_ARM)|# CONFIG_AEABI)' ebw.config lte.config
echo '== extracted archives =='
sha256sum *.Image ebw.cpio lte.cpio
) >> "$OUT/layout.txt" 2>&1
