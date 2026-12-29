/* Approximate the global counter at 666.67 MHz and deliver a periodic
 * CPU0 PPI 27 pulse. No claim of cycle accuracy. QEMU_CLOCK_VIRTUAL = 1.
 * Only for the 2-core guest. MMIO tracing is capped. */
extern void timer_init_full(void*,void*,int,int,int,void(*)(void*),void*);
extern void timer_mod_ns(void*,int64_t);
extern int64_t qemu_clock_get_ns(int);
extern void qemu_set_irq(void*,int);
extern void memory_region_init_io(void*, void*, const void*, void*, const char*, uint64_t);
static _Alignas(max_align_t) unsigned char tmr[512], clkio[8192];
static void *ppi;
static uint32_t counter_regs[8];
static uint64_t start_ns,base;
static int trace_count=0, high=0;
static uint64_t ticks(void) {
  if (!(counter_regs[2]&1))return base;
  return base+((uint64_t)qemu_clock_get_ns(1)-start_ns)*2/3;
}
static uint64_t counter_read(void *o,uint64_t addr,unsigned len) {
  if(addr<8)return (uint32_t)(ticks()>>(addr?32:0));
  return counter_regs[(addr>>2)&7];
}
static void pulse(void *o) {
  if(high){qemu_set_irq(ppi,0);high=0;}
  else if((counter_regs[2]&7)==7) {
    counter_regs[3]=1;
    high=1;
    qemu_set_irq(ppi,1);
  }
  timer_mod_ns(tmr,qemu_clock_get_ns(1)+(high?12000:988000));
}
static void counter_write(void *o,uint64_t addr,uint64_t value,unsigned len) {
  unsigned idx=(addr>>2)&7;
  if(trace_count++<20)fprintf(stderr,"lab counter write +%02x=0x%08x\n",(unsigned)addr,(unsigned)value);
  if(idx==3){counter_regs[3]&=~(uint32_t)value; if(high){high=0;qemu_set_irq(ppi,0);timer_mod_ns(tmr,qemu_clock_get_ns(1)+990000);} return;}
  if(idx<=2) {
    uint64_t cur=ticks();
    if(idx==0)cur=(cur&0xffffffff00000000ULL)|(uint32_t)value;
    if(idx==1)cur=(cur&0xffffffffULL)|(value<<32);
    start_ns=qemu_clock_get_ns(1);base=cur;
  }
  counter_regs[idx]=value;
}
static const struct {
  uint64_t (*read)(void*,uint64_t,unsigned);
  void (*write)(void*,uint64_t,uint64_t,unsigned);
  void *ra,*wa;
  int endian;
  unsigned char reserved[256];
} tickops={.read=counter_read,.write=counter_write,.endian=2};
static void install_tick(void *sys,int index){
  char path[96];
  snprintf(path,sizeof path,"/machine/unattached/device[%d]/gic",index);
  void *gic=object_resolve_path(path,NULL);
  if(!gic||strcmp(object_get_typename(gic),"arm_gic"))exit(1);
  ppi=qdev_get_gpio_in(gic,64+27);
  memory_region_init_io(clkio,NULL,&tickops,NULL,"lab.tick",0x20);
  memory_region_add_subregion_overlap(sys,0xf100c200,clkio,15);
  timer_init_full(tmr,NULL,1,1,0,pulse,NULL);
  timer_mod_ns(tmr,qemu_clock_get_ns(1)+1000000);
  fprintf(stderr,"lab: approximate global counter, periodic CPU0 PPI27\n");
}
