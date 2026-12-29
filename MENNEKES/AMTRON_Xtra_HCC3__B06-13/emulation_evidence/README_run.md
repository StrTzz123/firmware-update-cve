# B06-13 固件全系统仿真

**Web 首页可用，整机外设尚未全部就绪。** 在 Tsinghua 的 Linux 主机 `manakaao` 上，QEMU 实际执行了样本的 Cortex-M 固件。文件系统初始化成功，串口标识为 Mennekes Ladecontroller HC3，固件报告 `HCC3 V1.13`，进入 HOME 模式，DHCP 成功，LAN 监听启动。通过回环端口请求 `GET /`，固件返回 `HTTP/1.1 200 OK`，标题为 MENNEKES AMTRON。

## 推荐先看

- `console.log` 为最终轮硬件串口 UART5 的原始字节，含 CR。方便阅读的换行版见 `console.txt`。后者没有替换原件。
- `final/http-25000.raw` 为 curl 收到的完整响应头和正文，`final/http-25000.log` 为请求、响应头与诊断。每个端口都有 `.cmd`、`.exit`、`.log`、`.raw`。汇总见 `probes.txt`，其中额外增加分隔行。
- `netstat.txt` 是服务器上执行 `ss -H -lntup` 后只保留该次 QEMU PID 的原始行。`usernet.txt` 为 QEMU 的 `info usernet`，两者只说明宿主转发情况。固件没有 Linux shell，无法在客体内运行 ss。客体侧另有 `slots.tsv`、`final/frames.tsv` 和串口交叉验证。
- `runs.json` 给出各轮 PID、退出结果、故障与探测摘要。`response-check.txt` 验证响应大小和哈希。`boot.json` 只反映原 Linux 工具的预检。
- 本次验证只请求了根路径，没有登录、提交配置、上传或刷写升级包。未验证升级全流程、真实充电功能和掉电持久性。

## 启动及访问结果

服务器时间采用日志中的 UTC+08:00。主要记录为 2026-12-29 01:48:49 至 01:49:56，QEMU PID 583325。早期验证见 `rtc/`，独立复跑见下文。所有回环端口均为当次动态分配，进程结束即关闭。

| 运行记录 | 服务器回环端口 | 来宾端口 | 观察结果 |
|---|---:|---:|---|
| rtc | 52725 | 25000/TCP | GET / 返回 200，curl 退出 0 |
| final | 48699 | 25000/TCP | GET / 返回 200，curl 退出 0 |
| final | 49323 | 80/TCP | 来宾对 SYN 返回 RST，curl 6 秒超时，退出 28，响应 0 字节 |
| 独立复跑 | 57183 | 25000/TCP | 第三次冷启动返回相同的 200 首页 |
| 独立复跑 | 52157 | 80/TCP | RST，curl 退出 28 |
| 独立复跑 | 45073 | 10080/TCP | GET / 返回 400 Bad Request，只有 28 字节的响应头。没有长度和正文，curl 等待 6 秒后退出 28 |

独立复跑的原始资料在 [replay-20261229-015016-1377895](replay-20261229-015016-1377895/)，含 [10080 的原始响应](replay-20261229-015016-1377895/final/http-10080.raw)、[curl 诊断](replay-20261229-015016-1377895/final/http-10080.log) 和三条本地端口转发。10080 可以建立 TCP 连接，但没有提供根页面。该端口来自监听记录和固件中的地址引用。只测了 `GET /`，没有请求其他路径。

最终轮串口在 10 秒采样之后、14.53 秒开始探测之前打印 `LAN: Listeners Started.`。该时间为主机经过时间，包含 QMP 短暂停机。来宾 MAC 为 `02:00:8a:ff:99:bb`，静态地址和 DHCP 租约均为 `192.168.0.100`，DHCP 服务器为 `192.168.0.2`。使用隔离的 QEMU user 网络、IPv4、`restrict=on` 和 `127.0.0.1` 绑定，未桥接实体网络。

