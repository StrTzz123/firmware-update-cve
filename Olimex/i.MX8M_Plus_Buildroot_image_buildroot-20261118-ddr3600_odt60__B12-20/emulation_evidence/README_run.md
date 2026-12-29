# B12-20 固件全系统仿真记录

**已引导到 Buildroot 串口登录提示。** QEMU 在适配后的 i.MX 8M Plus 设备树上运行样本自带的 Linux 5.10.9、原始 ext4 根分区、BusyBox init 和启动脚本。来宾获得 DHCP 地址并启动 Dropbear。两次监听快照只见 TCP 22。HTTP 与 HTTPS 均未取得页面或状态码，本次没有可供测试的 Web 升级入口，也未执行升级或刷写。

## 环境与样本

- 2026-12-28，以下时间均为服务器时间 UTC+08:00。通过 `ssh -o BatchMode=yes Tsinghua` 进入 `manakaao`。工作目录为 `~/lab_runs/B12-20/`，本文文件名相对于该目录的 `out/`。
- QEMU 10.2.1，TCG，`qemu-system-aarch64`。仅使用服务器已有工具。启动从 Linux Image 开始，跳过 Boot ROM、SPL 和 U-Boot。未验证从上电开始的引导链。
- `sample.fw` 为 gzip，28,842,324 字节。SHA-256 为 `52eb040103bf6a7eeb87d0c8cbfb005892ea4aa4587e7c1792ef03df7e0047fa`。
- 解压得到 192 MiB 的 MBR 镜像。分区 1 从扇区 16384 开始，64 MiB 的 FAT16，含 `Image` 和 `imx8mp-olimex.dtb`。分区 2 从扇区 147456 开始，120 MiB 的 ext4，卷标为 `rootfs`。
- 根文件系统为 Buildroot 2022.11-git，BusyBox 1.35.0，glibc。`/sbin/init` 指向 `../bin/busybox`。BusyBox、Dropbear、ip、dfu-util 均为 ELF64 小端 AArch64，使用 `/lib/ld-linux-aarch64.so.1`。分区信息、逐项文件清单、`file` 和 `readelf -h` 见 [layout.txt](layout.txt)。
- 使用 `gzip`、`dd`、`7z`、`debugfs rdump` 解包。[extract.log](extract.log) 记录了普通用户无法恢复属主的 1371 条提示，如 `rdump: Operation not permitted while changing ownership of _work/rootfs//lost+found`。导出目录用于分析和指定工具识别。实际引导直接使用磁盘副本，保留原始属主、权限和链接。四个 ELF 与原分区逐字节比对通过，原分区和诊断分区的只读 `e2fsck -fn` 均通过，见 [verification.txt](verification.txt)。

## 启动过程

| 顺序 | 环境 | 观察结果与证据 |
| --- | --- | --- |
| 1 | 指定 `emu_boot_probe.py`，请求 `GET /` | [boot.log](boot.log) 返回 `UnsupportedArch`，`arch=aarch64`，`supported_by_substrate=false`，`web_daemon=""`，退出码 1。工具在启动前返回，未产生 host_port 或 HTTP 结果。该分支只打印 JSON，故校验成功后按原字节将标准输出另存为 [boot.json](boot.json)。 |
| 2 | `imx8mp-evk`，4 核，1 GiB，原 DTB | [evk-original.log](evk-original.log) 第 319、357、483、564 行出现 `Internal error: synchronous external abort`。先后涉及 `cqhci_init`、`imx8_pcie_phy_init`、`fsl_dsp_probe`。32 秒采集窗口内未挂载根分区。 |
| 3 | `virt`，2 核，1 GiB，QEMU 生成的 DTB，原始 192 MiB 盘 | [virt-original.log](virt-original.log) 第 277–294 行显示挂载 `/dev/vda2`、运行 init、DHCP 成功及 Dropbear 启动。getty 仍指向板载串口，报 `can't open /dev/ttymxc1: No such file or directory`。该机型提供 `ttyAMA0`。 |
| 4 | `imx8mp-evk`，4 核，3 GiB，适配 DTB，根分区未加脚本 | [evk-adapted.log](evk-adapted.log) 第 341–363 行显示挂载根分区、启动 init、获取租约、启动 Dropbear，原生 `ttymxc1` 输出 `Welcome to Buildroot` 和 `buildroot login:`。 |
| 5 | 同一板型与适配 DTB，使用独立诊断副本 | [console.log](console.log) 第 340–363 行再次启动到登录提示，第 364–532 行记录运行状态，第 533–899 行含来宾 dmesg，第 914 行为 `reboot: Power down`。QEMU 退出码 0。 |

对照轮 2、3、4 分别由 `timeout` 在 32、20、30 秒后结束，`*.exit` 的 124 表示采集时限到达。QEMU 的终止消息保存在相应 `*.stderr`，判断实际启动程度以串口为准。第 5 轮由来宾主动关机。shutdown 中有 `umount: devtmpfs busy - remounted read-only`，随后完成断电。

## 板级适配与仿真范围

原设备树描述 Olimex i.MX8MPlus 外设，QEMU 提供 NXP EVK 模型。原日志同时出现 MMC 命令队列初始化异常、PCIe PHY 和 DSP 访问异常，以及 FEC 找不到地址 7 的 PHY。QEMU 设备树查询 `info qtree` 显示模拟的 PHY 地址为 1。结合通用机型对照，故障集中在板级设备与驱动的匹配。没有逐个外设做单变量归因。

