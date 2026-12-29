# B10-25 固件全系统仿真记录

**结论为部分启动。** 清华服务器通过 QEMU 执行了原始 Boot ROM 和解压后的 VxWorks 主镜像。冷启动停在引导文件查找，直接加载能运行到交换芯片及 OLT 初始化，随后根任务挂起。未确认客体监听端口、可用的 HTTP 接口或升级流程。未执行登录、上传或升级操作。

第一轮从服务器时间 2026-12-29 05:04:27 +08:00 开始。所有相对路径以服务器的 `~/lab_runs/B10-25/` 为基准，下面的日志链接以本 README 所在的 `out/` 为基准。已保留 [完整串口](console.log)、[QEMU 监视器](full/monitor.log)、[QEMU 翻译块与设备日志](full/trace.log)、[ss 原始行](netstat.txt)、[curl 原始诊断](probes.txt) 和 [响应字节](response.raw)。

## 解包和架构

- 输入文件 `sample.fw` 共 5,818,827 字节。原始 SHA-256 为 `ee38ce80ad30e1c5e995982c5464d4d36d557ea75938b6843fcaf95b960e4ef8`。
- [文件清单、散列及架构证据](layout.txt) 保留了 file、readelf、镜像头、入口指令和工具版本。file 显示 data，readelf 报 `Not an ELF file - it has the wrong magic bytes at the start`。大端 MIPS32 判断来自镜像标记 `BCM56218 (MIPS32)`、大端头字段、入口反汇编及 QEMU 实际执行。镜像还带有 IEP3314、P3314、EPON OLT、VxWorks 5.5.1 标记。
- [原始 binwalk](binwalk.txt) 首先识别的是 2015 年引导段。[解压后复查](binwalk-system.txt) 识别出主镜像的 VxWorks 5.5.1、2019-05-21 编译时间和 WIND 2.6 标记。binwalk 的其他签名只是命中结果。没有检出可挂载的 Linux rootfs、独立 init 或用户态 Web 守护进程。bootstrap 中单处 ELF 魔数后面是无效 class 和文本。
- [解包脚本](unpack.py) 按 BDCO v3 头拆出 SYS 压缩数据 `[0x2040,0x50c9c3)`、8 字节前缀和 512 KiB ROM。ROM 中 `[0x510dfc,0x5674d5)` 的 zlib 数据还原为 1,019,264 字节的引导程序。对 SYS 分块，仅在 Unicorn 隔离地址空间调用该引导程序的块解码器，为其提供临时分配与释放内存的实现。这两处适配只用于离线解压。QEMU 运行的原始 ROM 和解出后的 SYS 均未打补丁。
- [整包校验记录](unpack.log) 中头部校验字段清零后，头和压缩 SYS 的 CRC 结果为 `0xce0d7aec`，与头部一致。该校验不覆盖后附 ROM。全部 [510 个分块](blocks.tsv) 的 CRC 低 16 位及解压长度通过检查。SYS 共 16,683,232 字节，SHA-256 为 `1b9a7356c72bc61c295cb6642c40b5b3236b3f6465962a0aa1f076f8deee0e23`。

## 指定探测脚本

先读源码及 [--help](help.txt)，按要求设置 PATH 并切换到 `~/IotAgentQemu` 运行。因未解出 Linux 目录树，传入存放解包组件的目录，未构造虚假 Linux 文件。

```bash
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-25/emu_boot_probe.py \
  --rootfs ~/lab_runs/B10-25/_work/unpacked --probe "GET /" \
  --json ~/lab_runs/B10-25/out/boot.json > ~/lab_runs/B10-25/out/boot.log 2>&1
```

[原始输出](boot.log) 的 `arch=unknown`、`supported_by_substrate=false`、`outcome=UnsupportedArch` 对应退出码 1。脚本此分支在创建 VM、分配 host_port 和发送 HTTP 前退出，只向标准输出打印 JSON。校验 JSON 可解析后逐字节复制到 [boot.json](boot.json)，没有添加字段。下文的端口另由手工 QEMU 运行分配。

