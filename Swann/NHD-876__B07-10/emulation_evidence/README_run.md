# B07-10 固件启动记录

2026-12-28 UTC，在 Tsinghua 远端 Linux 的 `~/lab_runs/B07-10/` 执行。时间以远端 UTC 为准。原件为 8 MiB，SHA-256 为 `0e27dd35860dad7ec9c029a025d47d3e17f26ffb646c506de07e4a8a33f679a9`。

## 结论

**部分启动，未得到可用的 Web 界面或升级服务。** 原样本在 QEMU 中运行到 RT-Thread 2.1.0 的应用初始化，挂载了 app 分区，启动了 lwIP 2.0.2，完成 DHCP 并使用 10.0.2.15。模拟的 PHY 报告 100/Full。两次使用原始闪存内容的联网运行均出现传感器初始化错误、默认配置文件打开失败和重启提示。36 秒内没有看到第二次启动横幅。增加一个临时配置文件别名的对照运行也未进入可用状态。

### 三轮联网实测

每轮独立启动一个 VM，运行约 36 秒，结束后通过 QMP 退出。三个端口依次使用，仅绑定服务器回环地址，均转发到客户机 10.0.2.15 的 TCP 80。端口是动态分配的，重跑以 `manual.json` 和每轮的 `forward.txt` 为准。

| 运行目录（rtboot 下） | 初始闪存内容 | 宿主监听 | GET / 时刻，秒 | 结果 | 串口原文 |
|---|---|---|---|---|---|
| network | 原样本 | 127.0.0.1:41659 | 6、11、16、22、30 | 5 次超时 | console.log |
| alternate | 只在副本添加 SC5238 配置别名 | 127.0.0.1:38587 | 6、8、10、12、16、22、30 | 8 秒连接重置，其余超时 | console_alternate.log |
| repeat | 再次从原样本启动 | 127.0.0.1:52361 | 6、8、10、12、16、22、30 | 8 和 10 秒连接重置，其余超时 | console_repeat.log |

- 19 次 curl 都没有收到 HTTP 字节，其中 16 次退出码为 28，3 次为 56。curl 使用 HTTP/1.1、`Host: 192.168.0.1` 和 `Connection: close`，与原探测工具的 Host 一致。只请求了根路径，未登录、未提交升级请求。
- `rtboot/repeat/ethernet.log` 记录 DHCP Discover、Offer、Request、ACK 及源地址为 10.0.2.15 的 ARP。约 8.014 和 10.012 秒可见客户机从 80 发出 TCP RST+ACK（flags=14，十六进制）。这些时刻该端口没有接受连接。超时本身无法判断其他时刻的监听状态。
- `netstat.txt` 是宿主机 `ss -H -lntup` 按当前 QEMU PID 过滤的输出。宿主接受连接仅表明转发已建立。FinSH 打印口令提示，未登录，无法获得客户机内部完整监听表。观测到的 UDP 68/67 是 DHCP 客户端与 QEMU 用户网络的交互。未确认任何固件 Web 接口在线。
- 离线文件中有 `www/index.html`，其脚本转到 `doc/page/login.html`。两者是静态资源。没有据此推断运行时 URL、后台接口或升级功能可用。

## 启动中断的位置

两轮原始闪存均出现以下输出。完整上下文见对应串口文件，包含控制符和原始换行。

```text
[ap_filesystem_init2, line:205] INFO: Mount app done!
[multi_sensor_probe, line:45] ERROR: FHAdv_Isp_SensorInit error, return=-2
!!!!! No sensor
!!!!! Unknown sensor: sc5238_mipi@anlian*2560x1440
[vbus_mesg_doinit][audio_serv]VBUS Server is not available.
[_db_load, line:1674] ERROR: Invalid db, file size not match 5753!=-17
[ut_file_copy, line:370] ERROR: Open file fail: /app/rsc/ipc_def_db.txt
Restarting system...
```

JFFS2 中有五个按传感器命名的 `ipc_def_db_*.txt`，缺少上述通用文件。硬件信息中的传感器选择为 auto，串口还记录了 `fh_i2c_xfer, transfer timeout`。现象符合传感器未识别后无法选用默认配置的情况，无法仅凭这些日志确定真机行为。

对照实验由 `rtboot/profile.py` 在一次性副本 0x510000 处写入 54 字节 JFFS2 目录项，使 `rsc/ipc_def_db.txt` 指向已有的 `ipc_def_db_sc5238_mipi.txt`（inode 30）。选择依据是串口中出现的传感器名，不代表已探测到真实传感器。此轮未再出现上述打开失败，随后出现如下原文。

```text
[vbus_mesg_doinit][v_score]VBUS Server is not available.
[vbus_mesg_doinit][usr_vbus_serv]VBUS Server is not available.
vbus_client_init failed.
[FH_GVBUS_CLI]connect vbus service usr_vbus_serv failed
HDT_Init: FH_GVBUSCLI_init() failed!
data abort
```

异常栈标记为 `thread - app_entry stack:`。ARC 镜像已加载，副核没有执行。VBus、传感器、音视频和时钟模型均不完整。日志能说明初始化在哪一步停止，不能把异常单独归因于某个外设或固件本身。

## 提取及首次探测

