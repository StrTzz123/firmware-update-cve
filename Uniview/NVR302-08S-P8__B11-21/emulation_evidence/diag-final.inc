    case "$1" in
        core|mmi_client)
            ( "$@"; echo "B11 $1 exit=$?" ) >>/b11/"$1".log 2>&1 & ;;
        daemon|mongoose)
            $@ >>/b11/"$1".log 2>&1 & ;;
        *)
            $@ >/dev/null 2>&1 & ;;
    esac
