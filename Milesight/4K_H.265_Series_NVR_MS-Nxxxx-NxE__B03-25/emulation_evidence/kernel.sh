set -eu
cd _work
base=https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.22/releases/aarch64/netboot
for obj in vmlinuz-virt initramfs-virt; do
  curl -q --fail --location --silent --show-error --max-time 90 --retry 2 "$base/$obj" -o "$obj"
done
file vmlinuz-virt initramfs-virt
sha256sum vmlinuz-virt initramfs-virt
