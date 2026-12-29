set -euo pipefail
name=$1
shift
cc -Wall -shared -fPIC -O2 -o "$RUN/model.so" "$OUT/$name.c"
truncate -s 0 "$RUN/ram"
truncate -s 4G "$RUN/ram"
mkdir -p "$OUT/$name"
export QMEM="$RUN/ram" QTX="$OUT/$name/tx.bin" QIO="$OUT/$name/ssi.log"
python "$OUT/drive.py" "$name" none,memory-backend=ram0 arm1176 4096M \
    -device loader,addr=0xf070007c,data=0x6,data-len=4 -device loader,addr=0xf080007c,data=0x6,data-len=4 -device loader,addr=0xf0500028,data=0x6,data-len=4 \
    -object memory-backend-file,id=ram0,size=4G,mem-path="$RUN/ram",share=on \
    -plugin "$RUN/model.so" "$@"
rm -f -- "$RUN/ram"

