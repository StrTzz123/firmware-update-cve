# B14-05 固件 QEMU 启动实录

**固件能启动到 Web 服务可用。** 在清华服务器 `manakaao` 上，QEMU 从 ARM 复位向量开始执行样本解出的程序。固件启动了任务调度和以太网，取得 DHCP 地址并响应首页请求。两次独立解包启动共 3 次 `GET /`，均收到 `HTTP/1.1 200 Ok`。调试期间的初始化失败及处理方法见下文。

**验证边界**　外设采用最小模型，无法确认整机自检通过。仅请求首页，未加载子页面，未执行升级、写入真实闪存、打印或测试持久化。没有发现可直接使用的 Linux 根文件系统。没有 guest shell、Linux 内核日志或 guest 端的 `ss` 输出。

## 网络与 HTTP 实测

时间均为服务器 UTC，日期为 2026-12-28。主跑证据在 `lan/`，复跑目录为 `replay_20261228T120936Z_488464/`，下文简写为 R。

| 运行 | QEMU 时间 | 宿主监听 → 虚拟机 | 证据 |
|---|---|---|---|
| 主跑 | 12:07:29 至 12:07:43 | `127.0.0.1:50247` → `10.0.2.15:80/tcp` | `lan/ss.txt`、`lan/usernet.txt`、`lan/curl1.out` |
| 重新解包复跑 | 12:09:43 至 12:09:59 | `127.0.0.1:49203` → `10.0.2.15:80/tcp` | R 下的 `lan/ss.txt`、`lan/ss_end.txt`、`lan/curl1.out`、`lan/curl2.out` |

- 固件 MAC 为 `00:1b:82:ff:80:00`。抓包显示其作为 DHCP 客户端使用 UDP 68，QEMU 用户网络在 `10.0.2.2:67/udp` 应答。完整交换为 Discover、Offer、Request、ACK，随后有 ARP 和 TCP 握手。仅确认固件 TCP 80 上的 HTTP 服务。宿主 `ss` 仅保留本次 QEMU PID 的行，无法据此列出固件内部的全部监听端口。
- 三次响应的 `Server` 均为 `Printer 5.1.0.0`，类型为 `text/html`，标题为 `MB340 Print Server`。HTML 框架引用 `/title.asp`、`/setup.htm`，图标引用 `/favicon.ico`。这些路径仅见于正文，未单独验证。版本串来自 HTTP 头，固件包文件名中的版本为 `VA2.12A.1`。
- 每次响应共 437 字节，其中正文 349 字节，结尾保留一个 NUL。SHA-256 为 `b1de6613736f2b539ca2c8d967b3ad8c1cf4e360c5a1b6f2d88686e71fd35775`。用 `verify.py` 从 QTest 读取的网卡发送缓冲中按 IPv4 长度提取本次 HTTP 负载，与 curl 输出逐字节比对，三次均相同。复跑的 `lan/wire.pcap` 还独立记录了两对请求和响应。可读摘要见同目录 `wire.txt`。
- `probes.txt` 保存主跑 `curl -i --raw` 的 stdout，包括原始 CRLF 和末尾 NUL。`curl.log` 为 stderr，`netstat.txt` 为宿主 `ss -H -lntup` 按 PID 过滤的原始行。每次 curl 的参数与退出码另见 `lan/curl*.cmd` 和 `lan/curl*.exit`。端口随运行动态选取，两次转发均已关闭。

## 样本和启动入口

1. 在 `~/lab_runs/B14-05` 读取 `emu_boot_probe.py` 源码及其架构判定逻辑。样本 SHA-256 见 `sample.sha256`。ZIP 内只有 `How to update firmware by Seagull Driver.pdf` 和 `MB4S_VA2.12A.1_EZD.NEW`。前者描述通过打印机驱动发送更新包。后者为 2,490,404 字节，带 `FuseMB4S` 头。文件列表、架构判断和 `readelf -h` 报错见 `layout.txt`。
2. `unpack.py` 校对头部长度及两层字节累加和（`11d37d9f` 和 `11d379eb`）。`TS01` 后按 LZSS 的 4096 字节环形窗口解码。初版将末尾单字节误作完整双字节引用，原报错摘录见 `unpack-first.log`。最终解码至最后一个完整标记，偏移 `0x2591e1` 的单字节 `d1` 未解释，未补数据。产生 5,041,448 字节的 `MB4S.bin`，SHA-256 为 `418173e0cd3fd63d2db8610806f5312564cb102c1e6a51a710e668188fbd82aa`。这份解码已能执行，尾部格式仍有不确定性。详见 `decode.txt`。
3. `file` 将内外镜像识别为 data，`readelf` 报 `Not an ELF file - it has the wrong magic bytes at the start`。原始和解码后 binwalk 输出在 `binwalk.txt`、`decoded-binwalk.txt`。未找到可验证的 ELF、SquashFS、Linux init 或内核。按小端 ARM 指令解释的异常向量、栈地址及执行轨迹一致。加载基址推断为 `0x20000000`，首条 `ldr pc,[pc,#0x18]` 指向偏移 `0x20` 中的复位地址 `0x204bf450`。使用 ARM926 作为能执行该镜像的 CPU 模型，具体芯片型号未核实。
4. 按指定顺序先在 `~/IotAgentQemu` 运行原工具。没有 Linux rootfs，故传入实际解包目录 `_work/unpacked` 作为最接近的输入。工具给出 `arch=unknown`、空 `web_daemon`、`outcome=UnsupportedArch`，退出码 1。该分支在启动 VM 与写入 `--json` 前返回，没有 host_port 或 HTTP 响应。`boot.log` 是原始合并输出，`boot.json` 是该 JSON 输出的逐字节副本。**实际系统级仿真结果见 `system_boot.json`。**

