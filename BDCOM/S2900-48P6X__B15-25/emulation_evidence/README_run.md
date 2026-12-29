# B15-25 固件全系统仿真记录

2026-12-28，Tsinghua 远端 Linux，工作目录 `~/lab_runs/B15-25/`。本次用 `ssh -o BatchMode=yes Tsinghua` 登录。所有时间采样均为宿主经过时间，虚拟机加速计时会改变来宾时间。

**部分启动，未进入可用的 Web 或升级环境。** 原始载荷能执行 VxWorks 初始化，串口报告设备 ID 及 BootROM 错误。另用计时器适配副本执行到 `root` 任务，产品信息初始化报错，随后触发断点并停在重启等待循环。仅有一行 `System startup OK` 不足以判定系统就绪。

## 样本与解包

- 输入 `sample.fw` 共 7,121,543 字节。SHA-256 为 `7c7516f75031822fcda64b19d5125b4d2c7d84de1f48cd029c4ddd7a89b64491`。原件只读使用。
- BDCO 头占 8,256 字节。按偏移 `0x30` 起的大端长度表，依次提取 `[0x2040,0x695db7)` 中 57 个独立 RAR 包。每个包有一个同名成员 `.temp`，用 7z 逐块输出并拼接，57 个长度及 CRC32 均通过。主镜像 29,462,720 字节。另存尾部 216,272 字节用于结构检查，没有当作可执行段加载。
- `layout.txt` 记录清单、散列、架构判断与原始工具输出。逐块明细在 `unpack.log`，签名结果在 `binwalk.txt` 和 `binwalk-image.txt`。后者还包含 HTML 片段的静态命中，未据此推定服务可用。
- `file` 将主镜像猜为 Applesoft BASIC，`readelf -h` 报 `Not an ELF file`。唯一的 ELF 魔数后面是无效的类别和字节序。头中两个地址字段均为 `0x80010000`，按大端 MIPS32 解码入口能得到连贯的 CP0 初始化及跳转，QEMU 实际执行了这些指令。镜像有 `WIND version 2.10`、`VxWorks Events`、`VxWorks 6.5` 和多种 Realtek 芯片标识。判断为大端 MIPS 的 VxWorks 单体镜像，具体板型与版本未经实机核实。
- 没有解出 Linux rootfs、独立 Web 守护进程或 initramfs。按要求先在 `~/IotAgentQemu` 中运行 `emu_boot_probe.py`，把实际解包目录 `_work/unpacked` 传给 `--rootfs`，请求为 `GET /`。工具退出码 1，`arch=unknown`、`outcome=UnsupportedArch`，没有进入启动和 HTTP 阶段，未返回 host_port。此分支提前返回，未写入指定 JSON 文件。`boot.json` 是经 JSON 验证后逐字节复制的 `boot.log`，另见 `boot.exit` 和 `boot.source`。

## QEMU 启动过程

服务器的 `qemu-system-mips` 10.2.1 列出了 Malta 和空机型。使用 Malta、24Kc、256 MiB、单核 TCG。`make_elf.py` 生成一个 ELF32 大端单段装载外壳，物理地址 `0x00010000`，虚拟地址和入口 `0x80010000`。脚本逐字节校验外壳中的原始载荷。QEMU 直接引导固件自带内核。每轮只运行一个本任务的进程。

| 目录 | 观察时间 | 条件及观测 |
| --- | ---: | --- |
| `malta24/` | 7 秒 | 原始载荷。进入初始化和中断向量，重复采到 CP0 Cause `0x400`，EPC `0x80fc0bb0`。 |
| `pic/` | 1 秒 | 复核 Malta PIC，记录到 IRQ0 挂起，主 PIC 的 `irr=01 imr=00`。 |
| `masked/` | 7 秒 | 经 QMP 在虚拟板上屏蔽两片 8259 的中断，初始化继续，进入 `0x8072775c` 的 IDLE 计数循环。 |
| `clock24/` | 20 秒 | 使用 `-icount shift=6,align=off,sleep=off -rtc clock=vm`。执行计时中断、越过 IDLE 计数并进入设备延时逻辑。 |
| `clock_uart/` | 20 秒 | 增加 ISA 串口，I/O 基址 `0x2000` 对应固件访问的 `0xb8002000`。收到设备 ID 和 BootROM 错误。载荷仍为原始字节。 |
| `clock_bsp/` | 20 秒 | 仅用临时副本适配硬件计时读取，执行到此前延时的返回点及后续设备初始化。 |
| `clock_long/` | 120 秒 | 同一适配副本。打印启动标识后出现产品信息错误和异常。30 至 120 秒的 7 次采样均在 `0x802698c8`。 |
| `clock_net/` | 50 秒 | 在适配副本上增加隔离的 PCnet 和回环 HTTP 转发，进行三次 GET 验证。 |

