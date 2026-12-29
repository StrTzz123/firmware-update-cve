    log=/dev/null
    case "$1" in
        core|daemon|mmi_client|mongoose) log=/b11/"$1".log ;;
    esac
    $@ >>"$log" 2>&1 &
