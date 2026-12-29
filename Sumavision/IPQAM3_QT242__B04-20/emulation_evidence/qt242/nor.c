/* In-memory, erased 64 MiB x16 NOR. Command subset exercised by the BSP.
 * The ID is a model parameter. No image or host device is attached. */
#define NSIZE 0x4000000U
static unsigned char *flash;
#include "nor-state.c"
static _Alignas(max_align_t) unsigned char nor_region[4096];
static u32 seq,id_mode,programs,erases,ids;
static u64 flash_rd(void *opaque,u64 off,unsigned size){
    u32 v=0;
    if(off+size>NSIZE || size>4)return 0;
    if(id_mode){
        if(off==0)return 1;
        if(off==2)return 0x227e;
    }
    memcpy(&v,flash+off,size);
    return v;
}
static void flash_wr(void *opaque,u64 off,u64 data,unsigned size){
    if(off+size>NSIZE || size>4)return;
    u32 addr=off&0xfff,v=data&0xff;
    if(seq==3){
        for(unsigned i=0;i<size;i++)flash[off+i]&=data>>(8*i);
        programs++;seq=0;return;
    }
    if(v==0xf0 || v==0xff){id_mode=seq=0;return;}
    if(size!=2){seq=0;return;}
    switch(seq){
    case 0:seq=(addr==0xaaa && v==0xaa)?1:0;break;
    case 1:seq=(addr==0x554 && v==0x55)?2:0;break;
    case 2:
        seq=0;
        if(addr==0xaaa){
            if(v==0x90){id_mode=1;ids++;}
            if(v==0xa0)seq=3;
            if(v==0x80)seq=4;
        }
        break;
    case 4:seq=(addr==0xaaa && v==0xaa)?5:0;break;
    case 5:seq=(addr==0x554 && v==0x55)?6:0;break;
    case 6:if(v==0x30){memset(flash+(off&~0x1ffffULL),0xff,0x20000);erases++;}
           seq=0;break;
    default:seq=0;
    }
}
static const Ops nor_ops={.read=flash_rd,.write=flash_wr};
static void flash_init(void){
    flash=malloc(NSIZE);if(!flash)abort();
    memset(flash,0xff,NSIZE);
    memory_region_init_io(nor_region,NULL,&nor_ops,NULL,"lab-volatile-nor",NSIZE);
    memory_region_add_subregion_overlap(get_system_memory(),0x10000000,nor_region,10);
    fprintf(events,"blank volatile NOR 0x10000000-0x13ffffff, ID 0x01/0x227e\n");
    restore_flash();
}
