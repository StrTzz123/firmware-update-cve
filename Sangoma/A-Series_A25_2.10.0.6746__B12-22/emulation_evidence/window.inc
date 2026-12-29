#ifdef DEVICE_WINDOW
    /* PCI test device 00:12.0 BAR2. LE address, native data on a BE CPU. */
    lui $k0, 0xb400
#ifdef PCI_WINDOW
    li $k1, 0xd0000000
    sw $k1, 0x58($k0)
    li $k1, 0x17000000
    sw $k1, 0x60($k0)
    sync
#endif
    li $k1, 0x18900080
    sw $k1, 0xcf8($k0)
#ifdef RELATIVE_BAR
    li $k1, 0x00fe0000
#else
    li $k1, 0x1afe0000
#endif
    sw $k1, 0xcfc($k0)
    li $k1, 0x04900080
    sw $k1, 0xcf8($k0)
    li $k1, 0x00000002
    sw $k1, 0xcfc($k0)
    li $k1, 0x00900080
    sw $k1, 0xcf8($k0)
    sync
    lui $k0, 0xbafe
    lui $k1, 0x1190
    sw $k1, 0($k0)
    sync
#endif
