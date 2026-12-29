# SNR-AP622-I 固件仿真记录

2026-12-28 在 Tsinghua 服务器执行，工作目录为 `~/lab_runs/B15-13/`。时间线采用服务器的 UTC+08:00。来宾开机中会调整时区，串口的方括号表示开机后的秒数。

## 最终结果

**原固件用户空间启动完成，HTTPS 首页可用。** 最终一轮为 `replay-20261228-205744-2218513/`，服务器时间 20:57:49 至 20:59:21。`boot-logread.log` 中出现 `procd: - init complete -`，来宾运行约 69 秒时已经有 nginx 主进程和工作进程，且尚未设置测试地址。复跑命令及其结果校验均退出 0。

| 请求 | 服务器回环端口 → 来宾端口 | 两次实测结果 |
| --- | --- | --- |
| HTTPS GET / | 127.0.0.1:37683 → 10.0.2.15:443 | 均为 HTTP/1.1 200 OK，nginx/1.19.6，text/html |
| HTTP GET / | 127.0.0.1:34845 → 10.0.2.15:80 | 来宾无 80 监听，均无 HTTP 响应。curl 退出 56，报 Connection reset by peer |

HTTPS 每次收到 1,430 字节，其中正文 1,196 字节。两次均与原始 `/www/soho-ap-web/index.html` 逐字节相同，正文 SHA-256 为 `2c3baa70cc6238132f04f44252d980054e573537e7c87e3e31f7ff1d99f485f2`。明文 HTTP 结果符合 `/usr/bin/wlc_def_configs` 中的初始管理策略。nginx 实际生成的配置将 `/cgi-bin/luci` 转交给 `/var/run/luci-webui.socket`，也观察到 uWSGI 的该套接字。只请求了首页，未验证 LuCI 动态接口。

**网络与监听。** `br-vlan1` 为 169.254.206.87/16，`br-vlan200` 为 172.27.72.1/24，可见 eth0.1、eth0.200 和 lo。eth0 额外添加 10.0.2.15/24，仅供测试转发。来宾的 `netstat -lntup` 在加地址前后均显示下列服务。

| 来宾端口 | 进程及绑定范围 |
| --- | --- |
| TCP 443 | nginx，0.0.0.0。netstat 截短进程名，按 PID 1673 与 ps 及 main.conf 对照确认 |
| TCP 22 | Dropbear，IPv4 和 IPv6 通配地址 |
| TCP/UDP 53 | dnsmasq，172.27.72.1 和回环地址 |
| UDP 67 | dnsmasq，0.0.0.0 |
| UDP 5353 | umdns，224.0.0.251 和 169.254.206.87 |
| TCP 2323 | telnetd，仅来宾 127.0.0.1 |

**适用范围。** 最终方案使用通用内核与文件模拟的 Factory 数据。来宾内存中创建 4 KiB 零填充文件，仅在文件布局的 LAN 位置写入虚拟网卡 MAC，读回 `52:54:00:15:13:01`。没有手工启动 nginx 或替换 Web 内容。原硬件的闪存、射频及其校准数据未仿真。日志还有 `no mtd device found for partition Factory`、`ra0       No such device`、`rax0      No such device` 与 `S99wlc: sh: bad number`。最后一项的具体原因未确认。这些限制不妨碍本次首页测试，不能据此判定实际升级、持久化、无线或控制器功能正常。

**文件定位。** 顶层 `run-summary.json` 记录最终实测与原始文件路径。顶层 `probes.txt` 和 `probes-final.txt` 是两次 HTTPS 的原始响应，来自最终轮的 `probes-tls.txt` 及 `probes-final-tls.txt`。顶层 `probes-http*.txt` 是两次 HTTP 的零字节 stdout，对应的 `.stderr` 保留错误原文。各轮子目录中无 tls 后缀的 probes 文件始终是明文 HTTP。顶层 `console.log`、`guest.log` 分别为两路原始串口数据。`netstat*.txt`、`interfaces-*.txt`、`dmesg.log`、`boot-logread.log`、`logread.log` 为直接提取的字节片段。转发仅在该轮运行时存在。