## QEMU 两条启动路径

服务器上安装的 qemu-system-mips 10.2.1 提供 malta 和 none。选用 Malta、24Kf、TCG、单核，最终使用 128 MiB 内存。此样本自带 RTOS，未混入其他 Linux 内核或 initramfs。每轮只启动一个本任务的 VM，QMP 使用标准输入输出。目录名 full 表示最终配置，不能作为启动成功的依据。

| 运行目录 | 观察及结论 |
| --- | --- |
| rom、system、bootstrap | 分别从复位向量、SYS 入口、解出的引导程序入口启动。原生 Malta 没有串口字节，反复出现 Cause 0x400。直接进入 bootstrap 缺少复位上下文，早期异常后回到 ROM。 |
| none | 空板尝试在 CP0 指令处中断。QEMU 进程返回 -11，见 [最后翻译块](none/trace.log) 和 [进程记录](none/monitor.log)。启动器后续报告 `BrokenPipeError: [Errno 32] Broken pipe`。没有将此主机进程错误当作客体异常。 |
| system_pic | 通过 QMP 屏蔽 Malta 的两个 8259 中断输入后，固件轮询 0xb8000305，原板卡串口基址不匹配。早期 monitor 中 `unknown register` 来自 HMP 不接受 $pc 表达式，后续改为从寄存器输出读取数值地址。 |
| rom_uart、system_uart | 将串口映射到物理 0x18000300、0x18000400，ROM 映射到 0x1c000000。串口恢复。SYS 报 `Flash data type test FAIL!`、`%Error: Unknown intel flash device id 0x0`，随后在 0x8001087c 触发异常 0x9。 |
| system_nor、nor16、nor2200 | 第一轮插件选项未生效，实际仍为 ROM 映射。修正后仅有器件 ID 应答仍无法识别容量。 |
| cfi、rom_cfi | 增加 x16 NOR CFI 查询及有限读写后，容量读数为 0x01000000。SYS 出现 EPROM、olt.blob 错误及 0x80072b9c 异常。冷启动出现 S-channel 错误并找不到引导文件。 |
| chip、cmic、schan | 一次性写入的芯片 ID 没能保留。改为独立 CMIC 寄存器窗口，监视器及日志确认读到芯片 ID。只实现寄存器时出现 `soc_schan_op: operation timed out`。增加 S-channel 读写回送后推进到 HAL 初始化。 |
| [rom_sys](rom_sys/console.log) | 最终冷启动 30 秒，从 0xbfc00000 复位。显示 System Bootstrap 0.4.0，SDRAM、Flash、RTC 快测均显示 PASS。引导程序将模拟介质视为未初始化，随后报 `Error: Cannot find a boot image file.`。 |
| [full](full/console.log) | 最终主镜像试验 35 秒，直接加载至物理 0x8000，入口 0x80008000。在 4、8、30、35 秒采样均停在 0x802ca318 的自跳转。 |

引导试验将原始 BDCO 头和压缩 SYS 放在内存 NOR 的 +0x80000 处。这是布局假设，样本没有提供已建好的设备 Flash 文件系统元数据。最终直接加载运行的 [monitor.log](full/monitor.log) 显示该位置从 0x4244434f 变为 0x00000001。所有 Flash 写入只落在当前 VM 的易失模型中，原文件保持不变。

[板级适配代码](board.c) 使用该服务器 QEMU 构建导出的内部接口，结合 [NOR](nor.h)、[CMIC](chip.h)、[S-channel](schan.h) 实现有限的设备行为。芯片 ID 0xb218、修订号 1 参照样本内 BCM56218_A0 表项。这里没有实现完整的交换芯片、PHY、DMA、EPON 子系统或真实的升级存储语义。快测通过不能证明这些硬件可用。

## 最终故障与 HTTP 证据

串口中的关键原文按出现顺序摘录如下，完整寄存器和换行字节见 [console.log](console.log)。

