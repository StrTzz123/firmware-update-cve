    if [ ! -r /sys/module/hal/parameters/gszPortCfg ]; then
        echo "B11 missing HAL port config, retaining firmware defaults Http_Port=$Http_Port Https_Port=$Https_Port"
        return 0
    fi