## 复跑与证据

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-13/out/commands.sh'
```

`commands.sh` 重放最终方案。它会在 `out/replay-日期-时间-PID/` 创建独立记录，保留之前的结果。它需要能读取服务器上的 IotAgentQemu、iotverify 环境和 Debian 的发布目录。Debian 的 current 路径会随时间变化，复跑时请用各次 `debian.sha256` 比较内核和安装器版本。每次自动分配服务器回环端口，实际映射见 `qemu.cmd` 与 `host-ss*.txt`。启动脚本退出时关闭本轮 VM，复跑脚本清除本轮 `_work/`。

| 文件 | 用途 |
| --- | --- |
| `prepare.sh`、`check-layout.py` | 解包、ELF 记录、调用原探测工具并核对提取结果 |
| `get-kernel.sh`、`modules.sh`、`root-archive.sh` | 校验内核及配套模块，制作原始文件系统归档 |
| `virt.sh`、`board.py`、`pack.py` | 设置虚拟机与设备树，打包 newc 内存盘 |
| `init.sh`、`observe.sh`、`launch.sh` | 来宾启动、串口采集、单 VM 生命周期、curl 与 ss 命令 |
| `verify.py`、`serial-sections.py` | 比较响应正文、按字节提取串口段落，保留原始行尾 |
| `replay.log`、各轮 `result.json` | 复跑输出与分轮的端口、HTTP 状态、正文散列和启动标记 |

## 样本与解包

`sample.fw` 为 GNU tar 格式的 sysupgrade 包，大小 15,493,313 字节。SHA-256 见 `sample.sha256`。CONTROL 标明 `snr-ap622-i`，FIT 中的内核描述为 ARM64 OpenWrt Linux 5.4.246。root 为 SquashFS 4.0、XZ 压缩，系统报告 NWS 1.2.6，版本号 `1.2.6-2612021341-e0c4572b`，目标 `mediatek/mt7981`。主程序为 AArch64 小端 ELF64，动态加载器为 `/lib/ld-linux-aarch64.so.1`。工具报告的 libc 列表属于自动识别结果。

- `layout.txt` 包含 tar 结构、系统版本、文件列表、符号链接，以及 init、procd、BusyBox、ubusd、rpcd、nginx 和 uWSGI 的 file 与 readelf 输出。
- `unsquashfs -s` 打印 `xz: error reading stored compressor options from filesystem!`。实际解包的退出码为 2，非特权用户无法创建设备节点。详见 `extract.log`。
- `layout-check.txt` 逐项核对镜像内的 2,614 个条目，解出 2,613 个，唯一缺项为 `/dev/console`。其余条目类型、普通文件大小、符号链接目标全部一致。打包 newc 时按原设备号 5:1 恢复 console，未在宿主机创建设备节点。

## 启动经过

1. 在 `~/IotAgentQemu` 按要求运行 `emu_boot_probe.py --rootfs … --probe "GET /" --json …`。检测到 aarch64、uci 和 `/usr/sbin/nginx`。工具返回 `UnsupportedArch`，退出码 1，未启动 VM，也没有 host_port 或 HTTP 响应。该分支在写 JSON 前提前返回，因此把标准输出 `boot.log` 解析验证后原样复制为 `boot.json`。两者只代表原始工具的结果。
2. `trial1/` 中，固件 init 进入 procd，出现 `no module folders for kernel version 6.1.0-50-arm64 found`。只有 lo，HTTP 两次均超时。此轮模块放在 /lab 下。
3. `trial2/` 把匹配的内核模块放入来宾 `/lib/modules/$(uname -r)/`，eth0、网桥、VLAN 和 uWSGI 套接字出现。板型对应的 Factory 闪存不存在。诊断重跑固件配置程序时出现 `Failed to read mac 'lan' from factory!` 和 `utils.lua:534: bad argument #3 to 'f' (string expected, got nil)`。wlc_def_configs 与 cli_init 均退出 1，nginx 未获得配置，两个 Web 端口均未返回页面。
4. `trial3/` 在来宾内存里让 `00-snr_factory` 使用固件已有的文件布局。默认配置和证书生成成功，nginx 自行监听 443。两次 HTTPS GET / 均返回 200，正文与镜像中的首页完全相同。此轮读取的出厂 LAN MAC 仍为全零。
5. `replay-20261228-205427-336007/` 尝试用虚拟网卡 MAC 初始化 4 KiB 临时文件。早期 initramfs 尚无 /dev/zero，出现 `dd: can't open '/dev/zero': No such file or directory`。发现后主动终止本轮，未计入 Web 测试。随后在 newc 中补入 1:5 设备节点。

