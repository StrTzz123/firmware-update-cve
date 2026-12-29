## 样本与环境

- 通过 `ssh -o BatchMode=yes Tsinghua` 操作服务器 `manakaao`。工作目录为 `~/lab_runs/B04-20`。实验使用 `~/.conda/envs/iotverify/bin/python` 3.11.18 和 `qemu-system-arm` 10.2.1。各次启动时间见 `qt242/runs.tsv`，采用 UTC。服务器本地时间为 UTC+8。
- `sample.fw` 共 7,982,228 字节，SHA-256 为 `2f174977c5420b4f2a7c5792f8976fc273e5f841c5d2155c0824a9b1e45c4835`。7z 提取 ZIP，再用 gzip 展开三份压缩文件。`layout.txt` 含原始清单、展开后大小、散列、file 及 readelf 输出。两份 ROM 逐字节一致。
- QT242 V4.2.3 升级包中的 `IPQAM_QT242.out` 为未剥离符号的 ELF32 小端 ARM 可重定位模块，入口字段为 0。`vxWorks_romCompress.bin` 是 521,032 字节的裸 ROM，readelf 对其报告 `Not an ELF file`。包内没有 Linux 根文件系统、bootloader 镜像、原厂主板 boot.cfg 或完整的板卡持久数据。包内说明书把 VxWorks 与 FTP 文件系统分开升级，子卡需要主板提供文件。
- 先在 `~/IotAgentQemu` 对最接近文件树的 `ftp file` 执行指定助手，原始帮助与输出在 `probe-help.txt`、`boot.log`。返回码为 1，结果为 `UnsupportedArch`，架构字段为 unknown，未分配 host_port、未发送 HTTP。程序该分支只打印 JSON，未执行 --json 写入。`boot.json` 由 `python -m json.tool` 从该次 stdout 转存，保留原始语义。后续 QEMU 结果另存。
- 目录中原有的板级实验、脚本与 _work 已存在。本次在 `qt242/` 独立复跑，从已有 AT91、NOR、QMP 脚本扩展。顶层同名旧文件备份在 `qt242/prior/`。原目录内 native、mapped、timer、nor 等不是本次实验的结果。

## 启动过程与对照

每行所列子目录均在 `qt242/` 下。每次 QEMU 只运行一个来宾。不同阶段使用的模型逐步增加，所有首次产生的错误输出保留在各自目录中。

| 阶段 | 实测与原因 |
|---|---|
| baseline、format | ARM926 单核，原始 ROM 从 0x20000000 起跑。VxWorks 5.5.1、BSP 1.2/0、WDB Ready。64 MiB 空白仿真 NOR 首次出现 `tffsDevCreate failed.` 和 `usrTffsConfig failed.`。来宾执行格式化，模型统计擦除 480 个块。该次 `loaded = 0`。 |
| reboot、inspect | 恢复刚格式化的 NOR，`Attached to DosFs done.`。串口 shell 可执行 ifShow、inetstatShow、devs 和 i。找不到 /tffs0/card.cfg 和 /mHostRoot/boot.cfg，cardBootCfgInit 重试三次后返回。 |
| install、module | 将包中 14 字节 card.cfg 经 QEMU loader 暂存于仿真 RAM，由来宾 write 到 /tffs0。读到 cardId 80 后仍缺 boot.cfg。独立的 module 对照经 RAM 盘手动调用 ldgz 和 CardApp，出现 EEPROM 未初始化提示。正式冷启动不手动调用应用入口。 |
| fixturetest、populate | 按 ROM 中的配置字段与模块的 CardApp 符号编写 163 字节的测试文件 `fixture/boot.cfg`。配置放在来宾 /tffs0，软件能够从 /mHostRoot 读取。经来宾文件 API 写入原始 .out.gz、.rbf.gz、.bin.gz 和 ROM，字节数及目录回读见 populate/usart0.log。此方法模拟已部署的文件系统，未运行 Windows 升级工具，也未执行真实升级。 |
| auto | 启动仅恢复预装的 NOR。原生加载器输出 `load app ok` 和 `loaded = 1`，moduleShow 可见 appFile.out。未模拟配置引脚时出现 `time out, get nstatus up time out.`、`subfunction failed, config failed.`。加载标志本身无法证明各应用服务已可用。 |
| http、emactest、macb | 初版网卡未覆盖片内 SRAM 发送缓冲区，curl 超时。扩展模型后，macb/emac.pcap 可见来宾从 80 返回 RST/ACK，curl 退出 56。该次 FPGA 初始化仍失败。 |
| logic | 加入配置引脚握手，记录完整的主 FPGA 数据流。第一路 DUC 的时钟尚未全部送完即到观测窗口末端，TCP 80 仍复位。随后延长运行时间。 |

