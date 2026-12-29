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
    if(!wr && a==0xf0004024){ticks+=4096;put32(a,ticks);if(ticks>160)return;}
    if(wr){
        if(a>=0xf0031014 && a<=0xf003102c)put32(a+0x1c,readval(a,4));
        if(a==0xf0031008)put32(0xf0031010,1u<<(readval(a,4)&3));
        if(a==0xf003601c)put32(0xf003601c,readval(a,4)&~1u);
        if(a==0xf0037010 && !(readval(0xf0037013,1)&0x80) && ftell(uart)<262144)fputc(readval(a,1),uart);
    }
    unsigned rep=++counts[((pc>>2)^a)&65535];
    if(rep>6 && (rep&(rep-1)))return;
    if(lines++<3000){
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
    logfile=fopen("io.log","w");
    if(!logfile)return -1;
    setvbuf(logfile,NULL,_IOLBF,0);
    uart=fopen("uart.log","wb");setbuf(uart,NULL);
    buf=g_byte_array_new();word=g_byte_array_new();
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    return 0;
}
