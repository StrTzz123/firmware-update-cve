# B15-09 固件 QEMU 启动记录

**结果**　两次冷启动均进入原固件 BusyBox init、启动脚本及应用主循环。原生 `aistreamer` 在 TCP 80 提供了固件首页。三次 HTTP 200 的正文都与 `/WebUI/index.html` 逐字节相同。适合继续做首页加载测试。板级驱动、持久化分区和升级写入仍未验证，不能据此认定整机功能完整。

2026-12-28 在 Tsinghua 远程 Linux 上执行。工作目录为 `~/lab_runs/B15-09`，宿主时间为 UTC+08。两次虚拟机顺序运行，均已退出。记录中的转发端口只在对应轮次有效。

## 样本与自动工具

- `sample.fw` 共 57,291,590 字节，SHA-256 为 `5eaa21b3a057852f58dc2eafe35b6b63d53b6e01bfa109dfd298eacf28d27f1e`。版本 `A1D-504-S1.06.18-AC`，包内含 Hi3516A U-Boot、Linux 3.4.35 uImage、UBI、版本文件和升级补丁。未执行补丁。
- gzip 解压后为 GNU tar。用 `ubireader_extract_files` 提取 `rootfs_hi3516a_2k_128k_64M.img`。PEB 为 131,072 字节，LEB 为 126,976 字节，序号 668653237，卷名 ubifs。根目录为 `_work/unpacked/668653237/ubifs`，共 1,262 个条目。文件清单及 ELF 头见 [layout.txt](layout.txt)。
- `/bin/busybox` 和 `/usr/sbin/aistreamer` 均为 32 位小端 ARMv7，EABI5、soft-float、glibc，解释器为 `/lib/ld-linux.so.3`。配置与服务启动行号见 [boot-chain.txt](boot-chain.txt)。
- 先在 `~/IotAgentQemu` 下运行用户指定的 `emu_boot_probe.py --rootfs … --probe "GET /" --json …`。退出码 1，返回 `arch=armel`、`supported_by_substrate=true`、`web_daemon=""`、`outcome=NoWebDaemon`。自动识别按常见独立服务名匹配，未识别集成在 `aistreamer` 里的 HTTP 服务。该分支在创建 VM、分配 host_port 和写 JSON 文件前返回。因此 [boot.json](boot.json) 是 [boot.log](boot.log) 中原始标准输出的逐字节副本。手动启动结果单独保存在 [verification.json](verification.json)。

## 手动全系统启动

本机型列表 [arm-machines.txt](arm-machines.txt) 中没有 Hi3516A 板型。使用 QEMU 10.2.1 的 ARM virt、Cortex-A15、TCG、768 MiB 和服务器现成的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。直接引导替代内核和内存根文件系统，未运行原厂 U-Boot 或 3.4.35 内核。启动参数见两轮目录的 `qemu.cmd`。

1. `initramfs.py` 从 UBIFS 索引读取原始文件模式、UID 和 GID，用提取出的文件内容和符号链接创建 gzip 压缩的 newc。普通用户解包会丢失执行权限，所以将 inode 权限写入归档。补入 console、null、匹配内核的 virtio 模块和 `/lab` 启动、采集脚本。固件应用程序、网页及原启动脚本内容保持不变。构建调试时曾出现 `UBIFS Fatal: Super block error: 'ubi_file' object has no attribute 'leb_size'`，将逻辑擦除块读取器的参数改成解析后的 UBI 对象后构建成功。
2. `/lab/labinit` 挂载 proc、sysfs、devtmpfs，加载 virtio 网卡，配置 lo 和 eth0，预建内存目录 `/etc/config`、`/mtd_backup`、`/var/run`。启动只读观察脚本后用 `exec /sbin/init` 交给固件。PID 1 为 init。固件的 `/etc/inittab` 依次调度 rcS 和 service，后者调用 streaming，启动 ivs、aistreamer、监控脚本和 Dropbear。
3. 使用 QEMU 用户网络 `restrict=on`，仅把访客 `192.168.0.100:80` 转发到宿主 127.0.0.1 的动态端口。访客 `eth0` 为 `192.168.0.100/24`，`lo` 为 `127.0.0.1`。末次路由表只有直连子网。每次 curl 前以宿主 `ss` 核对监听进程为本轮 QEMU，禁用代理。只请求 `GET /`，Host 为 192.168.0.100。
4. 首轮 `base` 配置 2 个 vCPU，内核报告 `CPU1: failed to come online`，实际单核继续启动。ttyAMA0 同时记录系统日志和采样，早期文件可能混有应用消息。复测 `confirm` 改用单核、`virt,highmem=off`，以独立 `/dev/vport0p1` 输出 [原始快照](confirm/snapshots.log)，ttyAMA0 记录 [完整串口](console.log)。串口第 190–244 行为 init 与板级脚本，第 293 行启动 AIStreamer，第 517 行报告 `httpd started on 80`，第 535 行进入 `MainEventLoopRun`，第 555 行有 `PINGPONG: Detect the streamer_ready file!`。末次采样仍有同一 PID 363 及 `alive_check`。

