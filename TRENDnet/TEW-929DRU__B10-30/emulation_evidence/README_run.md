# TEW-929DRU 1.0.0.15 固件仿真记录

**OpenWrt 用户空间已完成初始化，HTTP 和 HTTPS 均可到达 LuCI 登录页。** 本次使用 QEMU 的 AArch64 全系统模式、通用 ARM64 内核和样本原有的用户空间。未验证原厂 SoC 启动链、真实无线与交换芯片、登录后功能、升级写入或重启后的配置持久性。

## 结果与证据

所有命令均在 `ssh -o BatchMode=yes Tsinghua` 连接后的 Linux 服务器执行。工作目录为 `~/lab_runs/B10-30/`。以下相对路径从 `out/` 算起。主记录来自 `verified/`，时间为 2026-12-29 05:27:30 至 05:29:38（服务器 UTC+8）。来宾日志使用 UTC，内核方括号与采样表用来宾开机后的秒数。

| 检查 | 观测 | 证据 |
|---|---|---|
| 指定工具 | 识别 aarch64、UCI、/usr/sbin/uhttpd，返回 UnsupportedArch，退出码 1，没有 host_port 或探测响应 | boot.log、boot.json、boot.exit |
| 固件自带 Linux 4.4.60 | virt 上 20 秒未见串口字节，由 timeout 终止，返回 124。无法据此定位停机位置 | vendor/、vendor.config |
| 通用 Linux 6.1.0-50-arm64 | 4.35 秒 init 控制台可用，9.67 秒 procd 进入 init，49.19 秒 eth0 进入网桥转发状态 | console.log |
| 用户空间 | PID 1 为 /sbin/procd，运行 ubusd、rpcd、netifd。第 7 份快照含 rc.local 标记和 `procd: - init complete -` | observe.log、processes.txt、verified/milestones.tsv |
| Web 就绪 | 61.72 秒只见回环 80，79.90 秒首次采到 LAN 80 和 443。之后 uhttpd PID 有变化，124.06 秒仍有两个 LAN 监听 | verified/milestones.tsv、netstat.txt |
| 转发 | 127.0.0.1:52233 → 192.168.10.1:80，127.0.0.1:35617 → 192.168.10.1:443。仅本次运行期间有效 | host-ss.txt、verified/command.txt |

`result.json` 汇总实际 QEMU 结果。`boot.json` 只代表指定工具。工具对不支持的架构直接打印 JSON 并提前返回，未执行写文件分支，故用 `python -m json.tool` 从原始 `boot.log` 生成同内容的 JSON。两类结果分别保存。

## HTTP 与网络

在服务器上通过回环转发执行 curl，Host 为 `192.168.10.1`，关闭代理，HTTPS 使用 `-k`，未验证证书信任。只读取首页、首页明确指向的 LuCI 入口和页面引用的两个静态文件。未提交表单、未尝试登录，未调用升级接口。

| GET 路径 | HTTP 和 HTTPS 的结果 |
|---|---|
| `/` | **200 OK**。正文 573 字节，与原始 /www/index.html 相同。页面通过 HTML meta refresh 转向 /cgi-bin/luci |
| `/cgi-bin/luci` | **403 Forbidden**。curl 输出含头共 71,680 字节，正文有 TEW-929DRU 标题和 sysauth 登录表单。这里的 403 有完整登录页，与早期仅含 Forbidden 短文本的首页 403 不同 |
| `/luci-static/TEW929DRU/css/style.css` | 200，59,122 字节，逐字节匹配固件文件 |
| `/luci-static/resources/xhr.js` | 200，4,612 字节，逐字节匹配固件文件 |

`probes.txt` 保留首轮首页和 LuCI 的 curl 命令、响应及退出码。`verified/web/` 有各次 `curl -i` 的原始标准输出（*.http）和标准错误（*.err），也包括静态文件。`verified/repeat/` 是稍后的首页和 LuCI 复测。`verified/page-check.json` 记录登录表单识别、文件比对和静态资源摘要。curl 按 HTTP 协议处理了分块传输，未保存链路抓包。

