set -eu
cd _work
test -s modloop-virt || curl -q -fsSL --max-time 90 --retry 2 https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.22/releases/aarch64/netboot/modloop-virt -o modloop-virt
sha256sum modloop-virt
unsquashfs -processors 2 -d modfs -no-progress modloop-virt 'modules/*/modules.dep' 'modules/*/kernel/fs/ext4/*' 'modules/*/kernel/fs/mbcache*' 'modules/*/kernel/fs/jbd2/*' 'modules/*/kernel/lib/crc16*' 'modules/*/kernel/lib/crc32c*' 'modules/*/kernel/crypto/crc32c*'
grep '^kernel/fs/ext4/' modfs/modules/*/modules.dep
