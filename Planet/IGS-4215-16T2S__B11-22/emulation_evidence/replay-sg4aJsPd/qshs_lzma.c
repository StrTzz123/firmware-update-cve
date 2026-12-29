/* Decode LZMA-alone blocks in these two qshs v3.1 images for unsquashfs. */
#include <lzma.h>
#include <stdint.h>
#include <zlib.h>
int uncompress(unsigned char *dst, unsigned long *dstlen,
               const unsigned char *src, unsigned long srclen) {
    if (srclen > 1 && src[0] == 0x78) {
        unsigned long n=srclen;
        return uncompress2(dst,dstlen,src,&n);
    }
    lzma_stream s = LZMA_STREAM_INIT;
    if (lzma_alone_decoder(&s, 16UL<<20) != LZMA_OK) return -4;
    s.next_in=src; s.avail_in=srclen; s.next_out=dst; s.avail_out=*dstlen;
    lzma_ret r = lzma_code(&s, LZMA_FINISH);
    *dstlen=s.total_out;
    lzma_end(&s);
    return r == LZMA_STREAM_END ? 0 : -3;
}
