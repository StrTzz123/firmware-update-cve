# B03-16 固件启动记录

2026-12-28 在清华服务器 `manakaao` 上通过 `ssh -o BatchMode=yes Tsinghua` 运行。记录中的宿主时间带 +08:00 时区，来宾使用自己的时区。串口方括号和采样时的 `/proc/uptime` 是启动后秒数。

## 结论与验证

**已在 QEMU 全系统模式下完成固件用户空间启动。** 本次采用 Debian `6.1.0-50-arm64` 内核搭配固件自带的 init、procd、UCI 配置和 Web 服务。`logread.txt` 记录到 `procd: - init complete -`，最后一次 `ps` 中 PID 1 是 `/sbin/procd`，另有 ubusd、rpcd、netifd、uhttpd 和 fwupdated。未能验证原 5.4.246 内核在 virt 上完成启动。

最终一轮从服务器时间 23:06:27 运行到 23:08:36。来宾启动约 4.03 秒时 init 报告控制台可用，10.04 秒进入 procd init 阶段，44.11 秒 eth0 在 br-lan 中进入转发状态，首次采样到 uhttpd 监听时来宾 uptime 为 84.73 秒。宿主共收到 21 份完整采样并在退出前复测首页。

| 请求 | 服务器回环端口 | 来宾地址 | curl 结果 | 原始输出文件 |
| --- | --- | --- | --- | --- |
| HTTP GET / | 32803 | 192.168.1.1:80 | 200 OK，含头 703 字节 | `http.lan.raw` |
| HTTP GET /cgi-bin/luci | 32803 | 192.168.1.1:80 | 403 Forbidden，含头 13,447 字节 | `luci.lan.raw` |
| HTTPS GET / | 43799 | 192.168.1.1:443 | 200 OK，含头 703 字节 | `https.lan.raw` |
| HTTP GET / 复测 | 32803 | 192.168.1.1:80 | 200 OK，含头 703 字节 | `recheck.lan.raw` |

请求使用 `Host: 192.168.1.1`。HTTPS 使用 `curl -k` 接受来宾临时自签名证书，未验证证书信任链。四次 curl 退出码均为 0。三次首页响应的 510 字节正文与样本 `/www/index.html` 逐字节相同，HTML 用 meta refresh 指向 `/cgi-bin/luci`。未登录访问该路径时，403 响应带 `OS-Name: EasyWRT`、设备 UI 标题以及 login.js、login.css 引用。已证实页面入口返回内容，未测试浏览器渲染、登录或登录后的功能。`ps.txt` 显示 uhttpd 配置了 `/ubus`，未请求该接口。

### 来宾最后一次网络快照

- br-lan 绑定 eth0，地址为 `192.168.1.1/24`，ubus 报告 LAN up。eth1 的地址为 `169.254.128.222/16`，无默认路由。
- TCP 80、443 为 uhttpd，22 为 Dropbear。dnsmasq 绑定 TCP 和 UDP 53，umdns 绑定 UDP 5353，odhcp6c、odhcpd 分别绑定 UDP 546、547。仅 80 和 443 做了宿主回环转发。
- `fwupdated` 在最后的进程列表中，未看到它单独监听 TCP 或 UDP 端口。未提交升级请求或写入固件。

## 样本与解包

