/* Optional minimal CMIC register window. No switching or frame I/O. */
static Region cmic;
static int chip;
static unsigned char regs[65536];
#include "schan.h"
static unsigned count_r[65536],count_w[65536],nr;
static uint64_t cmic_read(void *opaque,uint64_t addr,unsigned n) {
    uint64_t v=0;
    for(unsigned i=0;i<n;i++) v=(v<<8)|regs[(addr+i)&65535];
    if(addr==0x178 && n==4) v=0x0001b218;
    if(count_r[addr]++<3 && nr++<300)
        fprintf(stderr,"CMIC R +%04x (%u) = %08x\n",(unsigned)addr,n,(unsigned)v);
    return v;
}
static void cmic_write(void *opaque,uint64_t addr,uint64_t v,unsigned n) {
    if(count_w[addr]++<3 && nr++<300)
        fprintf(stderr,"CMIC W +%04x (%u) = %08x\n",(unsigned)addr,n,(unsigned)v);
    if(schan && addr==0x50 && n==4){control((uint32_t)v);return;}
    for(unsigned i=0;i<n;i++)regs[(addr+i)&65535]=(uint8_t)(v>>(8*(n-1-i)));
}
static const Ops cmic_ops={.read=cmic_read,.write=cmic_write,.valid={1,4,true,NULL},.impl={1,4,false}};
static void init_chip(void *sys) {
    memory_region_init_io(&cmic,NULL,&cmic_ops,NULL,"bd-cmic",sizeof(regs));
    memory_region_add_subregion_overlap(sys,0x08000000,&cmic,10);
}
