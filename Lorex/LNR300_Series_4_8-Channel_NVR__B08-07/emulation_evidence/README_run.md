# B08-07 固件 QEMU 启动记录

**固件部分启动。** QEMU ARM 全系统在替代内核上进入原厂 BusyBox 用户空间，执行到 `/home/app/hicore`。主程序在初始化看门狗时出错，随后出现 `Segmentation fault`，退出码为 139。三次替代内核启动共采集 12 份监听快照，只看到 inetd 的 FTP 和 Telnet。对虚机 TCP 80 的 9 次 `GET /` 都被重置，未收到 HTTP 状态行。本环境尚不能验证 Web 界面或升级流程，未提交升级请求。

运行位置为 `Tsinghua:~/lab_runs/B08-07/`。通过 `ssh -o BatchMode=yes Tsinghua` 执行。服务器记录从 2026-12-29 02:44:43 到清理时 02:52:22（UTC+8）。串口中的应用日期使用 UTC，方括号里的内核时间和 `/proc/uptime` 按虚机开机计时。

## 启动结果

| 轮次 | 镜像与改动 | 服务器本机转发端口 | 结果和原始记录 |
|---|---|---|---|
| 指定工具 | 在 `~/IotAgentQemu` 执行 `emu_boot_probe.py`，传入重建的根目录和 `--probe "GET /"` | 无 | `armel`、`uClibc`、`bus_mode=none`，`web_daemon` 为空，`NoWebDaemon`，退出 1。见 `boot.log`、`boot.exit` |
| 原厂内核 | QEMU virt，Cortex-A15，768 MiB，原始 ARM zImage 2.6.37 和 gzip Minix 启动盘，禁用网卡 | 无 | 14 秒超时，退出 124。串口 `console-original.log` 为 0 字节，终止消息见 `qemu-original.log`，退出码见 `original.exit` |
| 原厂脚本基线 | Debian 6.1.0-50-armmp，保留原厂启动脚本，增加虚机引导及采样脚本 | 41911 | 执行到 `start.sh`，模块拒载，应用标准输出未完整进入串口。见 `baseline/` |
| 串口跟踪，主记录 | 同一内核，在内存镜像副本中将 rcS 输出送往控制台，增加 shell 跟踪与后台进程退出码记录 | 59925 | `failed to open watchdog`，errno 6，`hicore exit=139`。见本目录 `console.log` 第 420–445 行 |
| 设备占位诊断 | 仅将实验镜像中 `S_udev` 创建的 `/dev/hikio` 从字符设备 253,0 改为 1,3（空设备），单独收集 hicore 输出 | 45877 | `set watchdog timeout failed`，errno 25，`hicore exit=139`。见 `io-test/console.log` 第 428–454 行 |

`emu_boot_probe.py` 在自动识别失败时直接向标准输出打印 JSON 并返回，未运行 VM 和探测，也未写入 `--json` 指定的文件。对 `boot.log` 做 JSON 解析校验后原样复制为 `boot.json`。上述三个端口均由后续手工构造的 QEMU 分配。原厂 2.6.37 内核包含 TI8148EVM 和 TI81xx 标识，当前 QEMU 10.2.1 的机型清单没有对应板卡。板级配置或串口不匹配可以解释无输出，现有证据无法精确定位原厂内核的停点。见 `platform.txt`。

## 固件组成与重建范围

- `sample.fw` 为 ZIP。随包说明标注 LNR300 系列 LNR340/LNR380，V2.2.7 build 131218。SHA-256 为 `07218fcaf3adf6d20d67f2a09f050732793a5da28f1c79e935d8c51978e2ed4c`。
- 从 `digicap.dav` 中按 binwalk 签名和 gzip 流边界提取。十进制偏移 5072539 为 uImage，5072603 为 ARM zImage，9145358 为 gzip initrd，解压后为 4 MiB Minix V1。按 Minix 目录、inode 和直接、间接块读取文件，保留符号链接。三个设备节点仅在 newc 镜像中创建，服务器上没有挂载文件系统或创建宿主设备。
- `/home/app/hicore` 大小 9458180 字节，ELF32 小端 ARMv7 EABI5，动态链接，解释器为 `/lib/ld-uClibc.so.0`。入口地址 `0xdb58`。原始 `file`、`readelf -h`、依赖、目录清单和设备元数据见 `layout.txt`。文件名和边界依据启动脚本、tar 成员、ELF 和相邻内容推定，详见 `overlay.txt`。这里重建了启动用文件，未恢复完整物理闪存、持久配置或所有厂商分区。
- 为便于自动识别，解包树含已展开的 `home/app` 和 `opt`。QEMU 的 initramfs 刻意保留这两个空目录，由原厂 `start.sh` 在虚机内解压应用、Web 资源及工具。启动用归档和模块预置于 `/home/hik`。文件系统中确实有 `webs/index.asp`、`webs/doc/page/login.asp` 等文件，串口也确认已展开。未验证可访问的 Web 路径。
- 其他原始记录见 `archive.txt`、`unzip.log`、`binwalk.log`、`carve.log`、`minix.txt`、`startup.txt`、`cpio.log`。原始 DAV 的 `file` 检测结果仅为签名猜测，程序架构取自实际 ELF 和内核头。