- `sample.fw` 共 14,121,160 字节，SHA-256 为 `eb4be7a84185c79fc0d4c8cb22a6b6aa3c6a05c57e14cdf8a32f0d4af0feacb9`。外层是 GNU tar，`sysupgrade-bo-rt622-g31/CONTROL` 文本为 `BOARD=bo-rt622-g31`。`file` 对这段短文本的 BOA 类型判断与内容不符。
- `kernel` 是 FIT。`fit.py` 读取其中的内核和设备树，检查两者的 FIT SHA-1，解压 LZMA 后得到 Linux 5.4.246 ARM64 Image。设备树的 model 为 `BO-RT622-G31`，compatible 为 `mediatek,mt7981-spim-snand-gsw-rfb`，原串口是 `ttyS0`，早期输出使用 `uart8250,mmio32,0x11002000`。详见 `fit.log`。
- `root` 是 SquashFS 4.0、XZ、小端，共 2,749 个 inode。`unsquashfs -s` 发出 `xz: error reading stored compressor options from filesystem!`，但可以列出文件并完成普通文件提取。`unsquashfs` 非特权解包时因无法创建设备节点返回 2，原文在 `superblock.log` 和 `unpack.log`。首次解包权限受宿主 umask 影响，正式解包在私有目录内用 umask 000 保留文件权限。
- 共得到 2,311 个普通文件、160 个目录（含根）和 277 个符号链接。`pack.py` 以不跟随符号链接的方式生成 newc，按原清单补回 `/dev/console` 字符设备 5,1，所有条目为 0/0。未在宿主上创建设备。`layout.txt` 含原始完整清单、发行信息和主要程序的 `file`、`readelf -h`。`/sbin/init`、`procd`、`uhttpd`、`fwupdated` 均为 AArch64 ELF64 小端，使用 `/lib/ld-linux-aarch64.so.1`。
- 发行版本为 NAGTECH easywrt 3.3.3，修订号 `3.3.3-2512081045-1dcd4b66d5`，目标 `mediatek/mt7981`、`aarch64_cortex-a53`。

## 各次启动与故障定位

1. **指定工具**。在 `~/IotAgentQemu` 下运行 `emu_boot_probe.py --rootfs …/_work/rootfs --probe "GET /" --json …/out/boot.json`，退出码 1。识别到 `aarch64`、`uci`、`/usr/sbin/uhttpd`，返回 `UnsupportedArch`。`resource_closure.py` 的支持集合仅含 mipsel、mipseb、armel、armhf。此分支在写入 JSON 前返回，因此将 stdout 原样从 `boot.log` 复制到 `boot.json`。此步骤没有启动 VM，也没有 host_port 或响应。手动启动结果另见 `manual_boot.json`。
2. **stock**。以原 5.4.246 Image、原 rootfs 打包的未压缩 initramfs、`rdinit=/sbin/init` 在 QEMU virt 上尝试，禁用网络。QEMU 返回 0，`console.stock.log` 和 `qemu.stock.log` 均为 0 字节，无法确认到达用户空间，也无法确定退出位置。`stock.config` 来自内核内嵌 IKCONFIG，显示 `CONFIG_BLK_DEV_INITRD=y`、`CONFIG_SERIAL_8250_CONSOLE=y`，PL011、VirtIO MMIO 和 VirtIO PCI 均未启用。这解释了串口和网卡适配的困难，不能据此断言内核崩溃。
3. **trial / generic**。用 Debian 内核和自定义 initramfs。第一次外传 1 MiB 未压实的 QEMU DTB，约 55 秒没有串口输出，主动停止。改用 QEMU 自动设备树后进入 `procd`，但固件的 insmod 报 `no module folders for kernel version 6.1.0-50-arm64 found`，并且观察脚本启动时缺少 `/dev/null`。见 `console.generic.log`。后续用 libfdt 压实 DTB，补 `/dev/null` 1,3，并把模块放入匹配版本的目录。仅有板型名称来自原设备树，CPU、总线、串口、中断控制器等仍来自 QEMU virt。
4. **board**。两块网卡、网桥、原厂 init 脚本启动，`guest.board.log` 有 `procd: - init complete -`。uhttpd 在 80、443 监听，但 127.0.0.1:37395 请求超时，`http.board.stderr` 原文为 `curl: (28) Operation timed out after 15002 milliseconds with 0 bytes received`。此时 eth1 从 QEMU 获得 192.168.1.15，br-lan 为 192.168.1.1，存在两条 192.168.1.0/24 路由。转发侧接在 WAN，和预期的 LAN 不符。
5. **lan**。交换 QEMU 两个 virtio-net 设备的顺序，首次采样中 eth0 的 MAC 和 `nics.lan.txt` 的 lan 一致。固件自行创建 br-lan 并为其配置地址。WAN 接独立、无外联的虚拟 hub，`hub 1 is not connected to host network` 是该设置的预期提示。LAN 使用 `restrict=on`，只转发 Web 的两个 TCP 端口至 127.0.0.1。端口由 QEMU 动态分配，实际映射取自 QMP `info usernet`。

