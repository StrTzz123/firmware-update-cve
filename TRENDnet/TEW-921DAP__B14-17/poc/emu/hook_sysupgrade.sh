#!/bin/sh
# Instrumentation placed in front of the vendor updater for guest step 7c only (PATH=/lab/hook:...).
# It records the exact argv that autofw passes and runs the vendor check stage without flashing.
echo "[hook] autofw invoked: sysupgrade $*"
/sbin/sysupgrade --test "$@"
echo "[hook] vendor /sbin/sysupgrade --test exit=$?"