1. 通过 `ssh -o BatchMode=yes Tsinghua` 进入服务器，按要求设置 PATH，并查看探测脚本和 `--help`。远端已有 `out/parts.txt`、`out/unpack.py` 等旧文件，原样保留。旧脚本把 LZOP 的全部标志强制等于 1 而报 AssertionError。本次使用 `rtboot/extract.py`，对样本实际标志 0x03000001 和 10 个块的 Adler-32 逐一校验。
2. 依据 `sysinfo/mtd` 的 64 KiB 分区表、binwalk 和 CIMG 头切出分区。0x50000 为 LZMA 的 rtt-arc，0x90000 为原始 ARM 前段，0xc3040 为 LZO 后段，0x2c0000 到 0x600000 为 JFFS2。Jefferson 解出 258 个文件，没有 ELF。板卡标记 ANLIAN-FH8856，固件 v01.00.230109.1501。主程序由两段拼合，共 2633728 字节，区间为 [0xa0000000, 0xa0283000)。`file` 为 data，`readelf -h` 报 `Not an ELF file - it has the wrong magic bytes at the start`。复位向量、A32 小端反汇编、U-Boot 的 `ucimg a0000000 90000; go a0000000` 及实机码执行轨迹共同支持此装载方式。
3. 先在 `~/IotAgentQemu` 用指定 Python 和 `_work/b07_run/rootfs` 运行 `emu_boot_probe.py --probe "GET /"`。退出码 1，`arch=unknown`、`web_daemon=""`、`outcome=UnsupportedArch`。没有 host_port，也没有发出 HTTP 请求。工具在写入 --json 之前返回，`boot.json` 是通过 JSON 解析检查后逐字节复制的 `boot.log`。手动 QEMU 结果另见 `manual.json`。
4. 该固件的 RTOS 与应用链接在平坦镜像内。JFFS2 是数据及网页分区，无法作为 Linux 用户空间启动。手工方案直接复现 U-Boot 移交后的 ARM 执行，未运行引导 ROM、U-Boot 或额外的 Linux 内核。服务器 QEMU 10.2.1 的 ARM machine 清单无 FH8856。

## 手工仿真与限制

| 阶段 | 关键观察及处理 |
|---|---|
| bare926 / bare1176 | ARM926 执行到 cpsid 时触发 Undefined Instruction。改用 arm1176 后，写 0xe0200000 触发 Data Abort。 |
| flat1176 / uart / uartcpu | 以 4 GiB 稀疏内存覆盖 32 位地址空间，为外设寄存器提供后备存储。此容量不代表板载内存。UART 状态寄存器设为 6，读到启动横幅。SPI 状态及接收 FIFO 仍需模拟。 |
| mmio / ssi_probe / flash | 自写 QEMU TCG 内存回调，部分模拟 SSI 和 8 MiB SPI NOR，假设 JEDEC EF 40 17。早期插件参数错误见 mmio-args-error/trace.log，随后改用环境变量传入文件路径。 |
| dmainspect / dma / reset / timer | 根据固件写出的 DMA 描述符搬运闪存数据，以本地 qtest Unix 套接字向虚拟 CPU 提供中断。只模拟部分复位位、单调计数器、定时器。早期 reset 轮出现中断异常，原日志保留。 |
| release / extended / sdempty / overlay | 处理更多复位位，模拟无 SD 卡的 MMC。SPI 页写和擦除仅影响进程内的易失副本，退出即丢弃。固件随后能挂载资源分区。 |
| phy / txnic / profile | 模拟 MDIO 和链路状态，观察客户机发出 DHCP 请求。profile 是离线网络条件下的配置别名对照。 |
| network / alternate / repeat | 使用 GMAC 描述符、EMAC 中断、socketpair 和 QEMU user 网络。restrict=on，仅向 127.0.0.1 暴露一个到客户机 80 的 TCP 转发。每次从新的内存和私有闪存开始。 |

`-M none` 的串口后端文件为空。顶层的三个 console 文件来自插件在 0xa001a5cc 捕获的 UART0 发送字节，未做文本转换。早期 271 字节已与 `uartcpu` 独立 CPU 轨迹还原结果比对一致。复跑串口中包含一个 NUL，可用 `grep -a` 阅读。三个联网实验在 0xa7f00000 读回的 ARC 内容均与解包镜像相同。ARM 后段在运行末尾的首个差异位于 0xa027ed28，运行中内存已变化，未声称整段读回一致。各轮 QEMU 正常退出表示宿主进程已回收。

## 证据与重跑

- `layout.txt` 含分区、完整清单、架构及 readelf 原文。解包细节见 `rtboot/unpack.log`、`jffs2.log`、`decoded.sha256` 和 `boot-path.txt`。
- `probes.txt` 汇总每次命令、退出码和标准流。各轮 `curl-*.out`、`curl-*.err` 为未加工输出，`ethernet.log` 为帧头摘要，时间相对该轮开始。没有响应时 .out 是零字节文件。
- 每轮目录保留 `command.txt`、`monitor.log`、`qmp.jsonl`、`trace.log`、`exit.txt` 等。QEMU 跟踪上限为前 2 MiB 和末 8 KiB，原长度见 `trace.bytes`。三轮联网跟踪均未超限。中断计数见 `irq.txt`，外设模型事件见 `ssi.log`。初始原始记录和工具错误也一并保留。
- 在 Tsinghua 上执行 `bash ~/lab_runs/B07-10/out/commands.sh` 会重新解包、运行指定工具并串行重跑三轮联网测试。加 `--all` 也重跑外设模型的中间版本。重跑会更新同名日志，端口、时刻及早期外设模型的运行结果可能变化。入口依赖同目录的 rtboot 脚本和 C 源码。历史命令中的文件描述符由启动器传递，直接复制 QEMU 命令不能还原该连接。
- `cleanup.txt` 记录样本校验、本任务进程和端口清查。其他作业未改动。临时镜像、插件二进制、共享内存文件和套接字随 `_work/` 删除。

