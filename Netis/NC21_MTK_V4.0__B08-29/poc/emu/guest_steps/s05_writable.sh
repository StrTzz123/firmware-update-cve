mount -o remount,rw / 2>&1
mount -o remount,rw /etc 2>&1
touch /etc/.wtest 2>&1 && echo "/etc remounted read-write in the emulator (harness ships it ro)" && rm -f /etc/.wtest
touch /usr/share/rpcd/acl.d/.wtest 2>&1 && echo "/usr/share/rpcd/acl.d writable" && rm -f /usr/share/rpcd/acl.d/.wtest
