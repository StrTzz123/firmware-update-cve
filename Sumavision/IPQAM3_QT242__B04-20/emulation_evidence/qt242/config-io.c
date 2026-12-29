/* QT242 FPGA configuration pins only. Count incoming clocks after nCONFIG /
 * PROGRAM_B goes high, expose DONE once a complete stream was clocked.
 * There is no FPGA fabric, RF, video or bitstream execution in this model. */
#define PC 0xfffff600U
#define MAIN_BITS (5952275u*8u)
#define DUC_BITS (3279916u*8u)
static _Alignas(max_align_t) unsigned char logic_dev[4096];
static unsigned config_io,armed,bitcnt,duc_enable[2],duc_bits[2];
static void config_pin(u32 a,u32 v){
    if(a==PC+0x34 && (v&BIT(17))) {
        bitcnt=armed=0; REG(PC+0x3c)&=~(BIT(15)|BIT(9));
    }
    if(a==PC+0x30 && (v&BIT(17))) {
        armed=1; REG(PC+0x3c)|=BIT(15);
        fprintf(events,"tick %u Altera nCONFIG=1\n",ticks);
    }
    if(armed && a==PC+0x30 && (v&BIT(14)) && ++bitcnt==MAIN_BITS){
        REG(PC+0x3c)|=BIT(9);
        fprintf(events,"tick %u main serial clocks %u\n",ticks,bitcnt);
    }
}
static u64 logic_get(void *o,u64 off,unsigned size){
    u32 id=off/12;
    if(id>1)return 0;
    switch(off%12){
      case 4:return duc_enable[id];
      case 8:return duc_bits[id]>=DUC_BITS;
      default:return 0;
    }
}
static void logic_put(void *o,u64 off,u64 v,unsigned size){
    u32 id=off/12;
    if(id>1)return;
    if(off%12==6){duc_enable[id]=v&1;if(!duc_enable[id])duc_bits[id]=0;}
    if(off%12==0 && duc_enable[id] && (v&1) && ++duc_bits[id]==DUC_BITS)
        fprintf(events,"tick %u DUC #%u serial clocks %u\n",ticks,id,duc_bits[id]);
}
static const Ops logic_ops={.read=logic_get,.write=logic_put};
static void logic_init(void){
    if(!getenv("LAB_FPGA"))return;
    config_io=1;
    memory_region_init_io(logic_dev,NULL,&logic_ops,NULL,"lab-fpga-config",24);
    memory_region_add_subregion_overlap(get_system_memory(),0x300004b0,logic_dev,10);
    fprintf(events,"model QT242 configuration pins only; device ID latches via QEMU loader\n");
}
