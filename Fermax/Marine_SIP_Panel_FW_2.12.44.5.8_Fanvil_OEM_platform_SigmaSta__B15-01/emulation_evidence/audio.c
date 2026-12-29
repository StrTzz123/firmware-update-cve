/* No SigmaStar microphone on virt. Report an unavailable volume control.
 * Do not claim successful audio I/O or change the files in the firmware tree. */
extern int write(int,const void*,unsigned int);
int MI_AI_SetVqeVolume(int dev,int ch,int vol){
    static int once;
    const char report[]="[B15] MI_AI_SetVqeVolume: no audio device, returning -1\n";
    if (!once++) write(2,report,sizeof(report)-1);
    return -1;
}
