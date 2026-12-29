/* Scripted input to emulated USART0. One character every 4 timer events.
 * A line beginning with @ specifies an absolute tick deadline. */
static FILE *script;
static u32 rxbyte,rxready,next_tick=4500,rxbytes;
static void serial_setup(void) {
    char *path=getenv("SCRIPT");
    if(path) {
        script=fopen(path,"r");
        if(!script) {perror("serial input");abort();}
        fprintf(events,"USART RX file %s\n",path);
    }
}
static void serial_tick(void) {
    static char line[256];
    static size_t pos;
    if(!script || ticks<next_tick || rxready)return;
    if(!line[pos]) {
        pos=0;
        if(!fgets(line,sizeof line,script)){fclose(script);script=NULL;return;}
        if(*line=='@'){next_tick=atoi(line+1);*line=0;return;}
        fprintf(events,"USART RX ticks=%u imr=%x: %s",ticks,umask_tx,line);
    }
    rxbyte=line[pos++];
    if(rxbyte=='\n') rxbyte='\r';
    rxready=1;
    rxbytes++;
    next_tick=ticks+(rxbyte=='\r'?180:4);
}