`interfaces.txt` 显示 eth0 加入 br-lan，IPv4 地址为 192.168.10.1/24。另有 lo 和链路本地 IPv6。`netstat.txt` 来自来宾 BusyBox `netstat -lntup` 的最后一个完整快照，`host-ss.txt` 来自服务器 `ss -ltnp`。除 Web 外未做端口转发或应用层访问。

| 来宾监听 | 程序 |
|---|---|
| TCP 192.168.10.1:80、:443 和 127.0.0.1:80 | uhttpd |
| TCP/UDP 53，IPv4 与 IPv6 通配 | dnsmasq |
| TCP 2601，IPv4 与 IPv6 通配 | zebra |
| TCP :::12865 | netserver |
| UDP 127.0.0.1:9900、:9902 | hostapd、wpa_supplicant |

监听只能证明套接字已建立。无线相关进程存活不能证明射频、关联或转发功能可用。

## 样本与启动方式

- 样本 SHA-256 为 `2fa160acd33b8e39ec0e61f60a3c87dd818b5430a7ff796c476aa38c9b0876fd`，大小 43,323,170 字节。ZIP 内含 TEW-929DRU_v1.0.0.15.bin、升级说明和发行说明。设备目标 ipq/ipq50xx_64，OpenWrt Chaos Calmer 15.05.1。详细文件清单、主程序 file 和 readelf -h 输出见 `layout.txt`，原始卷内条目见 `squashfs-layout.txt`。
- `unpack.sh` 用 7z 和 binwalk 识别外层。BIN 的 FIT 从偏移 18 开始，UBI 从 1,635,886 开始。按 320 个 128 KiB 物理擦除块读取，每块 VID 和数据偏移为 2,048、4,096。核对卷名并按逻辑块号拼合，卷 3 的 252 个逻辑块组成 ubi_rootfs，文件系统为 SquashFS 4.0/XZ。Wi-Fi、蓝牙另有独立卷。证据见 `binwalk.txt` 与 `volumes.txt`。
- `unsquashfs -s` 提示 `xz: error reading stored compressor options from filesystem!`。实际提取写出 4,334 个文件、259 个目录和 729 个符号链接，非特权用户无法创建设备 /dev/console，返回 2。原文见 `squashfs-stat.err`、`extract.log`、`reextract.log`。用 `pack.py` 直接在 newc 中写入字符设备 5:1，另补早期 /dev/null 1:3。服务器上未创建设备节点。
- 固件主程序均为小端 AArch64 ELF64，动态解释器 /lib/ld-musl-aarch64.so.1。指定工具的 `libc` 列表是特征检测输出。原厂 FIT 内为 LZMA 压缩的 ARM64 Linux 4.4.60。`vendor.py` 提取 Image 和其中的内核配置。原厂启用 MSM 串口，未启用 PL011、VIRTIO_MMIO、VIRTIO_NET，导致 virt 的标准串口和网卡无法按该配置使用。串口空白不能证明内核未执行。
- 用清华 TUNA 的 Debian bookworm arm64 netboot 镜像，先按同目录 SHA256SUMS 校验 linux 与 initrd.gz。仅取通用内核和相匹配的 11 个驱动模块，来源及哈希见 `kernel.log`、`debian.sha256`。QEMU 10.2.1 使用 virt、Cortex-A72、TCG、3 vCPU、1 GiB RAM，未挂载服务器磁盘或共享目录。user 网络设 `restrict=on,ipv6=off`，仅转发两个回环 TCP 端口。
- `boot-guest.sh` 通过 `insmod.S` 编译的小程序在来宾中加载驱动，启动旁路的第二串口采集后 exec 固件 /init。后者进入固件 /sbin/init、preinit、procd 和原厂 rc.d 流程。保留固件程序、启动脚本和 Web 文件。因镜像初始没有 /etc/config/network，临时镜像补入 `network`，用单个 VirtIO eth0 模拟 LAN，沿用固件 `/lib/functions/uci-defaults.sh` 中的 192.168.10.1/24。没有真实 WAN。来宾根文件系统为内存中的 initramfs。
- `console.log` 为 ttyAMA0，`observe.log` 为 ttyAMA1。后者由 `observe.sh` 定期记录开机秒数、ip addr、netstat、ps、logread 末 60 行，首轮另有挂载和模块清单。日志采样可能遗漏两个快照之间的瞬时状态。各启动目录下的 `command.txt` 是实际 QEMU 命令，需先重建临时内核和 initramfs 才能使用。