25000 的原始响应共 152,706 字节，头部 205 字节，HTML 正文 152,501 字节，与 Content-Length 一致。正文 SHA-256 为 `a38d4e055328f6ad31c8fa89f69dcf078ef5eb55da149a9f3b41304a1421bf61`。完整响应与样本偏移 `0x5e2f4` 和 `0x13448d` 的内嵌对象逐字节一致。响应由固件经虚拟以太网发送，主机没有另启 HTTP 服务器。可在 `final/frames.tsv` 中核对 SYN、SYN/ACK、数据包及 FIN。原始帧头保存在 `trace.log` 的 `[mac]` 行，最多记录前 600 帧，每帧最多 54 字节，方向以客体为准。

监听记录通过 QMP 在启动早期、探测前、观察结束时只读采集。按 `boot_notes.txt` 中的初始化循环，从 RAM 地址 `0x20000804` 以 `0x820` 为步长读取 7 项，每项只取前 12 字节，偏移 8 是句柄，偏移 10 是小端端口。解析结果是根据固件代码推断的，原始值见 `final/slots-*.txt`。启动后 25000 有三个非零句柄，10080 和 1900 各有一个。还观察到 IGMP 加入 `239.255.255.250`，与 SSDP 组播一致，未验证 UDP 1900 的应用层响应。表中 502 的句柄为零，没有据此认定它在监听。

**剩余限制。** 最后一次主状态转换是 `SV_START_HMI -> SV_START_CHGC`。到约 67 秒时，串口仍没有后续主状态转换，出现 Task 0x05 的 0x01、0x100 以及 Task 0x02 的 0x02、0x08 错误。没有相应板卡和错误码表，无法唯一归因。主程序、调度器和网络仍在运行，最终 CFSR 为 0。HMI、充电控制部分、WLAN 模块等尚未完整建模。外部存储和 OTP 用空白区近似，启动使用默认配置，仿真结果不代表实体机已就绪。

## 样本与预检

- 文件 `sample.fw` 长度 1,577,472 字节，SHA-256 见 `sample.sha256`。解包命令及返回码见 `commands.sh` 和 `status.tsv`。binwalk 命中 HTML、常量表和零散字符串，自动提取没有生成 Linux 目录。7z 返回 `Can not open the file as archive`，unsquashfs 找不到有效超级块。单一 eCos 字符串命中不能确定操作系统。
- `unpack.py` 在 `_work/extracted` 中保存完整应用副本、向量表和按响应头 Content-Length 切出的 10 份对象（5 对重复对象，含 HTML 和图标）。文件名以序号和偏移生成，未将其当成原始 URL。文件列表、file、readelf 的原始错误、偏移与散列见 `layout.txt`。程序是小端 ARM M-profile Thumb-2 原始映像，带 STM32F4 和 Keil TcpNet 字符串。没有发现 ELF、Linux 根文件系统、独立 Web 守护进程或可供该样本启动的 Linux 内核。
- 在 `~/IotAgentQemu` 按指定 Python 和 `--probe "GET /"` 跑原工具，以实际提取目录作为 `--rootfs` 的最接近输入。退出 1，`arch=unknown`、`outcome=UnsupportedArch`，没有 host_port、HTTP 请求或响应。该分支在处理 --json 前返回，因此从 `boot.log` 原样复制 JSON 到 `boot.json`，不改工具结果。
- 手工启动使用 `qemu-system-arm -M netduinoplus2 -cpu cortex-m4 -accel tcg`。映像链接基址按头部和启动指令推断为 `0x08010000`，复位向量为 `0x0801b2a1`，实际首条指令位于 `0x0801b2a0`。样本自身不含前 64 KiB 引导区，另用偏移 `0x180c00` 的向量表与入口加载的栈顶 `0x2002f780` 构造独立的复位区。应用字节保持原样，两个加载分片拼接后经 cmp 比对。最终 VTOR 指向 `0x08190c00`。没有运行原厂引导程序，不能验证原厂升级启动链。

## 逐轮排障

每轮独立子目录含 `command.txt`、`trace.log`、`qmp.jsonl`、`mtree.txt`、`uart1.log` 至 `uart8.log`、`exit.txt` 等，宿主脚本输出见同名 .log。早期 QEMU 跟踪含 CPU reset、指令块、异常和未实现外设，约 0.08 至 0.10 秒后关闭高频跟踪，串口与自定义网卡记录继续。每轮 stderr 保存上限 4 MiB，总字节数见 `trace-bytes.txt`。固件没有 Linux 内核日志。