## 卡点与证据

原始载荷通过 `0xbfd00010/14` 读取计时值。Malta 将对应物理地址映射在 `bios.1fc` ROM 内，QMP 多次读取为零。指令轨迹显示来宾在反复比较经过时间。详见 `clock_uart/monitor.txt`、`clock_uart/qemu.log` 和 `boot-path.txt`。

`clock_adapter.py` 只在 `_work/clock.elf` 内替换计时读取的 68 字节，用 CP0 Count 和两字低端来宾 RAM 记录观测到的回绕，按近似比例换算。前后指令在 `clock_adapter.log`。该近似时钟用于观察启动进度，不能用于评估实机超时或升级时序。未填造产品信息，也未更改异常处理或网络逻辑。

原始载荷的新增串口输出见 `console.original.log`。120 秒适配实验的完整原始串口见 `console.log`，保留控制字符和原换行。关键行如下。

```text
Unsupport device ID, 0xffffff
bootrom_init failed,rc:-9.
System startup OK
product_info_init error
Exception Type:9-breakpoint exception
TaskID=86f094f0, TaskName=root
System is rebooting, flag=0xf0004
System reboot stub done
```

串口寄存器显示 PC 为 `0x80194810`，Cause 为 `0x24`，a1 为零。原始代码中该处为除数为零时执行的 `break 7`。随后 `0x802698c8` 指令跳向自身，未观察到新的启动周期。设备 ID 全为 1、BootROM 失败及产品信息错误与缺少目标板外设或板级数据相符。现有证据无法确定具体缺失的芯片或数据项，也无法证明这些错误是零除数的唯一原因。更完整的仿真需要匹配实板的设备与存储模型，以及与该板一致的启动参数和产品信息。

## 网络与 HTTP 结果

前七轮未接网卡。最后一轮使用 QEMU 用户态受限网络 `restrict=on` 及 PCnet。QEMU 的 `info network` 显示设备 MAC 为 `52:54:00:12:34:56`。本次手工设置的唯一转发是 `127.0.0.1:36761 → 10.0.2.15:80/TCP`。目标地址取 QEMU 用户态网络的常用来宾地址，未确认固件配置了该 IP，亦未确认支持这块网卡。

- 在 20、30、40 秒时用 `ss` 核对回环监听属于当前 QEMU PID 4070694。三次 curl 均只访问这个端口，方法为 `GET /`，HTTP/1.1，Host 头与小工具一致，禁用代理。三次均退出 28，分别在 3002、3002、3001 毫秒后超时，收到 0 字节。没有 HTTP 状态行或响应体。
- 仅捕获本次虚拟网卡的帧。`clock_net/lab.pcap` 中共 25 帧，21 个 ARP 请求及 4 个 IPv6 路由器通告，未见来宾应答。未能确认可用的来宾网口、IP、监听服务、Web 或升级接口。没有来宾命令行可执行 ss/netstat。宿主转发端口和 curl 连接成功均不能证明来宾端口开放。
- `netstat.txt` 和 `probes.txt` 分别按时间顺序拼接宿主 ss 与 curl 的原始输出，各轮原件在 `clock_net/ss-*.txt`、`clock_net/curl-*.txt`，退出码在 `probes.exit`。网络轮串口 `console.network.log` 与 120 秒轮串口逐字节一致。抓包解码在 `clock_net/frames.txt`，其时间戳受虚拟时钟影响。

## 复现和清理

在客户端执行以下命令。脚本校验输入，在固定目录创建临时工作区并顺序启动虚拟机。新日志写到 `out/replay-时间-PID/`，端口由运行时选择。等待时间是宿主时间，调度差异可能改变采样点与启动进度。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-25/out/commands.sh'
```

`commands.sh` 是整合后的复现脚本。实际命令、寄存器和事件以每轮的 `cmd.txt`、同名 `.run`、`monitor.txt`、`qmp.jsonl` 为准。`qemu.log` 记录 QEMU 的指令块和诊断信息，前 50 毫秒后只保留指令块跟踪。每轮上限 4 MiB，核对 `qemu.log.bytes` 确认本次均未截断。三个默认串口文件为空，实际输出来自新增串口的 `uart2000.log`。没有独立的 Linux dmesg。

`vms.txt` 汇总进程、退出码和日志大小。QEMU 退出码 0 表示控制脚本正常结束了虚拟机。清理记录在 `cleanup.txt`，包括样本复核、工作目录移除、`pgrep -a qemu-system` 结果及转发端口复核。仅记录无关进程的 PID 和程序名，未操作其他任务的虚拟机。