## HTTP 实测

访客时间取每次采样开始时的 `/proc/uptime`，随后才执行 curl。固件把访客时钟设到了 2012 年，响应 Date 和部分应用时间戳不代表测试日期。

| 轮次 | 本地转发端口 | 访客运行秒数 | curl 结果 | 正文字节数 |
| --- | ---: | ---: | --- | ---: |
| base / early | 51863 | 19.76 | 退出 56，连接重置 | 0 |
| base / normal | 51863 | 34.11 | HTTP/1.1 200 OK | 76,949 |
| confirm / early | 57981 | 14.88 | 退出 56，连接重置 | 0 |
| confirm / normal | 57981 | 38.60 | HTTP/1.1 200 OK | 76,949 |
| confirm / later | 57981 | 79.38 | HTTP/1.1 200 OK | 76,949 |

两次 early 的访客 netstat 都还没有 80 监听，宿主转发已经存在。原文为 `curl: (56) Recv failure: Connection reset by peer`。后续复测以实际 HTTP 响应和正文匹配判断就绪。

成功响应的 Server 为 `Httpd v1.0 05may2008`，Content-Type 为 `text/html`，含头共 77,244 字节。正文和固件首页的 SHA-256 同为 `f6446299af96d2da35406683cc767af8f2bab5f680cfa671f9f1dedb7ed9ffa1`。见 [末次原始响应](GET_root.http)、[复测命令及输出](probes.txt)、[比对结果](verification.txt)。各轮次目录的 `*.http` 与 `*.curl.stderr` 分别是 curl 原始标准输出和错误输出，零字节表示该流没有内容。

## 访客监听与接口

取自复测末次 [netstat -lntup](netstat.txt)、[进程表](ps.txt) 和 [网卡信息](interfaces.txt)。端口用途按固件配置标注，只有 TCP 80 做了应用层验证。其余服务没有转发或发起连接。

| 进程 | TCP 监听 | UDP 绑定 | 说明 |
| --- | --- | --- | --- |
| aistreamer | 80、443、6001、6002、7070 | 6005 | HTTP、HTTPS、控制、流、RTSP 和设备发现 |
| dropbear | 10302 | — | 同时有 IPv4 和 IPv6 监听 |
| SysMnd | 20189 | — | 固件系统服务 |
| wan_daemon | — | 68 | DHCP 客户端 |
| snmpd | — | 161 | SNMP |

80 在访客 netstat 显示为 `:::80`，从 IPv4 转发取得了完整页面。固件输出过 `Starting FTP Server ...`，采样未见 21 监听。宿主转发记录见 [host-ss.txt](host-ss.txt)。

## 未完成的硬件初始化与测试边界

- /dev/mtd1、mtd6、mtd7 缺失。串口记录 `Cannot access MTD device /dev/mtd1: No such file or directory`、`*** UBIFS: Attach err for config area ***` 和 `*** UBIFS: Attach err for backup area ***`。S03eeprom 采用固件默认 E911.conf，实际板卡型号未确认。配置和备份写入仅存在于内存，未验证掉电保存、分区切换或升级刷写。
- 原厂 mmz、rtc、xra1201、hi_gpio 模块针对 3.4.35，加载到 6.1.0-50-armmp 时出现 `invalid module format`。虚拟板缺少海思图像处理硬件。串口可见 `open hi_mpip dev failed (No such file or directory)`、`HI_MPI_VENC_CreateChn failed`、`get venc stream timeout!` 和 `Error. Unable to set SDP`。视频采集、编码及 RTSP 出流未成功验证。若干 iptables 表也初始化失败。
- 仅验证 HTTP 首页。没有登录、执行网页脚本、上传升级包或调用升级接口。固件原始串口可能含运行配置，请按内部实验日志保管。

## 复现和清理

在本机用以下命令调用服务器上的复现脚本。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-09/out/commands.sh'
```

[commands.sh](commands.sh) 与同目录的 Python 和 shell 辅助脚本配套使用。重跑会把结果写入新的 `out/replay-*` 目录，使用新的本地端口，拒绝覆盖已有 `_work`。环境与输入摘要见 [environment.txt](environment.txt)。本次顶层原始输出选自 confirm 轮次，单次快照选取 later。首轮和复测全量文件分别在 `base/`、`confirm/`。单独的 qemu.cmd 依赖已清理的 initramfs，复现时由 commands.sh 重新生成。

两轮 QEMU 分别为 PID 1143811、2044460，采样完成后由运行脚本发 SIGTERM 并等待退出。对应 qemu.log 中的 signal 15 为主动结束。运行前后用 `pgrep -a qemu-system` 检查，qemu.before、qemu.after 仅保留 PID 和进程名，未操作其他任务的 VM。最终核验见 [cleanup.txt](cleanup.txt) 和 [checksum-after.txt](checksum-after.txt)。
