# B08-19 固件全系统仿真记录

## 结论

在 Tsinghua 远端用 QEMU ARM 全系统仿真进入了固件 BusyBox init、rcS 和应用进程。用固件出厂配置初始化内存中的 /config 后，原厂 pmonitor 自动拉起 lighttpd，FastCGI 子进程也在运行。宿主的 HTTPS GET / 返回 HTTP/1.1 200 OK。570 字节的响应正文与解包得到的 /app/resources/www/htdocs/index.html 逐字节相同。来宾回环 HTTP GET / 也返回 200。

本次验证覆盖 Web 首页。不具备完整实机功能。QEMU 使用通用 Linux 内核，板级驱动、MTD 持久化、设备身份及音视频硬件未就绪。未登录、未跟随首页的 JavaScript 跳转、未提交升级、未写入闪存。FastCGI 已监听，动态页面和升级流程仍未验证。

## 样本和工具

- 通过 ssh -o BatchMode=yes Tsinghua 操作。远端目录为 ~/lab_runs/B08-19。主机日志采用远端时间 2026-12-29 UTC+08，来宾串口内的日期使用 UTC。各轮 run.json 含起止时间、PID、转发端口、curl 状态与停止原因。
- sample.fw 为 15,842,576 字节，SHA-256 为 f1b10f8f61180875b02ebb3d6b660225987d51cfe2f3292d9565beca9591fa6e。RomVersion 为 2.60.11.13.4。校验见 sample.sha256 和 cleanup.txt。
- binwalk 定位 SquashFS 于 2643400 (0x2855c8)，unsquashfs 解出 801 个普通文件、309 个符号链接、97 个目录。JFFS2 从 15357384 (0xea55c8) 开始。首次 jefferson 读取该位置到文件末尾，随后按 TAPR 表给出的 115504 字节精确重解，diff -qr --no-dereference 比对两棵树一致。parts.py 同时拆出六段数据并展开两段 uImage 的 XZ 载荷。parts.txt 列出偏移、长度与哈希。原始内核的版本字符串为 Linux 4.9.84。file 对无头裸二进制的类型猜测仅供参考。
- layout.txt 包含文件清单、符号链接、主程序 file、readelf -h 和依赖。BusyBox、phone、lighttpd、fcgiserver.fcgi 等均为小端 ARM ELF32，EABI5，硬浮点，解释器为 /lib/ld-linux-armhf.so.3。
- 首先阅读 emu_boot_probe.py，然后在 ~/IotAgentQemu 用指定的 iotverify Python 传入根目录和 --probe "GET /"。boot.exit 为 1，boot.log 返回 armhf、glibc、supported_by_substrate=true、web_daemon 为空、outcome=NoWebDaemon。该分支在写 --json 之前返回，boot.json 是经过 JSON 校验的原样 stdout 副本。这一步没有启动 VM，没有 host_port 或响应。自动检测候选目录不含实际的 /app/bin/lighttpd 与 /app/config/web/lighttpd.conf。

## 启动试验

各轮使用 qemu-system-arm 10.2.1、virt、cortex-a15、2 vCPU、512 MiB、TCG，逐轮运行。启动内核为 ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp。initramfs 由固件根目录与单独的辅助 newc 归档组成。/lab/start 加载配套 virtio 驱动、配置网络、启动只读日志采集后 exec /sbin/init，原厂 BusyBox 成为 PID 1。未改动固件可执行文件、启动脚本或 Web 端口配置。启动参数和每轮实际使用的来宾脚本保存在对应目录中。

| 目录 | 远端主机时间 | 宿主 HTTP / HTTPS 端口 | 结果 |
|---|---|---|---|
| native | 03:07:30–03:08:13 | 52699 / 34727 | 原始配置，进入 shell。HTTP 和 TLS 均失败。BusyBox 不支持 netstat -p，原始报错已保留 |
| compat | 03:08:25–03:09:21 | 44633 / 47217 | 用 SquashFS 的 /etc 填充内存 /config。固件自动启动服务，HTTPS 两次 200 |
| baseline | 03:09:31–03:10:14 | 49045 / 56737 | 复测原始配置。netstat -lntu 三个快照均无监听，后续启动脚本不可见 |
| oem | 03:10:21–03:11:42 | 48681 / 35557 | 叠加 JFFS2 的 app 和 config 后再填充内存 /config。HTTPS 三次 200，末次快照约在来宾开机 77 秒 |

### 原始启动受阻的位置

baseline/console.log 第 420、429、498、513 行记录以下错误。原始厂商模块针对 4.9.84 编译，通用内核的配套模块目录不含本次所需的 JFFS2 和 OverlayFS 模块，虚拟机也未接入板载闪存。

```text
wrong partition count
insmod: can't insert '/app/driver/configdev.ko': invalid module format
mount: mounting /dev/mtdblock4 on /overlay/ failed: No such device
mount: mounting overlay on /config failed: No such device
```

S09_dphone_init 在挂载失败后仍执行第 220 行 mount --bind /config /etc。这样隐藏了原有的 /etc/init.d，rcS 会跳过不存在的文件。baseline/guest.log 第 101–103 行确认 S40_network_init、S81phone 和 Web 的 custom_new.conf 均不可见。系统能进 shell，应用启动链在这里中断。baseline/probes.txt 保留了连接重置和 TLS 失败原文。

### 兼容模式做了什么