## 主记录中的证据与限制

1. `console.log` 第 192–220 行显示 `/lab/init` 装载匹配替代内核的 virtio 模块、配置网络并执行原厂 `/bin/init`。随后依次执行 `/etc/inittab` 中的挂载、`inetd` 和 `/etc/init.d/rcS`，进入 `/home/hik/start.sh`。最后一次采样仍有 PID 1、inetd 和 udevd。
2. 第 230 行为 `mount: Mounting /dev/mtdblock1 on /home/hik failed: No such device`。后面的 `mount jffs2 filesystem done.` 是脚本无条件输出。预置目录让启动继续，但没有真实 JFFS2 分区。pppoed 报 `devCfg.bin` 及其备份读取失败。iSCSI 启动器打印了启动消息，后续采样未确认常驻或监听。tunnelStart 曾短暂运行，之后退出。
3. 第 297–301 行显示 `cmemdrv.ko` 和 `mcasp.ko` 的 `version magic` 为 2.6.37，6.1.0-50-armmp 拒绝加载，均报 `Invalid module format`。原厂 `S_udev` 创建了设备节点，但虚机没有等价的 TI 板级驱动。第 433–444 行出现 `failed to open watchdog`、`fatal error occured, errno is 6(No such device or address)`、段错误和退出码 139。
4. 设备占位诊断把错误推进到 `fatal error occured, errno is 25(Inappropriate ioctl for device)`。空设备不提供看门狗控制操作。这支持板级 I/O 依赖阻塞初始化的判断。没有证据说明补齐这一项就能恢复全部业务。未修改主程序或强制加载不兼容模块。

## 网络与 HTTP

三轮均为 `qemu-system-arm` 的 `virt,highmem=off`、Cortex-A15、单核 TCG、1 GiB RAM，virtio-net 配合 `restrict=on`。虚机 `eth0` 为 `192.168.0.15/24`，`lo` 为 `127.0.0.1`。只把 `127.0.0.1:<当轮端口>` 转发至虚机 `192.168.0.15:80`，FTP 和 Telnet 均未对宿主转发，也未进行登录测试。

| 虚机地址 | 证据 | 解释 |
|---|---|---|
| `0.0.0.0:21/tcp` | 套接字 inode 9830，PID 102 的 fd 5 | inetd 配置的 FTP |
| `[::]:23/tcp` | 套接字 inode 9829，PID 102 的 fd 4 | inetd 配置的 Telnet，tcp6 |
| `80/tcp`、`443/tcp` | 12 次采样均未见监听 | HTTP 仅请求 80 的根路径，未探测 HTTPS |
| UDP | 所有采样的 udp、udp6 表均无条目 | 限于采样时段 |

以上 inode 和 PID 来自主记录第 384–407 行，可与 `startup.txt` 内的 `inetd.conf` 对照。主记录四次采样的虚机 uptime 为 8.99、20.11、33.45、49.75 秒。`SAMPLE` 后的数字是本轮采样前的等待秒数。基线的旧版 BusyBox 不支持 `netstat -p`，回退到 `netstat -an`。其 `grep` 小程序也不可用。后两轮改为 `netstat -lntu` 并直接输出进程 fd 和内核 socket 表。

每轮目录均有 `run.log`（完整 QEMU 参数、时间、PID 和退出状态）、`qemu.log`（标准错误）、`console.log`（串口）、`netstat.txt`（逐字节截取串口中的 netstat 输出）、`host-ss.txt`（仅该转发端口）、`host_port.txt` 和 `probes.txt`（curl 命令、请求、原始输出与退出码）。curl 使用 `Host: 192.168.0.1`、`Connection: close`，与小工具一致。宿主 TCP 连接由 QEMU 接收，随后全部报 `curl: (56) Recv failure: Connection reset by peer`。没有 HTTP 响应头或正文。

## 复跑与清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-07/out/commands.sh'
```

`commands.sh` 使用同目录 `mkcpio.py`、`guest-init.sh`、`observe.sh`、`observe-serial.sh` 和 `run_vm.py`，依赖服务器现有 iotverify 环境、IotAgentQemu 及 `~/datasets/kernels/arm_virt/`。复跑先校验原样本，若已有 `_work` 则停止。新日志放在 `out/replay-时间-PID/`，端口动态选择。各 VM 顺序运行，退出时按本次工作路径检查进程并清理临时文件。

本次对脚本做了语法检查，重新执行解包及镜像组装并逐字节核对末轮 CPIO。校验结果见 `verification.txt`。已用 `pgrep -a qemu-system` 按本任务路径确认没有残留 VM，三个本机转发端口均已释放。服务器上的其他任务未作处理。`_work/` 已删除，`sample.fw` 前后 SHA-256 一致。见 `cleanup.txt`。

