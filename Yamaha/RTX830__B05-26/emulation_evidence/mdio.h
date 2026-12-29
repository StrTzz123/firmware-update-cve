/* Isolated MDIO register model, link down. No packet DMA. */
struct mac {
    uint32_t words[4096];
    uint16_t phy[32][32];
    uint32_t addr;
    unsigned log;
};
static struct mac macs[3];
static _Alignas(max_align_t) unsigned char macreg[3][8192];
static uint64_t mac_read(void *opaque,uint64_t offs,unsigned size){
    struct mac *m=opaque;
    return m->words[(offs>>2)&4095];
}
static void mac_write(void *opaque,uint64_t offs,uint64_t val,unsigned size){
    struct mac *m=opaque;
    uint32_t v=val;
    if(offs==0x2004){
       unsigned a=(v>>16)&31, r=(v>>21)&31;
       if(v&(1<<26)){
         v=(1<<27)|m->phy[a][r];
       }else{
         m->phy[a][r]=v & (r==0?0x7fff:0xffff);
         v=0;
       }
       if(m->log++<50)fprintf(stderr,"lab mdio %#x phy=%u reg=%u write=%#lx result=%#x\n",m->addr,a,r,val,v);
    }
    m->words[(offs>>2)&4095]=v;
}
static const __typeof__(tickops) macops={.read=mac_read,.write=mac_write,.endian=2};
static void add_mac(void *sys) {
    static const char *names[]={"lab.gmac0","lab.gmac1","lab.gmac2"};
    static uint32_t loc[]={0xf1070000,0xf1030000,0xf1034000};
    for(int k=0;k<3;k++){
        macs[k].addr=loc[k];
        for(int i=0;i<32;i++){macs[k].phy[i][0]=0x1000;macs[k].phy[i][1]=0x7809;}
        memory_region_init_io(macreg[k],NULL,&macops,&macs[k],names[k],0x4000);
        memory_region_add_subregion_overlap(sys,loc[k],macreg[k],20);
    }
}
