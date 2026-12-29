/* Persist only the model NOR, within this lab, between orderly QEMU exits. */
#define NOR_PATH "_work/qt242/flash.bin"
static void restore_flash(void){
    if (!getenv("NOR_RESTORE"))return;
    FILE *f=fopen(NOR_PATH,"rb");
    if(!f||fread(flash,1,NSIZE,f)!=NSIZE||fclose(f)){perror("restore NOR");abort();}
    fprintf(events,"restored lab NOR from " NOR_PATH "\n");
}
static void save_flash(void){
    if(!flash||!getenv("NOR_SAVE"))return;
    FILE *f=fopen(NOR_PATH,"wb");
    if(!f || fwrite(flash,1,NSIZE,f)!=NSIZE || fclose(f)){perror("store NOR");abort();}
    fprintf(events,"wrote lab NOR to " NOR_PATH "\n");
}
