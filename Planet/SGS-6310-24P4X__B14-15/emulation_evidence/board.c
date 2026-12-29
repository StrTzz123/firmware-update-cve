/* Small MMIO model for this lab only. Requires the exported system interfaces of
 * Debian's QEMU 10.2.1 (MIPS, single CPU). No guest image or RAM modification.
 * No persistent flash, packet I/O or switch core is emulated. See README_run.md. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
typedef uint64_t u64;
typedef uint32_t u32;
int qemu_plugin_version=5;
typedef struct Hook { void (*cb)(struct Hook *,void *); void *links[2]; } Hook;
typedef struct {
    u64 (*read)(void*,u64,unsigned);
    void (*write)(void*,u64,u64,unsigned);
    void *with_attrs[2];
    int endian;
    struct {unsigned min,max; bool unaligned; void *accepts;} valid;
    struct {unsigned min,max; bool unaligned;} impl;
} Ops;
extern void qemu_add_machine_init_done_notifier(Hook *);
extern void *get_system_memory(void), *monitor_cur(void), *mon_get_cpu_env(void *);
extern void memory_region_init_io(void*,void*,const Ops*,void*,const char*,u64);
extern void memory_region_add_subregion_overlap(void*,u64,void*,int);
extern u32 cpu_mips_get_count(void *);
extern void cpu_mips_store_compare(void*,u32);
extern void cpu_mips_soft_irq(void*,int,int);
extern int64_t qemu_clock_get_ns(int);
static union {max_align_t align; unsigned char space[8192];} region;
static void *env;
static u32 reg[0x10000/4];
static FILE *uart[2],*logfile;
static int txirq,spi;
static unsigned long events,ticks,bytes[2];
static int64_t arm;
/* Optional anonymous NOR. The direct-read window starts at physical 0x14000000.
 * Only implement the basic SPI transactions observed in the startup path. */
#define FLASH_SIZE (32U*1024*1024)
#define FLASH_MASK (FLASH_SIZE-1U)
static unsigned char nor[FLASH_SIZE];
static int flash, addr4, wel, opcode=-1;
static u32 fa, need, skip;
static unsigned int transactions;
static union {max_align_t align; unsigned char space[8192];} flash_region;
static u64 nor_rd(void *p,u64 a,unsigned size){
    u32 v=0;
    for(unsigned i=0;i<size;i++)v=(v<<8)|nor[(a+i)&FLASH_MASK];
    return v;
}
static void nor_wr(void *p,u64 a,u64 data,unsigned size){/* command writes only */}
static const Ops nor_ops={.read=nor_rd,.write=nor_wr,.endian=1,.valid={1,4,0,NULL},.impl={1,4,0}};
static void spi_end(void){
    if(opcode==2 || opcode==0xd8 || opcode==0x20) wel=0;
    opcode=-1;
}
static void spi_byte(unsigned b){
    if(opcode<0){
        opcode=b;
        need=skip=fa=0;
        if(b==0xb7) addr4=1;
        if(b==0xe9) addr4=0;
        if(b==6) wel=1;
        if(b==4) wel=0;
        if(b==2||b==3||b==11||b==0x20||b==0xd8) need=addr4?4:3;
        if(b==11) skip=1;
        return;
    }
    if(need){
        fa=((fa<<8)|b)&FLASH_MASK;
        if(--need==0){
            if(++transactions<=15)
                fprintf(logfile,"NOR cmd=0x%02x addr=0x%08x write-enable=%d\n",opcode,fa,wel);
            if(wel && (opcode==0x20 || opcode==0xd8)){
                unsigned n=(opcode==0x20?4096:65536);
                memset(nor+(fa&~(n-1U)),255,n);
            }
        }
    } else if(skip) skip--;
    else if(opcode==2 && wel) {
        nor[fa]&=b;
        fa=(fa+1)&FLASH_MASK;
    }
}
static u32 spi_data(void){
    if(opcode==0x9f)return 0xef401900;
    if(opcode==0x05)return wel?0x02000000:0;
    if(opcode==0x35)return 0;
    if(opcode==0x15)return addr4?0x01000000:0;
    if(opcode==3||opcode==11){
        u32 n=((reg[0x1208/4]>>28)&3)+1;
        u32 v=nor_rd(NULL,fa,n);
        fa=(fa+n)&FLASH_MASK;
        return v<<(8*(4-n));
    }
    return 0xffffffff;
}

