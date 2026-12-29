#ifdef DEVICE_WINDOW
    /* PCI test device 00:12.0 BAR2. Little-endian PCI config on a BE CPU. */
    lui $k0, 0xb400
    li $k1, 0x18900080
    sw $k1, 0xcf8($k0)
    li $k1, 0x0000fe1a
    sw $k1, 0xcfc($k0)
    li $k1, 0x04900080
    sw $k1, 0xcf8($k0)
    li $k1, 0x02000000
    sw $k1, 0xcfc($k0)
    sync
    lui $k0, 0xbafe
    lui $k1, 0x1190
    sw $k1, 0($k0)
    sync
#endif
