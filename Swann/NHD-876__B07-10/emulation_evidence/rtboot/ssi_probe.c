/* Small TCG observer for qemu-system-arm on this host. Hook memory accesses
 * to the guest's RAM-backed peripheral range. All firmware bytes are unmodified. */
#include <stdlib.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
typedef uint64_t id_tcg;
typedef uint32_t info_tcg;
typedef void (*mcb)(unsigned, info_tcg, uint64_t, void*);
extern size_t qemu_plugin_tb_n_insns(const void *);
extern void *qemu_plugin_tb_get_insn(const void *, size_t);
extern uint64_t qemu_plugin_insn_vaddr(const void *);
extern void qemu_plugin_register_vcpu_tb_trans_cb(id_tcg, void (*)(id_tcg,void*));
extern void qemu_plugin_register_vcpu_mem_cb(void*,mcb,int,int,void*);
extern bool qemu_plugin_mem_is_store(info_tcg);
int qemu_plugin_version=5;
static FILE *tx,*io;
static volatile uint8_t *mem;
static unsigned limit;
#define REG(a) (*(volatile uint32_t *)(mem+(a)))
static void access_mmio(unsigned cpu,info_tcg info,uint64_t va,void *pcptr) {
    if(va<0xe0000000UL || va>0xfffffffcUL || (va&3))return;
    uint32_t a=va,pc=(uintptr_t)pcptr,v=REG(a);
    bool w=qemu_plugin_mem_is_store(info);
    if(w && a==0xf0700000 && pc==0xa001a5cc) {fputc(v&255,tx);return;}
    if(a>=0xf0500000 && a<0xf0500100) {
        if(a==0xf050001c && w && v>31) REG(a)=31;
        if(limit<180 && a!=0xf050001c && (w || (a!=0xf0500024 && a!=0xf0500028))) {
            fprintf(io,"%08x %c %08x %08x\n",pc,w?'W':'R',a,v); limit++;
        }
    }
}
static void trans(id_tcg id,void *tb) {
    size_t n=qemu_plugin_tb_n_insns(tb);
    for(size_t i=0;i<n;i++) {
        void *insn=qemu_plugin_tb_get_insn(tb,i);
        uintptr_t pc=qemu_plugin_insn_vaddr(insn);
        qemu_plugin_register_vcpu_mem_cb(insn,access_mmio,0,3,(void*)pc);
    }
}
int qemu_plugin_install(id_tcg id,const void *info,int argc,char **argv) {

    int fd=open(getenv("QMEM"),O_RDWR);
    if(fd<0)return 1;
    mem=mmap(NULL,1ULL<<32,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd);
    if(mem==MAP_FAILED)return 1;
    tx=fopen(getenv("QTX"),"wb");
    io=fopen(getenv("QIO"),"w");
    if(!tx||!io)return 1;
    setbuf(tx,NULL);
    setbuf(io,NULL);
    qemu_plugin_register_vcpu_tb_trans_cb(id,trans);
    return 0;
}