## 模型边界与复现

- 未改原始 ROM 和应用代码。使用 QEMU `-M none -cpu arm926 -m 4G -accel tcg,thread=single`，4 GiB 是稀疏的地址映射，不能解读为板卡真实内存。仿真从 ROM 开始，未运行外部引导器。只把 NOR 状态留在 _work 中跨轮恢复，结束时清理。
- `qt242/at91.c` 及其包含文件提供部分中断控制器、定时器、USART0、NOR、MACB DMA 和 FPGA 配置引脚。引脚模型按实际位流长度计数并返回完成状态，三处设备标识寄存器由 QEMU loader 设置。未实现 FPGA 逻辑、射频处理、完整背板和出厂 EEPROM。没有更改授权数据。EEPROM、参数文件及板级外设报错按原文保留。
- 网卡接入 QEMU user 网络，restrict=on，仅转发服务器 127.0.0.1 的一个临时端口。未接入物理网卡。MACB 参考 [Linux 寄存器定义](https://github.com/torvalds/linux/blob/master/drivers/net/ethernet/cadence/macb.h)，适配本机 [QEMU 10.2.1 网络接口](https://github.com/qemu/qemu/blob/v10.2.1/include/net/net.h)。插件依赖该构建导出的内部接口，其他版本需要重新核验。
- 在原服务器执行 `cd ~/lab_runs/B04-20 && bash out/commands.sh` 可从样本重新构建主要阶段。设置 `EXTRA_DIAGNOSTICS=1` 可重放更多对照。各次输出写到新目录 out/replay-*。脚本不覆盖本次原始记录，使用当前最终版模型，不重现已修复的早期驱动缺陷。串口输入按仿真时钟定时，不同负载下耗时可能变化。各阶段的 argv.sh 只记录 QEMU 参数，须配合脚本的环境变量和 QMP continue 才能运行。
- 每轮的 usart0.log 是实际板级串口原文。机器 none 无内建串口，因此子目录内 QEMU 标准 console.log 为空。trace.log 保存 QEMU 翻译日志及 stderr，最多 8 MiB，实际总字节数见 trace.bytes。state.txt、qmp.jsonl 和 board.log 含寄存器、QMP 返回、板级事件与退出状态。guestnet.txt 是对特定 ROM 的来宾内存解读，优先以原生 inetstatShow 为准。

## 证据索引与解释

- `console.log` 原样复制自 `qt242/final/usart0.log`。定位启动顺序可搜索 `Runtime Version`、`Attached to DosFs`、`cardBootCfgInit finished`、`config fpga ok`、`moduleShow` 和 `inetstatShow`。脚本通过模拟 USART0 发送只读的状态命令。较早轮次的安装命令单独保存在相应的 .uart 文件中。
- `netstat.txt`、`interfaces.txt` 是串口中最后一组 inetstatShow 与 ifShow 的原始字节片段。`host-ss.txt` 保存宿主机按该 QEMU PID 过滤的 `ss -H -lntup` 输出。子目录中的 netstat.txt 同样取自宿主机。来宾的服务端口与宿主机临时转发端口分开统计。已建立连接及 TIME_WAIT 不算监听端口。
- `run.json` 汇总最后一轮，`qt242/full/summary.json` 对应第一轮收到 HTTP 响应的配置。两轮均从同一份仿真 NOR 冷启动，预装状态的散列在 `qt242/populate/flash.sha256`。首次成功时，主机从 `127.0.0.1:53607` 转发到来宾 80，`GET /` 得到 HTTP/1.0 302 Redirect。该轮在 123314 个系统 tick 时的快照里 loaded 仍为 0，说明 Web 有响应时，启动任务仍可能尚未执行到设置完成标志的步骤。宿主端口仅在相应实验中存在。
- `qt242/final/curl.sh` 和 `curl-home.sh` 保存 curl 命令。根路径和跳转目标均只访问同一个 127.0.0.1 转发端口，手动指定来宾 Host，不让 curl 自动跟随绝对 URL。原始输出含 -iv 的请求、报头、进度和响应正文。网络帧在 `qt242/final/emac.pcap`，解码摘要在 `packets.txt`。HTTP Date 反映来宾的模拟时间，实验时间以 state.txt 中的 UTC 为准。
- `qt242/path-fix.log` 是早期调整输出路径时 Python 驱动的 NameError，发生在创建 VM 之前，修正后已重跑。`qt242/preflight.txt` 是在临时目录对重放脚本的目录替换、解包、探针、元数据和编译所做的检查。每一轮可核对 `qt242/runs.tsv` 的起止时间、QEMU 退出码和响应。
