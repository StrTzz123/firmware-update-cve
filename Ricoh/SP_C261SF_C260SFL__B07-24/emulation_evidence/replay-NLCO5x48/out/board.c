// B07-24 limited peripheral model for QEMU TCG, single vCPU. All accesses are to guest physical RAM.
// Minimal public plugin API declarations for this machine's qemu-system-arm.
#include <stdint.h>
#include <inttypes.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdio.h>
#include <glib.h>
int qemu_plugin_version = 4;
typedef uint64_t u64;
typedef uint32_t u32;
typedef void (*memcb)(unsigned,u32,u64,void*);
extern void qemu_plugin_register_vcpu_tb_trans_cb(u64,void (*)(u64,void *));
extern size_t qemu_plugin_tb_n_insns(const void*);
extern void *qemu_plugin_tb_get_insn(const void*,size_t);
extern u64 qemu_plugin_insn_vaddr(const void*);
extern void qemu_plugin_register_vcpu_mem_cb(void*,memcb,int,int,void*);
extern bool qemu_plugin_mem_is_store(u32);
extern unsigned qemu_plugin_mem_size_shift(u32);
extern bool qemu_plugin_write_memory_vaddr(u64,GByteArray *);
extern bool qemu_plugin_read_memory_vaddr(u64,GByteArray *,size_t);
static GByteArray *buf,*word;
static FILE *logfile, *uart;
static u32 counts[65536];
static unsigned lines, ticks;
static unsigned char flash[0x1000000];
static FILE *dma;
static FILE *uart3;
static const char *state;
static void save_state(void){if(state && *state){FILE *f=fopen(state,"wb");if(f){fwrite(flash,1,sizeof flash,f);fclose(f);}}}
static void put32(u32 a,u32 v){
    g_byte_array_set_size(word,4);
    memcpy(word->data,&v,4);
    if(!qemu_plugin_write_memory_vaddr(a,word) && lines<3000) fprintf(logfile,"write failed %08x\n",a);
}
static u32 readval(u32 a,unsigned n){
    u32 v=0;
    if(n>4)n=4;
    if(qemu_plugin_read_memory_vaddr(a,buf,n))memcpy(&v,buf->data,n);
    return v;
}
static void access_io(unsigned cpu,u32 info,u64 a,void *opaque){
    if(a<0xf0000000UL || a>=0xf0800000UL)return;
    u32 pc=(uintptr_t)opaque;
    bool wr=qemu_plugin_mem_is_store(info);
    unsigned sz=1u<<qemu_plugin_mem_size_shift(info);
    if(!wr && a==0xf0004024){ticks+=64;put32(a,ticks);if(ticks>160)return;}
    if(wr){
        if(a==0xf008801c && readval(a,4)==1){
            u32 src=readval(0xf0088010,4),dst=readval(0xf0088014,4),len=readval(0xf0088018,4);
            if(len==1024 && (dst==0xf081ea20 || (src==0xf081d024 && dst<0x10000000))){
                // The DDR training test finds the edges of a data-valid window.
                // Simulated byte-lane delays: taps 4..8 work, higher delays do not.
                u32 left=readval(0xf008c9d4,4),right=readval(0xf008ca14,4);
                unsigned a0=(left&7)*4+((left>>12)&3),a1=(right&7)*4+((right>>12)&3);
                bool ok=qemu_plugin_read_memory_vaddr(src,buf,len);
                if(ok && dst==0xf081ea20){
                    if(a0<4||a0>8)buf->data[0]^=1;
                    if(a1<4||a1>8)buf->data[1]^=1;
                }
                if(ok)ok=qemu_plugin_write_memory_vaddr(dst,buf);
                put32(a,ok?0:4);
                if(ftell(dma)<524288)fprintf(dma,"DDR src=%08x dst=%08x len=%08x ok=%d\n",src,dst,len,ok);
            }
        }
        if(a==0xf008b010 && readval(a,4)==2){
            u32 sector=readval(0xf008b008,4)&0xfffff000;
            if(sector<=sizeof flash-4096)memset(flash+sector,0xff,4096);
        }
        // GMAC controller reset, MDIO management and basic PHY registers.
        // Link up, auto-negotiation complete. Isolated slirp only.
        if(a==0xf0019014)put32(a,0);
        if(a==0xf0019000 && (readval(a,4)&1))put32(a,readval(a,4)&~1u);
        if(a==0xf0018010 && (readval(a,4)&1)){
            u32 cmd=readval(a,4),reg=(cmd>>6)&31;
            static u32 phy[32]={[0]=0x1000,[1]=0x782d,[2]=0x1234,[3]=0x5678,[4]=0x1e1,[5]=0x45e1,[6]=1,[17]=0x6c00,[26]=0x5c};
            if(cmd&2)phy[reg]=readval(0xf0018014,4)&0x7fff;
            else put32(0xf0018014,phy[reg]);
            put32(a,cmd&~1u);
        }
        // Display control register: signal completion in bit 31.
        if(a==0xf0089808)put32(a,readval(a,4)|0x80000000u);
        if(a==0xf008c404)put32(0xf008c408,(u32[]){0,1,3,5}[readval(a,4)&3]);
        if(a==0xf0024014 || a==0xf0014014)put32(a,readval(a,4)|0x80000000u);
        if(a==0xf0020140){u32 cmd=readval(a,4)&~2u; put32(a,cmd);put32(a+4,cmd&1?0:0x1000);}
        if(a==0xf0020144)put32(a,(readval(a-4,4)&1)?0:0x1000);
        if(a>=0xf0005020 && a<=0xf000502c){
            u32 pending=0xf000504c+2*(a-0xf0005020);
            put32(pending,readval(pending,4)&~readval(a,4));
        }
        if(a==0xf008b80c && (readval(a,4)&0x10000)){
            u32 ram=readval(0xf008b800,4),off=readval(0xf008b804,4),len=readval(0xf008b808,4);
            u32 ctrl=readval(a,4);
            if(len && len<=0x1000000 && off<=0x1000000-len && ((ram>=0x1611000 && ram<=0x10000000-len) || (ram>=0xf0820000 && ram<=0xf0880000-len))){
                bool ok;
                if(ctrl&1){
                    ok=qemu_plugin_read_memory_vaddr(ram,buf,len);
                    if(ok)memcpy(flash+off,buf->data,len);
                }else{
                    g_byte_array_set_size(buf,len);
                    memcpy(buf->data,flash+off,len);
                    ok=qemu_plugin_write_memory_vaddr(ram,buf);
                }
                if(ftell(dma)<524288)fprintf(dma,"%c off=%08x ram=%08x len=%08x ok=%d\n",(ctrl&1)?'W':'R',off,ram,len,ok);
                if(ok)put32(0xf000505c,0x400);
            }
        }
    }
    if(wr){
        if(a>=0xf0031014 && a<=0xf003102c)put32(a+0x1c,readval(a,4));
        if(a==0xf0031008)put32(0xf0031010,1u<<(readval(a,4)&3));
        if(a==0xf003601c)put32(0xf003601c,readval(a,4)&~1u);
        if(a==0xf0046010 && !(readval(0xf0046013,1)&0x80) && ftell(uart3)<65536)fputc(readval(a,1),uart3);
        if(a==0xf0037010 && !(readval(0xf0037013,1)&0x80) && ftell(uart)<4194304)fputc(readval(a,1),uart);
    }
    if(a>=0xf0200000 && a<0xf0300000 && wr)return;
    unsigned rep=++counts[((pc>>2)^a)&65535];
    if(rep>6 && (rep&(rep-1)))return;
    if(lines++<12000){
        fprintf(logfile,"%08x %c%u %08x %08x x%u\n",pc,wr?'W':'R',sz,(u32)a,readval(a,sz),rep);
    }
}
static void translate(u64 id,void *tb){
    size_t n=qemu_plugin_tb_n_insns(tb);
    for(size_t i=0;i<n;i++){
        void *insn=qemu_plugin_tb_get_insn(tb,i);
        qemu_plugin_register_vcpu_mem_cb(insn,access_io,0,3,(void*)(uintptr_t)qemu_plugin_insn_vaddr(insn));
    }
}
int qemu_plugin_install(u64 id,const void *info,int argc,char **argv){
    memset(flash,0xff,sizeof flash);
    FILE *src=fopen("../../../_work/package/V1.25/1.25.brn","rb");
    if(!src)return -1;
    fseek(src,24,SEEK_SET);
    if(fread(flash,1,sizeof flash,src)!=0x90d4cc)return -1;
    fclose(src);
    state=getenv("FLASH_STATE");
    if(state && *state){FILE *f=fopen(state,"rb");if(f){if(fread(flash,1,sizeof flash,f)!=sizeof flash)return -1;fclose(f);}atexit(save_state);}
    dma=fopen("dma.log","w");setvbuf(dma,NULL,_IOFBF,8192);
    logfile=fopen("io.log","w");
    if(!logfile)return -1;
    setvbuf(logfile,NULL,_IOLBF,0);
    uart3=fopen("uart3.bin","wb");
    uart=fopen("uart.log","wb");setvbuf(uart,NULL,_IOFBF,4096);
    buf=g_byte_array_new();word=g_byte_array_new();
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    return 0;
}
