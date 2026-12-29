/* Minimal volatile x16 NOR model for a board-compatibility experiment.
   Only a command subset is present. Not suitable for validating upgrades. */
#include <string.h>
typedef struct {
    uint64_t (*read)(void *,uint64_t,unsigned);
    void (*write)(void *,uint64_t,uint64_t,unsigned);
    void *read_attrs,*write_attrs;
    int endianness;
    struct {unsigned min,max;bool unaligned;void *accepts;} valid;
    struct {unsigned min,max;bool unaligned;} impl;
    char spare[128];
} Ops;
extern void memory_region_init_io(void *,void *,const Ops *,void *,const char *,uint64_t);
static int raw_sys;
static int flash_mode, ident, programming, erasing;
#define NOR_SIZE (16u<<20)
static uint8_t nor[NOR_SIZE];
static unsigned writes;
static uint64_t nor_read(void *opaque,uint64_t addr,unsigned n) {
    if(ident==2) {
        static const uint8_t cfi[256]={
            [0x10]='Q','R','Y',2,0,0x40,0,[0x1b]=0x27,0x36,
            [0x27]=24,2,0,5,0,1,127,0,0,2,[0x40]='P','R','I','1','3'
        };
        return cfi[(addr>>1)&0xff];
    }
    if(ident) {
        switch(addr & 0xffff) {
        case 0: return 1;
        case 2: return 0x227e;
        case 0x1c: return 0x2221;
        case 0x1e: return 0x2200;
        default: return 0;
        }
    }
    uint64_t v=0;
    for(unsigned i=0;i<n;i++) v=(v<<8)|nor[(addr+i)%NOR_SIZE];
    return v;
}
static void nor_write(void *opaque,uint64_t addr,uint64_t value,unsigned n) {
    if(writes++<48) fprintf(stderr,"NOR +%08lx <- %08lx size=%u\n",(unsigned long)addr,(unsigned long)value,n);
    if(programming) {
        if(addr>=sizeof(data))
            for(unsigned j=0;j<n;j++) nor[(addr+j)%NOR_SIZE]&=(uint8_t)(value>>(8*(n-1-j)));
        programming=0;return;
    }
    switch(value&255) {
    case 0xf0:case 0xff: ident=0;erasing=0;break;
    case 0x98:ident=2;break;
    case 0x90:ident=1;break;
    case 0xa0:programming=1;ident=0;break;
    case 0x80:erasing=1;break;
    case 0x30:if(erasing && addr>=sizeof(data)) memset(nor+(addr&~0x1ffffULL),0xff,0x20000);
              erasing=0;ident=0;break;
    }
}
static const Ops nor_ops={.read=nor_read,.write=nor_write,.valid={1,4,true,NULL},.impl={1,4,false}};
static void init_nor(void *sys) {
    memset(nor,255,sizeof(nor));
    memcpy(nor,data,sizeof(data));
    if(raw_sys){
        FILE *fp=fopen("sample.fw","rb");
        if (!fp || fread(nor+sizeof(data),1,0x50c9c3,fp)!=0x50c9c3)abort();
        fclose(fp);
        fprintf(stderr,"NOR trial: raw BDCO SYS at +0x80000 (no file metadata)\n");
    }
    memory_region_init_io(&rom,NULL,&nor_ops,NULL,"bd-nor",sizeof(nor));
    memory_region_add_subregion_overlap(sys,0x1c000000,&rom,10);
}
