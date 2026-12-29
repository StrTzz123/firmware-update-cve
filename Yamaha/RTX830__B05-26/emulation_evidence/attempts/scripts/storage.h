extern void memory_region_init_ram_nomigrate(void*,void*,const char*,uint64_t,void**);
extern void *memory_region_get_ram_ptr(void*);
extern void *error_fatal;
static _Alignas(max_align_t) unsigned char banks[4][8192];
static void add_bank(void *sys,int idx,const char *name,uint64_t addr,uint64_t n,int fill){
  memory_region_init_ram_nomigrate(banks[idx],NULL,name,n,&error_fatal);
  memset(memory_region_get_ram_ptr(banks[idx]),fill,n);
  memory_region_add_subregion_overlap(sys,addr,banks[idx],20);
  fprintf(stderr,"lab: %s at %#lx length %#lx, initial byte %02x\n",name,addr,n,fill);
}
static void storage(void *sys){
  add_bank(sys,0,"lab.from0",0xf8000000,0x2000000,255);
  add_bank(sys,1,"lab.from1",0xf4000000,0x2000000,255);
  add_bank(sys,2,"lab.regs1",0xf1010000,0x1000,0);
  add_bank(sys,3,"lab.regs2",0xf1020000,0x1000,0);
}