- 使用原始内核和两个分区。仅在 EVK 的磁盘副本尾部补零至 256 MiB，满足 QEMU SD 卡容量要求。原 201,326,592 字节比对相同。所有运行均使用 `snapshot=on`。系统从 SD 总线 2 的 `/dev/mmcblk2p2` 启动，串口为 `ttymxc1,115200`。
- [adapt_dtb.py](adapt_dtb.py) 用服务器的 libfdt 生成单独的 DTB。关闭未使用的 MMC、FlexSPI、第二网口、PCIe/PHY、DSP、VPU 和 GPU 等节点。活动 MMC 采用 `fsl,imx6sx-usdhc` 兼容模式，4 位、25 MHz 上限、禁用 1.8 V。FEC 的 PHY 地址改为 1，MAC 与仿真网卡一致。完整差异见 [dtb-changes.txt](dtb-changes.txt)。3 GiB 内存配置下，原设备树的 960 MiB CMA 预留成功。
- 仍有时钟、SDMA 固件、PMIC、HDMI、音频及 regulatory.db 等告警，见 [dmesg.log](dmesg.log)。用户空间、以太网和串口已可用。硬件外设与真实板卡的一致性未经验证。
- 第 5 轮只在新复制的 ext4 内增加 [S99observe](S99observe)，通过原有 rcS 调用。它在后台采集运行态并请求关机，未替换 init、getty、认证或网络配置，未添加任何服务。见 [diag-prep.log](diag-prep.log)。

## 网络、服务与 HTTP

诊断轮于 19:40:33 启动，11.41 秒后收到来宾就绪标记，19:41:05 退出。确切命令、PID、时间和端口见 [qemu-command.txt](qemu-command.txt)、[run.json](run.json)。网络使用 QEMU user 模式，开启 `restrict=on`，两个转发仅绑定服务器回环地址。

- [network.txt](network.txt) 显示 `lo` 和 `eth0`，FEC 链路为 100 Mbps 全双工。eth0 的 MAC 为 `52:54:00:12:34:56`，从 `10.0.2.2` 获得 `10.0.2.15/24`。IPv6 地址为 `fec0::5054:ff:fe12:3456/64` 和 `fe80::5054:ff:fe12:3456/64`。
- [system.txt](system.txt) 显示 PID 1 为 init，根分区以 ext4 读写挂载，syslogd、klogd、udhcpc、dropbear 和 getty 均在运行。约第 9 秒与第 26 秒的 [ss.txt](ss.txt) 和 [ss-later.txt](ss-later.txt) 一致，只有 dropbear（PID 229）在 `0.0.0.0:22` 和 `[::]:22` 监听。未见 UDP 监听。未将 SSH 转发到宿主。
- [netstat.txt](netstat.txt) 先保留了 `netstat: invalid option -- 'p'` 原文。该 BusyBox 版本不支持进程选项，随即改用 `netstat -lntu`，进程信息取自 `ss -lntup`。
- [host-ss.txt](host-ss.txt) 中两个本机监听者均为 QEMU，PID 1538325。来宾中没有对应的 80 或 443 监听。仅连上本机转发端口无法说明 Web 服务可用。

| 服务器回环端口 | 来宾目标 | curl 结果 |
| --- | --- | --- |
| `127.0.0.1:33465` | `10.0.2.15:80` | 已发送 `GET / HTTP/1.1`，随后 `curl: (56) Recv failure: Connection reset by peer`，没有 HTTP 状态行。 |
| `127.0.0.1:41687` | `10.0.2.15:443` | TLS 握手期间出现 `unexpected eof while reading` 及 `curl: (35) Send failure: Broken pipe`，未进入 HTTP。 |

[probes.txt](probes.txt) 汇总命令、时间、输出与退出码。原始合并输出分别为 [http-curl.log](http-curl.log) 和 [https-curl.log](https-curl.log)。来宾的 `/var/www` 为空，BusyBox applet 列表未匹配 `httpd`，默认启动脚本中也未见 Web 服务。样本有 `dfu-util` 等命令行工具，无法由此确认存在 Web 升级功能。结论仅覆盖所测默认配置和观察窗口。

## 重放与收尾

[commands.sh](commands.sh) 记录解包、指定工具、各轮 QEMU 参数、核验和清理。[diagnose.py](diagnose.py) 启动诊断轮并采集串口、宿主本机转发和 curl 结果。保持 `out/` 下的这两个脚本、`adapt_dtb.py` 和 `S99observe` 在一起。以下命令从本机执行，所有计算在远端完成。

```bash
# 从样本开始运行成功路径，含指定工具和一次全系统诊断
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B12-20/out/commands.sh --quick'

# 另含三轮按时限结束的对照，按顺序逐台运行
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B12-20/out/commands.sh --full'
```

每次重放单独写入 `out/replay-时间-PID/`，自动选择新的回环转发端口。在 [快速重放记录](replay-20261228-194223-2557538/run.json) 中，19:42:34 从重新解包的副本启动，13.22 秒后收到就绪标记，仍仅有 Dropbear TCP 22，HTTP 和 HTTPS 分别返回 curl 56 和 35。19:43:08 来宾断电，QEMU 退出码 0。

[before.txt](before.txt) 和 [after.txt](after.txt) 记录样本校验与进程核对。共享服务器上的其他任务仅列出 PID 和程序名。只回收本任务启动的 QEMU，未操作其他进程。所有临时盘、导出目录和派生设备树均随 `_work/` 删除。样本 SHA-256 与开始时相同。