## 手动启动环境与限制

QEMU 10.2.1，`qemu-system-aarch64 -M virt -cpu cortex-a53 -smp 2 -m 1024 -accel tcg`。使用 Debian Bookworm arm64 netboot 的 `linux` 和 `initrd.gz`，下载地址见 `commands.sh`。仅从 Debian initrd 提取匹配的内核模块，来宾的用户空间来自样本。`guest-init.sh` 挂载临时文件系统，加载 VirtIO、网络与桥接所需的 9 个模块，启动只读观察脚本，随即 exec 固件 `/sbin/init`。由它接管 PID 1 并启动 procd，未单独手工启动 Web 守护进程，也未替换固件的认证逻辑、服务脚本或 Web 内容。

`download.log` 记录了首次校验列表误包括 GTK 版文件时的两条缺文件提示。实际下载的普通 netboot 两个文件在该次校验中就已匹配，随后用清单中精确的非 GTK 路径复核，见 `debian.netboot.txt`、`debian.sha256` 和 `debian.check`。`inputs.sha256` 记录实际构建输入和镜像，设备树内的随机种子可使重跑的 DTB 哈希变化。

### 对兼容性测试的影响

- 仿真未提供原机 NAND/MTD、Factory 数据、交换芯片或无线硬件。`logread.txt` 中 S15 报 `no mtd device found for partition Factory`，S20 报 `Failed to connect to the switch.`，S99 报 `Cannot access MTD device /dev/mtd2: No such file or directory`。S55 的 `Factory OK` 同时伴随多条打开设备失败的记录，不能证明分区有效。
- 本次匹配内核的驱动集合没有覆盖原机的全部 Netfilter 功能。日志中 iptables 和 ip6tables 对 mangle 表报 `Table does not exist`。不能用这次结果判断硬件数据转发、防火墙规则或无线功能与实机一致。
- rootfs 在内存中运行，没有持久化分区。可用于验证未登录 Web 入口和启动依赖，尚不能据此判定上传、校验、刷写、回滚或重启后保留配置能够成功。

## 证据与复跑

- `console.log` 是最终一轮串口逐字节副本。`guest.log` 是另一路 virtconsole 的完整采样，包含 uptime、网卡、路由、`netstat -lnptu`、`ps w`、ubus 和 logread。`interfaces.txt`、`netstat.txt`、`ps.txt`、`board-lan.txt`、`logread.txt` 各自直接截取最后一个完整区块，保留换行。`verify.txt` 是匹配检查结果，含 FIT 声明的 10,874,112 字节 rootfs 区间 SHA-1 校验，tar 成员末尾另有 768 字节。
- `qemu.lan.cmd` 是 QEMU 实际参数，`run.lan.log` 记录时间、转发端口、curl 命令及退出码。`probes.txt` 汇集命令、curl -i 输出和退出码。`*.raw` 为 curl 标准输出原件，`*.stderr` 为标准错误。curl 会处理分块传输编码，这些文件保留 curl 输出，不包含 TCP 报文。`*.trial.*`、`*.generic.*`、`*.board.*` 记录调试过程，`early/` 存放中间版脚本。
- 可在本机执行下方命令，在服务器上重跑指定工具、原内核尝试和最终 LAN 方案。复跑会在 `out/replay-XXXXXXXX/` 新建输出目录，原始记录保持不变。调试中已定位的问题不重复运行。当前镜像源若更新而与固定 SHA-256 不符，脚本将停止。新一轮端口以该目录下 `usernet.txt` 为准。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-16/out/commands.sh'
```

本任务各轮串行执行。最终通过 QMP quit 关闭本轮进程，退出码 0。本次转发端口随进程退出而释放。`cleanup.txt` 记录 `pgrep -a qemu-system` 按本任务路径核对的结果、工作目录清理和样本复核。服务器上其他任务的进程未操作。

