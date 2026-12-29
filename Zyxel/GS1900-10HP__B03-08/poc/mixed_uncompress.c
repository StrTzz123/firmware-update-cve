/* LD_PRELOAD shim for unsquashfs: the GS1900 SquashFS images mix LZMA-alone and zlib
 * blocks. squashfs-tools calls zlib's uncompress() for every "zlib" block, so blocks that
 * start with the LZMA-alone properties byte 0x5D are routed to liblzma instead.
 * Build: gcc -shared -fPIC -O2 mixed_uncompress.c -llzma -lz -o mixed.so
 */
#include <stddef.h>
#include <stdint.h>
#include <lzma.h>
#include <zlib.h>

int uncompress(Bytef *out, uLongf *outsize, const Bytef *in, uLong n)
{
    lzma_stream s = LZMA_STREAM_INIT;
    lzma_ret res;
    if (n < 13 || in[0] != 0x5d)
        return uncompress2(out, outsize, in, &n);
    if (lzma_alone_decoder(&s, 64ULL << 20) != LZMA_OK)
        return Z_MEM_ERROR;
    s.next_in = in; s.avail_in = n; s.next_out = out; s.avail_out = *outsize;
    res = lzma_code(&s, LZMA_FINISH);
    *outsize = s.total_out;
    lzma_end(&s);
    return res == LZMA_STREAM_END ? Z_OK : Z_DATA_ERROR;
}