6. `replay-20261228-205505-699264/` 读回的出厂 LAN MAC 已为 `52:54:00:15:13:01`，两次 HTTPS 都取得完整首页。末尾 logread 仅有 49 行，未包含启动完成标记。校验程序如实报出 `AssertionError: No procd completion marker`，详见该目录的 `run.log`。下一轮改为先将 logread 完整写入来宾内存文件，从文件检查完成标记，并单独保存启动阶段和测试结束时的日志。

7. `replay-20261228-205744-2218513/` 是完成验证的一轮，详情见上。用 `python out/index-run.py replay-20261228-205744-2218513` 验证并复制最终证据到顶层。复跑默认只写新的子目录。

各轮的 `qemu.cmd` 是实际参数，`timing.txt` 记录起止时间、PID、退出状态与 curl 退出码。启动器仅对自己创建的进程发送 SIGTERM 并 wait，正常收尾也会在 `qemu.log` 中留下 signal 15。每个试验目录保留相应的入口脚本和原始串口输出。

## 仿真条件

- `board.log` 摘录了固件内核配置。原内核未启用 PL011、VirtIO MMIO 或 VirtIO PCI。采用 QEMU 10.2.1 的 ARM64 virt 机型、TCG、两颗 Cortex-A53、512 MiB 内存。由 virt 生成设备树，仅将根节点 model 设为 `SNR-AP622-I` 供固件识别，保留虚拟硬件描述。
- 通过 [Debian Bookworm ARM64 netboot](https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images/netboot/debian-installer/arm64/) 获取 Linux 6.1.0-50-arm64 与配套模块，按上级 images 目录的 SHA256SUMS 校验。记录见 `debian.sha256` 和 `modules.log`。最初 `get-kernel.log` 中的 FAILED open or read 是下载前的缓存探测，下载后两项均为 OK。只用安装器的内核和所需模块，根文件系统来自样本。
- 临时 /init 加载虚拟网卡、桥接、802.1Q 相关模块，再 exec 固件原有的 /sbin/init。原始 /sbin/procd 为 PID 1。/dev/ttyAMA0 记录内核和启动，/dev/ttyAMA1 单独记录 ps、ifconfig、netstat、dmesg 和 logread。nginx、uWSGI、网页和应用代码均来自固件。
- 用户态网络使用 `restrict=on`，只向服务器 127.0.0.1 转发来宾 80 和 443。未挂载宿主目录或磁盘。先采集原生接口和监听状态，再为 eth0 设置 10.0.2.15/24 用于本机转发。两类请求均为 GET /，Host 为 192.168.0.1，HTTPS 用 curl -k 接受实验环境证书。未做登录、上传、升级或写闪存测试。

## 清理

各轮串行运行。本次六个 VM 进程均已退出。已通过 `pgrep -a qemu-system` 复核，`qemu.before.txt` 与 `qemu.after.txt` 可能含共享服务器上其他任务的进程，未对其操作。所有本次转发均已关闭。解包目录、临时归档、复跑缓存和下载的内核已删除。原始 `sample.fw` 的 SHA-256 前后相同，见 `sample-check.txt`。