| 子目录 | 变化和实测结果 |
|---|---|
| stock | 原板只有 1 MiB Flash、128 KiB 主 SRAM 和独立 CCM。只加载能映射的第一段及复位区。压栈访问 `0x2002f778` 越界，再次异常后出现 `qemu: fatal: Lockup: can't escalate 3 to HardFault (current priority -1)`，进程退出 -6。外层 BrokenPipe 是后果。 |
| memory | 加第二个 1 MiB Flash 区和 64 KiB 主 SRAM。进入时钟初始化后反复在 `0x0801aa86` 附近等 RCC 低速振荡器就绪。 |
| clocks | 补 RCC、PWR、RTC 和 Flash 寄存器。访问外部存储控制器 `0xa0000018` 触发 BusFault。 |
| extmem | 加 FSMC 和 `0x6c000000` 的 2 MiB RAM。出现 SVC 和 SysTick，随后访问 `0x63edfffc` 故障。 |
| blank | 在 `0x60000000` 映射 64 MiB 初值全 FF 的临时存储。下一处缺失地址为 `0x1fff7804`。 |
| otp | 补 `0x1fff7000` 起的 4 KiB 空白区。RTOS 线程活动可见，原板 DMA 和 Ethernet 未实现。 |
| uart | 补 DMA1 Stream 7 到 UART5 的发送路径。看到 `Filesystem initialized`，随后 `Powerfail!` 并进入 `SV_SHUTDOWN`。 |
| adc | DMA2 以每毫秒一组样本模拟 ADC，第四个采样值为 3023，其余为 0，按固件换算约 12 V。模拟 PHY 就绪。通过电源检查，串口报告静态 IP。 |
| lan、long | 增加以太网收发描述符、IRQ 61 和 socketpair，连接 QEMU 内部 hub 与 slirp。DHCP 成功。RTC 停在初始值，20.5 秒及 130.7 秒探测均未启动监听，80 和 25000 均回 RST。 |
| rtc、final | RTC 时间寄存器按 QEMU 虚拟时间递增。固件在 `0x0801b5f6` 一带比较时间差，满足条件后打印监听启动消息。两次冷启动均取得完整首页。 |

自定义网卡经 QEMU socket 后端接入，未注册为板载 NIC，因此日志仍有 `hub 0 with no nics` 警告。实际连通性由 DHCP、客体 TCP 应答和完整 HTTP 内容证明。寄存器模型、供电、PHY、存储和中断仅覆盖本次所需路径。`board.c` 使用该服务器 QEMU 10.2.1 的内部 ABI，只在这台服务器的 x86_64 构建上验证过。

## 复现及清理

从本机通过指定 SSH 别名执行下面的命令。已在服务器上以 `EXTRA_HTTP=1` 从无工作目录的状态完整复跑并校验。脚本在远端设置 PATH，将临时文件和缓存放入任务目录，并在 `out/replay-时间-PID/` 写新日志。每次只运行一个本任务的 QEMU，主轮约 67 秒，探测结束后自动停机。

```sh
ssh -o BatchMode=yes Tsinghua 'EXTRA_HTTP=1 bash ~/lab_runs/B06-13/out/commands.sh'
```

去掉 `EXTRA_HTTP=1` 只探测 80 和 25000。增加 `FULL=1` 按顺序复现各中间模型，包括原板异常和长时间固定 RTC 的对照。默认只重做提取、预检和最终模型。脚本在已有 `_work` 时停止以免误删。所需源码和工具脚本在本目录，`board.so` 每次临时构建。QEMU 的命令行保存在各轮 `command.txt`，涉及 socketpair 的运行需由 `boot_mcu.py` 传入文件描述符，直接复制该命令无法建立链路。模型随排障逐步完善，保留的脚本整合了各轮配置，早期采样时间和诊断字段与原始记录可能略有差异。

`verify.txt` 汇总进程退出、文件一致性和 HTTP 复核。已用 `pgrep -a qemu-system` 比对本任务 PID，输出清单对其他任务仅保留 PID 与程序名。未结束其他作业。所有本任务 VM 均已退出，`_work/` 已删除，样本 SHA-256 前后一致。

