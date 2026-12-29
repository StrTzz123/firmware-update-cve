/* Experimental S-channel read/write loopback for early initialization only.
   Unimplemented registers default to zero. No PHY, packet processing or DMA. */
static int schan;
static uint32_t word_at(unsigned off) {
    return (uint32_t)regs[off]<<24 | (uint32_t)regs[off+1]<<16 | (uint32_t)regs[off+2]<<8 | regs[off+3];
}
static void store_word(unsigned off,uint32_t v) {
    for(unsigned i=0;i<4;i++) regs[off+i]=(v>>(24-i*8))&255;
}
static struct {uint32_t key,word[20];unsigned valid;} slot[4096];
static unsigned operations;
static void request(void) {
    uint32_t header=word_at(0x800), reg=word_at(0x804);
    unsigned op=header>>26, len=(header>>7)&0x7f;
    if(operations++<50)fprintf(stderr,"S-CHAN TX %08x %08x op=%u len=%u\n",header,reg,op,len);
    unsigned k=(reg^(reg>>11)^(reg>>20))&4095;
    for(int j=0;j<32;j++) {
        if(!slot[k].valid||slot[k].key==reg)break;
        k=(k+1)&4095;
    }
    if(op==11||op==7) {
        store_word(0x800,(header&0x3ffffff)|((op+1)<<26));
        for(unsigned i=0;i<20;i++)
            store_word(0x804+4*i,slot[k].valid&&slot[k].key==reg?slot[k].word[i]:0);
    } else if(op==13||op==9) {
        slot[k].key=reg;slot[k].valid=1;
        for(unsigned i=0;i<20 && 4*i<len;i++)slot[k].word[i]=word_at(0x808+4*i);
    }
}
static void control(uint32_t val) {
    unsigned bit=val&31;
    uint32_t state=word_at(0x50);
    if(val&0x80)state|=1u<<bit;
    else state&=~(1u<<bit);
    if(val==0x80){request();state=(state&~1u)|2u;}
    store_word(0x50,state);
}