## 逐步启动与失败原因

在 `qemu-system-arm 10.2.1` 下使用 `-M none -cpu arm926`、单核 TCG 和 raw loader，直接运行固件。没有另加通用 Linux 内核或 initramfs。下表的目录均保留当次的 QEMU 参数、运行日志、寄存器、内存映射及进程状态。地址和状态位按本镜像的实际访问推断。

| 目录 | 观察及处理 |
|---|---|
| `arm926/` | 576 MiB RAM，进入复位代码后切换 IRQ、FIQ、SYS 模式。在 `0x2033ffa8` 写高地址外设，出现 `Taking exception 4 [Data Abort] on CPU 0` 及 `DFSR 0x8 DFAR 0xfffff124`。 |
| `flat/`、`uart/` | 改用 `reserve=off` 的 4 GiB 地址空间，让高地址先有内存承接。分别遇到 `0x2033fdec` 和 `0x2032a758` 轮询等待，给串行发送状态 `0xfffff214` 设 `0x202`，给 ADC 状态 `0xf804c030` 设 `0xfff`。 |
| `adc/`、`nand/` | 闪存识别未给出可用几何参数。给数据寄存器 `0x40000000` 设静态测试值 `0xda`，后续在 `0x2036596c` 等待时钟状态。这里没有实现真实 NAND 读写。 |
| `clock/`、`pit/`、`ticks/` | `0xfffffc68=0x40` 后出现任务栈切换，进入等待节拍的循环。首次 IRQ 试验反复停在 `0x18`，只进入一次 IRQ，计数没有增加。 |
| `pitirq/`、`ohci/` | 在 IRQ 向量处撤销电平，移除断点并单步越过向量后重装。固件自己的处理程序连续处理 320 个节拍。随后在 `0x2048e520` 等待控制器复位位自清，模拟 `0x00600008` 位 0 自清后推进至 MDIO 等待。 |
| `mdio/`、`emac/`、`extended/` | `mdio` 试跑未启用 IRQ 配置，仍停在时钟等待。修正后设置管理接口空闲位，固件两次尝试识别 PHY，未匹配时走 `0x20322c90` 失败分支。延长至 2400 个节拍也没有建立收发队列。 |
| `phy/`、`queue/` | 提供模拟 PHY 的标识和链路协商寄存器，观察到固件安装以太网 IRQ 24，配置 TX/RX 队列，并在 TX 缓冲写出 DHCP 请求，见 `queue/transmit.txt`。 |
| `lan/` 和 R 下的 `lan/` | 通过 QTest 在模拟网卡的 DMA 队列与 QEMU 网络之间传递帧，正常经历 DHCP 和 HTTP 交互。主跑处理 2092 次 IRQ，节拍计数为 2075，复跑处理 2092 次 IRQ，节拍计数为 2066。其余为以太网中断。 |

`run_vm.py` 管理 VM、QMP 和超时，`timer.py` 通过私有 UNIX 套接字触发 IRQ 并模拟 MDIO 等外设，`ethernet.py` 连接收发队列与 QEMU stream。QEMU user 网络设置 `restrict=on`，仅将本机回环 TCP 端口转发至虚拟机 80。HTTP 内容全部由固件产生。没有修改样本或给固件代码打补丁。节拍由宿主驱动，时间间隔不可用于实机性能判断。

QEMU 的 `qemu-system-arm: warning: hub 0 with no nics` 已保留。该配置经 hub 连接 stream 和 user 后端，网卡寄存器及 DMA 由外部模型处理。抓包和固件 TX 数据共同确认流量通过。`console.log` 原样为 0 字节，空机型没有接入该板的实体 UART。模拟发送寄存器只采样到 `0xf0`，没有可读串口文本。主跑 `qemu.log` 为 QEMU 指令块和异常日志，`lan/qemu.bytes` 显示此次未截断。其他阶段若超限则仅留前 1.5 MiB 和末 32 KiB，详见各目录的 `qemu.bytes` 与 `qemu.tail`。

## 复现与清理

在客户端运行以下命令，所有解包、仿真和探测都在远程服务器完成。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-05/out/commands.sh'
```

脚本校验样本，创建独立的 `out/replay_时间戳_PID/`，重新解包，调用原工具，随后运行已验证的 QEMU 配置并请求两次首页。每次自动选择回环端口，记录后关闭 VM 并删除本次 `_work/`。复跑环境和脚本哈希见 R 下的 `tools.txt`。如需顺序重放初期诊断，可在远端运行 `B14_STAGES=all bash ~/lab_runs/B14-05/out/commands.sh`。仅默认流程做过完整的脚本复跑。底层 `lan/command.txt` 记录实际 QEMU 命令，需配合脚本驱动外设。

`runs.tsv` 按 UTC 列出本次 17 个依次运行的 QEMU 进程，时间区间没有重叠，均已退出。进程退出码 0 表示 QEMU 已正常关闭。启动是否成功以 HTTP 证据为准。`cleanup.log` 记录 `pgrep -a qemu-system`、端口复查、工作目录清理、样本校验和响应比对。共享服务器上其他任务的进程仅记录 PID 与程序名，未操作它们。