```text
unit 0 : ING_HW_RESET timeout
unit 0 : EGR_HW_RESET timeout
system_init: BCM driver layer init failed: Operation timed out
System startup OK
load_eprom_file fail!
%OLT-INI: File olt.blob open error
HAL: Set imst port protect failed(unit = 0)!
bcm_ds_datapath_create failed 0 0 -3
hal_bcmBlockInfoInit failed
```

```text
pc
801c5038
System Exception 0x2
Offset a7ffe000  Num 1
Task root suspend
```

`System startup OK` 只标志中间阶段。最后的异常 PC 对应 [trace.log](full/trace.log) 中的 `lw v0,824(at)`，串口中 at 为 0x001b0000。监视器读到相应全局指针值为零，和读取未映射地址 0x001b0338 时发生的 MIPS 取数异常吻合。随后的停留点 0x802ca318 是异常处理后的循环。现有证据支持板级初始化不完整，无法单独断言某一项缺失是唯一原因。样本内找到了 olt.blob 的文件名引用，未解出可独立使用的该文件或原机 EPROM 数据。

仅最终直接加载试验开启受限用户态网络。采用 PCnet，并沿用探测脚本的默认主机地址作为客体目标假设。没有确认固件实际 IP 或 PCnet 驱动是否可用。

| 观测位置 | 结果 |
| --- | --- |
| 服务器 ss | [原始记录](full/ss.raw) 显示 PID 317857 的 QEMU 监听 127.0.0.1:45251，仅绑定回环。 |
| QEMU 用户态网络 | 转发目标为 192.168.0.1:80。请求后 `info usernet` 显示 `TCP[SYN_SENT]`，客体侧连接没有建立。 |
| curl | [实际命令](full/curl.command) 只请求 GET /。本地 TCP 连接建立后，[stderr](full/curl.stderr) 报 `curl: (28) Operation timed out after 4002 milliseconds with 0 bytes received`。[stdout](full/curl.stdout) 为 0 字节，无 HTTP 状态行。 |
| 客体 | 没有获得可运行 netstat 或 ss 的客体控制台，未确认任何客体服务、端口或 Web 接口。主镜像的 HTML 和 /index.asp 字符串仅为静态证据。 |

## 复现与清理

客户端使用下面的命令。第一条只核验已有记录，第二条会在同一服务器目录内新建独立的 replay 子目录，并顺序复跑解包、指定探测、冷启动和直接加载。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-25/out/commands.sh --verify'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-25/out/commands.sh'
```

[commands.sh](commands.sh) 保留原始结果，对已有 _work 目录会停止以防误删。[boot_vm.py](boot_vm.py) 负责参数、QMP、限时、串口、监听检查、curl 及进程回收。各轮 command.txt 是实际 QEMU 参数，单独执行该行会停在 -S，需要启动器发送 QMP 命令。早期探索的模型和采样点随排查逐步调整，脚本保留最终版本。trace.log 是 QEMU stderr，包含已翻译的指令块及有限设备日志，不能当成每条指令的执行次数。trace.size 记录实际与保存字节数。退出码 0 表示 QEMU 已受控退出。

使用上述第二条命令完成了一次[独立复跑](replay-Ki3wdAV4/)。解包散列一致，冷启动同样找不到引导文件，两次直接加载的串口记录逐字节相同。复跑使用 127.0.0.1:45231，客体侧同样为 SYN_SENT，[curl](replay-Ki3wdAV4/probes.txt) 返回 28，接收 0 字节。两个回环端口都已释放。

[核验结果](verify.txt) 和 [复跑记录](replay.log) 显示样本哈希未变，_work 已删除，本任务的 QEMU 全部回收。用 pgrep -a qemu-system 确认，仅记录其他任务 PID 和程序名以避免混入其他实验的命令参数，见 [结束快照](qemu.after)。[端口复查](ss.after) 文件为空，表示两个端口均无监听。没有停止其他任务的 VM。

要继续验证 Web 或升级流程，最有用的补充材料是同型号的完整 Flash 文件系统、匹配的 EPROM 与 olt.blob，以及能覆盖交换芯片复位、中断和数据通路的板级模型。现有证据不能判断实机 Web 或升级功能是否正常。