1. compat 在交给原厂 init 前用 tmpfs 挂载 /config 并复制 /etc 的内容。S09 仍会报告原始挂载错误，随后绑定到 /etc 的目录已经包含出厂配置和启动脚本。所有变化仅在来宾内存中生效。
2. S81phone 接续 /basic/scripts/init.sh、/app/scripts/app.sh、tools.sh 和 pmonitor.sh。compat/guest.log 第 360 行可见 pmonitor 执行原厂 lighttpd，第 382 行确认 lighttpd 已在运行。观察脚本预留的手动拉起分支没有执行。最终快照有 init、broadcastwatch、lldpd、pmonitor、netconfig、lighttpd、fcgiserver.fcgi、sip、autop、netcast、dma 等进程。未见 phone 主程序持续运行。
3. oem 为独立对照。SquashFS 的 General.conf 标为 IP60S，JFFS2 的配置标为 C60S。由于无法读取实机 OEMID，主动在来宾内把 JFFS2 的 app、config 分别合入 /app、/etc。oem/guest.log 中 Model=C60S，common.js 的哈希与 JFFS2 一致。该实验不能确定实机选用哪个 OEM 分支。
4. 仍可见 /dev/configdata 缺失、MI_SYS_Init error、open qca8334 device failed.、unable to open MISCDEV_FILE_PATH; 和 iptables 表初始化失败等信息。未模拟设备身份或专用外设。静态首页成功不能说明电话业务、音频、交换芯片或重启后配置持久化可用。

## 服务、接口与请求

QEMU 使用 restrict=on 的用户网络，仅在服务器 127.0.0.1 临时转发到来宾 192.168.76.10 的 TCP 80 和 443。来宾 lo 为 127.0.0.1/8，eth0 为 192.168.76.10/24。宿主 ss 的 LISTEN 行属于 QEMU，只有来宾 netstat、/proc/net 与进程文件描述符可以确认实际服务。

| 来宾地址 | 进程或功能 | 实测 |
|---|---|---|
| 0.0.0.0:443 和 [::]:443 | lighttpd | 通过 IPv4 转发 GET /，TLS 1.3，200，text/html。curl -k 仅用于本地测试，未验证证书信任 |
| 127.0.0.1:80 | lighttpd | 来宾 BusyBox wget GET / 为 200。转发目标是 eth0 地址，宿主 curl 报 (56) Recv failure: Connection reset by peer |
| 127.0.0.1:9000 | fcgiserver.fcgi | FastCGI 后端，配置前缀 /fcgi。未对该端口做单独请求 |
| 127.0.0.1:23 | telnetd | 仅观察监听，无转发、无连接 |
| 127.0.0.1 UDP 8082、8085、8092、30000 | vaMain | 在约 27 秒的快照出现，后续快照已消失 |

首页的 JavaScript 在 500 ms 后指向 /fcgi/do?id=1&id=1。这是观察到的页面引用，curl 没有运行脚本。本次只请求 GET /。HTTPS 正文 SHA-256 为 1aea2414df03ea4c5287fc75ac2ada68038ad86498faff2a3743c96f148bea35。启动脚本和 Web 配置摘录见 startup-evidence.txt，完整的端口与进程对应见各轮 verification.txt。

## 复现与日志索引

在服务器执行下列命令可重建默认配置的兼容试验。脚本会在采集完毕后关闭虚拟机，保留原有证据，另存一次复跑的结果。每次自动选择空闲端口。已有 _work 时脚本退出，以免覆盖其他运行。

```bash
ssh -o BatchMode=yes Tsinghua
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B08-19
bash out/commands.sh compat
```

- 可将 compat 换成 baseline、oem 或 all。all 按 baseline、compat、oem 串行执行。脚本使用各轮保存的 guest-init.sh 和 guest-observe.sh。复跑仍需服务器上的 IotAgentQemu、iotverify 环境、ARM 内核与模块。每轮 qemu.cmd 是实际命令记录，直接执行它之前需要重建已清理的 initramfs。
- 03:12:08–03:13:05 已在删除原工作目录后运行一次不带参数的 commands.sh。证据位于 replay.log 和 replay-20261229-031205-1797088/compat/。宿主 51125 转发 HTTP 失败，44387 转发 HTTPS 两次返回 200。来宾回环 HTTP 成功。合计三次带内存配置的启动，七次宿主 HTTPS GET / 的正文均与出厂首页相同。
- out 顶层的 console.log、guest.log、netstat.txt、host-ss.txt、probes.txt、guest-loopback.txt、verification.txt 和 run.json 均直接复制自 compat/。boot.json 和 boot.log 仅代表最初的自动探测。各轮以目录内文件为准。
- console.log 为串口原文，guest.log 为独立 virtio 串口输出，含 ps、网卡、路由、挂载、监听与应用日志片段。netstat.txt 提取其中的监听快照。host-ss.txt 仅记录本轮宿主转发端口。probes.txt 带命令、时间、stderr、stdout 和退出码。每次 curl 的原始标准输出单独保存为 *.response，原始错误流为 *.stderr。失败时零字节的响应文件是实际结果。qemu.log 里的 signal 15 为采集完成后由驱动脚本发出的终止信号。
- cleanup.txt 记录清理核对。所有本任务虚拟机均已退出，历史转发地址已失效。pgrep 只保留无关任务的进程号和程序名，未停止其他任务。_work 已删除，sample.fw 校验通过。