## 失败记录与边界

1. `system/` 在第一个通用内核启动中，早期后台采集遇到 `can't open '/dev/null': No such file or directory`，第二串口为空。早期 curl 的错误原文包括 `Recv failure: Connection reset by peer` 和 `Send failure: Broken pipe`。仅见服务器转发端口不代表来宾已就绪。
2. `full/` 补早期设备节点后，来宾先出现 br-lan 未找到、getaddrinfo 失败和仅回环 80，稍后固件自行重新拉起 uhttpd 并绑定 LAN。随后首页仍返回 169 字节的 403，见 `full/late/`。首次解包时的 umask 077 使 4,333 个路径的权限与 SquashFS 不同，例如 index.html 从 0664 变成 0600。用受限的工作目录和仅在解包子进程生效的 umask 000 重提，除设备节点外的 5,322 个路径权限全部匹配，文件内容未变化，首页恢复 200。详见 `layout-first.txt`、`metadata-check.txt` 和 `restore.sh`。
3. `verified/` 的日志仍有 `/proc/mtd` 缺失、`SSDK Init Fail! RV[-26]`、iptables 的 filter/mangle 表缺失、厂商自定义网桥属性缺失及 mcsd 重复崩溃。固件包含板级功能，通用 virt 未提供相应硬件与完整旧版内核接口。不能据 Web 可用推定防火墙、网络加速、组播、闪存分区或实际升级可用。

## 复现与清理

在客户端运行下列命令。实际解包、编译、QEMU 和 curl 都在远程服务器内执行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-30/out/commands.sh'
```

默认模式从原始样本重建，执行指定探测、权限比对及通用内核启动。附加 `--history` 会先按顺序重做原厂内核及两次早期诊断，早期请求按近似的时间间隔发出，失败时序可能因负载而异。代码与输出保存在新的 `out/replay-XXXXXXXX/`，不覆盖主记录。脚本开头设置指定 PATH 和工作目录，要求 _work 尚不存在，服务器需要能读取 Debian 镜像站。镜像站的 current 可能更新，实际哈希和校验结果以各次 kernel.log 为准。

`commands.sh` 串行管理运行。`run-vm.sh` 记录自己的子进程 PID，设定最长运行时间，按停止标记结束并 wait。端口每次动态选择，见对应 verified/ports.txt（依次 HTTP、HTTPS）。可用性判断等待 procd 完成和 LAN 两个监听，超时也会尝试实际 GET。响应、快照和日志落盘后关闭实例，删除临时目录并核验样本。服务器上有其他任务的 QEMU，检查只匹配带本任务名称的实例，不向其他进程发信号。

## 从空工作目录复跑

用默认 `commands.sh` 实测，输出在 `replay-KBivD33Z/`。最早的 `verified/` 中 dnsmasq 读取 /etc/hosts 时遇到 Permission denied。除解包出的文件外，构建 initramfs 时还会加入 LAN 配置所在的目录，起初它们沿用了工作目录的 0700。现在 `build.sh` 在最终镜像内为 /etc 和 /etc/config 沿用原始目录权限 0755。复跑第 7 份快照记录 `read /etc/hosts - 1 addresses`，第 8 份出现 procd 初始化完成，第 9 份在来宾 92.98 秒同时观察到 LAN 80 和 443。

复跑服务器回环端口为 47973 → 80、57195 → 443。两种协议均再次返回 200 首页和含登录表单的 403 LuCI 响应，这次首轮 LuCI 含头共 71,681 字节。首页、CSS 和 JS 均与固件文件匹配。mcsd 的崩溃循环和部分厂商网桥接口缺失仍可复现。主记录与复跑记录都保留，以便对照。

复跑以 QEMU exit=0 结束。最后用 `pgrep -a qemu-system` 按本次名称核对，检查各轮转发端口、工作目录和样本 SHA-256，结果见 `qemu-after.txt` 与 `integrity-after.txt`。本任务的实例均已退出，_work 已删除，sample.fw 校验一致。原始样本和探测工具仍在上一级目录。