static void record(char c, u64 a, u32 v,unsigned size) {
    if (events++ < 5000)
        fprintf(logfile,"%12" PRId64 " %c %u 0x%08" PRIx64 " 0x%08x\n",qemu_clock_get_ns(1),c,size,a+0x18000000,v);
}
static void update_tx(int on){
    if(env && on!=txirq) {
        txirq=on;
        cpu_mips_soft_irq(env,2,on);
    }
}
static u64 rd(void *opaque,u64 a,unsigned size) {
    if(a>=0x10000) return 0;
    u32 v=reg[a/4];
    if(a==0xfffc && !env){
        void *mon=monitor_cur();
        if(mon) env=mon_get_cpu_env(mon);
        fprintf(logfile,"Single CPU via QMP monitor: %s\n",env?"ready":"unavailable");
        v=env?1:0;
    }
    if((a&0xfe00)==0x2000){
        unsigned off=a&255;
        if(off==0x14) v=0x60000000; /* THRE + TEMT */
        if(off==0x18) v=0xb0000000;
        if(off==8) {
            v=(!(a&256) && txirq)?0x02000000:0x01000000;
            if(!(a&256)) update_tx(0);
        }
        if(off==0 && !(reg[(a+12)/4]&0x80000000)) v=0;
    }
    /* Simplified controller: idle, RDID and status only. No persistent flash. */
    if(spi && a==0x1208) v|=0x08000000;
    if(flash && a==0x120c) v=spi_data();
    else if(spi && a==0x120c) {
        switch(v>>24){
        case 0x9f:v=0xef401900;break;
        case 0x05:case 0x35:case 0x15:v=0;break;
        default:v=0xffffffff;
        }
    }
    if(a==0x3204 && reg[0x3200/4])
        v=(u32)(((qemu_clock_get_ns(1)-arm)*1048576/1000000000)%reg[0x3200/4]);
    if(size==1) v=(v>>(24-8*(a&3)))&255;
    if(size==2) v=(v>>(16-8*(a&2)))&65535;
    record('R',a,v,size);
    return v;
}
static void wr(void *opaque,u64 a,u64 data,unsigned size) {
    if(a>=0x10000) return;
    u32 v=data;
    record('W',a,v,size);
    if(size==1 || size==2){
        unsigned shift=(size==1)?(24-8*(a&3)):(16-8*(a&2));
        u32 mask=(size==1?255U:65535U)<<shift;
        v=(reg[a/4]&~mask)|((v<<shift)&mask);
    }
    reg[a/4]=v;
    if(flash && a==0x1208 && (v>>30)==3)spi_end();
    if(flash && a==0x120c){
        unsigned n=((reg[0x1208/4]>>28)&3)+1;
        for(unsigned i=0;i<n;i++)spi_byte((v>>(24-8*i))&255);
    }
    if((a&0xfe00)==0x2000){
        unsigned port=(a>>8)&1, base=0x2000+port*256;
        if(!(reg[(base+12)/4]&0x80000000)){
            if(a==base && bytes[port]++ < 1048576) fputc(v>>24,uart[port]);
            if(!port && a==base+4) update_tx((v&0x02000000)!=0);
        }
    }
    /* Timer 0 interrupt vector 0x60 is IP7. CP0 Compare supplies that line.
     * Model timer period with the guest reload value, assuming 160MHz Count. */
    if(a==0x320c && env){
        reg[a/4]=v&~0x10000U;
        u32 reload=reg[0x3200/4];
        if((reg[0x3208/4]&0x10000000) && (v&0x100000) && reload){
            u32 delta=(u64)reload*160000000/1048576;
            arm=qemu_clock_get_ns(1);
            cpu_mips_store_compare(env,cpu_mips_get_count(env)+delta);
            if(++ticks<=5 || ticks%500==0)
                fprintf(logfile,"arm # %lu at %" PRId64 " ns, reload=%u, compare_delta=%u\n",ticks,arm,reload,delta);
        } else cpu_mips_store_compare(env,0);
    }
}
static const Ops ops={.read=rd,.write=wr,.endian=1,.valid={1,4,0,NULL},.impl={1,4,0}};
static void attach(Hook *h,void *opaque) {
    if(flash){
        memset(nor,255,FLASH_SIZE);
        memory_region_init_io(&flash_region,NULL,&nor_ops,NULL,"lab-nor",FLASH_SIZE);
        memory_region_add_subregion_overlap(get_system_memory(),0x14000000,&flash_region,3);
        fprintf(logfile,"NOR: volatile 32 MiB, initially FF, no boot ROM records\n");
    }
    memory_region_init_io(&region,NULL,&ops,NULL,"lab-uart-timer",65536);
    memory_region_add_subregion_overlap(get_system_memory(),0x18000000,&region,1);
    fprintf(logfile,"MMIO attached at 0x18000000, time unit ns\n");
}
static Hook hook={.cb=attach};
int qemu_plugin_install(u64 id,const void *info,int argc,char **argv){
    flash=(argc==2 && !strcmp(argv[1],"spi=nor"));
    spi=flash || (argc==2 && !strcmp(argv[1],"spi=on"));
    if((argc!=1 && !spi) || strncmp(argv[0],"dir=out/",8) || strstr(argv[0],"..")) return -1;
    char name[256];
    for(int i=0;i<3;i++){
        snprintf(name,sizeof name,"%s/%s",argv[0]+4,i==0?"uart0.log":i==1?"uart1.log":"mmio.log");
        FILE *f=fopen(name,"wb");
        if(!f)return -1;
        if(i<2){uart[i]=f; setbuf(f,NULL);}
        else {logfile=f;setvbuf(f,NULL,_IOLBF,0);}
    }
    qemu_add_machine_init_done_notifier(&hook);
    return 0;
}
