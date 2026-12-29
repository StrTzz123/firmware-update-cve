/* Experimental partial BSP register model for this server's QEMU 10.2.1 x86-64
 * build only. This uses exported system-emulation internals, not a stable ABI.
 * The model owns only its synthetic I/O range. No guest CPU or code changes. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#include <stddef.h>
typedef uint64_t u64;
typedef uint32_t u32;
typedef struct Notice {void (*notify)(struct Notice *,void *); struct Notice *next,**prev;} Notice;
typedef struct {
    u64 (*read)(void *,u64,unsigned);
    void (*write)(void *,u64,u64,unsigned);
    void *read_attrs, *write_attrs;
    int endianness;
    unsigned char zero[128];
} Ops;
extern void qemu_add_machine_init_done_notifier(Notice *);
extern void *get_system_memory(void);
extern void memory_region_init_io(void *,void *,const Ops *,void *,const char *,u64);
extern void memory_region_add_subregion_overlap(void *,u64,void *,int);
int qemu_plugin_version=5;
#define SIZE 0x200000
static alignas(max_align_t) unsigned char region[4096];
static unsigned char reg[SIZE];
static FILE *tx,*io;
static unsigned count;
static unsigned char hits[SIZE];
static void record(char rw,u64 a,u64 v,unsigned n){
    if(count<12000 && hits[a]<32){
        fprintf(io,"%c 0x%08llx size %u value 0x%08llx\n",rw,(unsigned long long)(a+0x18000000),n,(unsigned long long)v);
        count++; hits[a]++;
    }
}
static void put(u64 a,u64 v,unsigned n) {
    for(unsigned i=0;i<n;i++) reg[a+n-1-i]=(v>>(8*i))&255;
}
static u64 get(u64 a,unsigned n){
    u64 v=0;
    for(unsigned i=0;i<n;i++) v=(v<<8)|reg[a+i];
    return v;
}
/* Use an otherwise idle Malta PIC input to carry UART TX-ready to the CPU. */
extern void *isa_pic;
extern void *isa_bus_from_device(void *);
extern void *isa_bus_get_irq(void *,int);
extern void qemu_set_irq(void *,int);
extern int pic_read_irq(void *);
static void *tx_irq;
static unsigned pending;
static void set_tx(unsigned state){
    if(!tx_irq || state==pending) return;
    pending=state;
    qemu_set_irq(tx_irq,pending);
    if(!pending) pic_read_irq(isa_pic);
}
static u64 rd(void *opaque,u64 a,unsigned n) {
    if(n>8 || a>SIZE-n) return 0;
    u64 v=get(a,n);
    switch(a){
    case 0x405: case 0x305: v=0x60;break; /* TX ready, RX empty */
    case 0x402: v=1;break;
    case 0x302: v=pending?2:1; set_tx(0);break;
    case 0x300c: case 0x3010: v|=pending;break;
    case 0xf03c: v|=0x10000000;break;
    case 0xf010: v|=1;break;
    case 0xf108: case 0xf208: case 0xf308: case 0xf408: v|=3;break;
    }
    record('R',a,v,n);
    return v;
}
static void wr(void *opaque,u64 a,u64 v,unsigned n){
    if(n>8 || a>SIZE-n) return;
    record('W',a,v,n);
    if(a==0x300 && !(reg[0x303]&128)){ fputc(v&255,tx);set_tx(!!(reg[0x301]&2));return;}
    put(a,v,n);
    if(a==0x301 && !(reg[0x303]&128)) set_tx(!!(v&2));
}
static const Ops ops={.read=rd,.write=wr};
static void setup(Notice *nt,void *data){
    /* Synthetic AI component directory, not a dump of a physical switch. */
    put(0,0x1051cf09,4);
    put(4,0x18001,4);  /* fixed clock selection for BSP */
    put(0xfc,0x18010000,4);
    const unsigned ids[]={0x500,0x82c,0x52d,0x50e,0x5dc};
    const unsigned pages[]={0,3,1,6,5};
    unsigned j=0x10000;
    for(unsigned i=0;i<5;i++){
        put(0x100100+(pages[i]<<12),pages[i],4);
        put(j,0x4bf00001 | (ids[i]<<8),4);
        put(j+4,(i?0x01000000:0x18000000)|0x4201,4);
        put(j+8,0x18000005|(pages[i]<<12),4);
        put(j+12,0x181000c5|(pages[i]<<12),4);
        j+=16;
    }
    put(j,15,4);
    memory_region_init_io(region,NULL,&ops,NULL,"B10-27-partial-io",SIZE);
    memory_region_add_subregion_overlap(get_system_memory(),0x18000000,region,4);
    if(isa_pic) tx_irq=isa_bus_get_irq(isa_bus_from_device(isa_pic),4);
    fprintf(io,"IRQ available %d\n",tx_irq!=NULL);
    fprintf(io,"Partial MMIO model installed\n");
}
static Notice nt={.notify=setup};
int qemu_plugin_install(u64 id, const void *info, int argc,char **argv){
    if(argc!=2 || strncmp(argv[0],"tx=",3) || strncmp(argv[1],"io=",3))return -1;
    tx=fopen(argv[0]+3,"wb"); io=fopen(argv[1]+3,"w");
    if(!tx||!io)return -1;
    setbuf(tx,NULL);setvbuf(io,NULL,_IOLBF,0);
    qemu_add_machine_init_done_notifier(&nt);
    return 0;
}
