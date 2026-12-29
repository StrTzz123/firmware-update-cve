set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
sha256sum -c out/sample.sha256
unzip -l sample.fw >out/archive.txt
unzip -p sample.fw 'BD_MAKI_Live_FW6.1.116/BD_MAKI_Live_FW6.1.116.img' >_work/maki.img
file _work/maki.img >out/image.txt
od -Ax -tx1z -N 512 _work/maki.img >>out/image.txt
HOME="$W" binwalk _work/maki.img >out/binwalk.txt 2>&1 || cat out/binwalk.txt
"$PY" out/parts.py >out/parts.txt
ubireader_display_info _work/app.ubi >out/ubi.txt 2>&1
ubireader_extract_files -o _work/ubi _work/app.ubi >out/ubi-extract.log 2>&1
cpio -itv <_work/ram.cpio >out/ramfs.txt
mkdir -p _work/rootfs
(cd _work/rootfs && cpio -idm --no-absolute-filenames --no-preserve-owner <../ram.cpio >../../out/cpio.log 2>&1)
