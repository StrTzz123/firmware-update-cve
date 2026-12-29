# B10-03 固件 QEMU 运行记录

2026-12-28 20:12–20:27 UTC，在 Tsinghua 远程 Linux 服务器的 `~/lab_runs/B10-03/` 内执行。记录中的相对路径以 `out/` 为起点。

**部分启动，未达到 Web 或升级兼容性测试条件。** 原始 ROM 复位流程停在 TLB 初始化。手动加载原固件中的 VxWorks 内核并适配虚拟机的物理地址后，已进入根任务 `tRootTask`，启用了内存管理和定时器中断。根任务随后出现致命数据存储异常，未观察到可用的来宾网络、监听端口或 HTTP 响应。未执行升级。

## 先看这些证据

|问题|文件|观察|
|---|---|---|
|工具为何没发出请求|[boot.log](boot.log) · [boot.json](boot.json) · [boot.exit](boot.exit)|退出 1，`UnsupportedArch`，无 `host_port` 和 `probes`|
|实际执行到了哪里|[kernel.log](kernel.log) · [edr.txt](edr.txt) · [运行轨迹](ppc/observe-lan/trace.log)|来宾异常缓冲区及其错误记录，包含任务名、指令、寄存器与栈|
|有无串口输出|[console.log](console.log) · [serial1.log](serial1.log)|两路均为 0 字节，保持原样。内存日志单独存放|
|有无 Web 服务|[netstat.txt](netstat.txt) · [probes.txt](probes.txt) · [抓包解码](ppc/observe-lan/frames.txt)|只确认 QEMU 进程监听，curl 退出 28，响应 0 字节|
|全部尝试及清理|[runs.tsv](ppc/runs.tsv) · [cleanup.txt](cleanup.txt) · [verification.txt](verification.txt)|26 次串行尝试，含一次板型参数拒绝。全部子进程均已回收|

## 解包与架构

- 原始文件 91,731,142 字节，SHA-256 为 `1c25b33d4e59dfd82cfde2378a2a53018ddc81504277776dfee0ecbc83e33811`。运行前后校验一致。
- 7z 解出 `D136CP_XC_350221_171006.bin` 与 `MN_ReleaseNote_35_02_21.pdf`。BIN 带 PJL 外层。依据大端 DOWNLOAD DATA 表切出 10 个组件，重建主控 Flash，按压缩流校验结束位置。主镜像起于 BIN 的 `0x673b04`，展开 54,459,652 字节。小镜像压缩流位于 `0x41d`，展开 3,101,088 字节。另列出 46 个大于 4 KiB 的资源流及两份可重定位目标文件。
- [layout.txt](layout.txt) 保存归档、组件、文件清单、散列、`file`、`readelf -h` 和架构依据。主控为 32 位大端 PowerPC，镜像内有 `PPC440`、`WIND version 2.9` 和 `VxWorks 6.3`。主镜像本身是裸二进制，readelf 对它报错的原文也已保存。
- 主镜像 `0x23bf3a8` 有 RFS1。提取 `librtp.so.0`、`libc.so.1` 和 `Ant.vxe`，其中 Ant.vxe 是 ELF32 MSB PowerPC 可执行文件，入口 `0x018002a0`。该入口属于应用。内核加载基址采用 `0x00010000`，后续来宾错误记录也给出了该内核起点。没有找到可直接交给 Linux init 的根文件系统。

## 首次探测

进入 `~/IotAgentQemu` 后执行了以下命令。工具由 iotverify 环境的 Python 运行，禁写字节码，临时目录位于本次工作目录。

```sh
~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-03/emu_boot_probe.py \
  --rootfs ~/lab_runs/B10-03/_work/ppc/romfs --probe "GET /" \
  --json ~/lab_runs/B10-03/out/boot.json > ~/lab_runs/B10-03/out/boot.log 2>&1
```

程序返回 `arch=unknown`、`supported_by_substrate=false`、`web_daemon=""`。此分支在写入 --json、创建虚拟机和执行 HTTP 请求前返回。为便于读取，用本次 boot.log 的 JSON 输出重新序列化生成 boot.json，已核对两者数据相同。原有同名记录已备份到 `ppc/prior/`。手动观测结果见 [manual.json](manual.json)。

## 全系统启动尝试

使用远端 QEMU 10.2.1 的 `qemu-system-ppc`、TCG、单核、双串口和管道 QMP。没有引入其他设备的 Linux 内核或 initramfs。每次的完整参数见 `ppc/<名称>/cmd.txt`，各组依次运行。

|组别|配置与结果|
|---|---|
|cold|Sam460ex 加 -bios 得到 694 字节串口，显示 Sam460 U-Boot。轨迹复位字为 `4bfff004`，与系统自带 U-Boot 一致。样本 ROM 尾字为 `4bfff804`。这一路输出只作对照。|
|flash、override|把 512 KiB ROM 镜像到 1 MiB pflash，另试工作目录中的 QEMU 固件覆盖。确认执行 `0xfffffffc → 0xfffff800`。原文 `Raise exception at fffff9bc => DTLB (13) error=00`，DEAR 为 `fff7fa34`。|
|rommap、bamboo、bamboo1|预设映射进入 ROM 后出现 `DCR write error 997 3e5`。Bamboo 拒绝 2 GiB，改 1 GiB 后出现 `DCR write error 210 0d2` 和 `Raise exception at 00010030 => PROGRAM (6) error=21`。|
|basic、tables、ram、mini、miniram|通过独立 ELF 引导程序将原始主镜像或小镜像从暂存区复制到 0x10000，避开 QEMU 在 24 MiB 放置的设备树。基础配置第一次在 `0x102d0` 发生 DTLB 异常。根据 ROM 表设置高地址映射后，时钟识别走入未知值分支。|
|clock、miniclock、dram、minidram、dram1g|用 RAM 近似板级寄存器，模拟时钟选择值 0x0c。内核读出 800 MHz。初次容量参数写法经 QMP 读回为零，随后出现零地址取指。|
|mem512、min512|修正容量字段字节序，读回 512 MiB。启用地址转换后，两镜像分别在 `0x80170486C`、`0x80014AFAC` 发起 QEMU 无法响应的物理读取。开机前对 `0x4ffff…` 的几次读取来自监视器检查。|
|remap、board、miniboard|先调整 RAM 映射，进而调整板级物理地址表。主镜像进入根任务，小镜像也出现 DSI。|
|observe、observe-lan|分别观察 75 秒和 36 秒。后者额外映射 PCI 配置窗口，挂接隔离网卡及本机转发。均捕获根任务致命异常。|
|cpu440、ram1g、observe-step|分别用 440EPX、1 GiB 来宾内存参数，以及 440EP 加每个翻译块一条指令做对照。主镜像的首条 DSI 地址均为 `0x018a69b4`。|

**适配边界。** [build.py](ppc/build.py) 生成独立引导代码。Sam460ex 虚拟机分配 2 GiB，典型实验给固件报告 512 MiB。物理地址字段的临时调整发生在来宾内存内，保留原始指令、映射长度和属性。不同组使用的字段见 [mapping.txt](ppc/mapping.txt)。用 RAM 代替的寄存器只保存读写值，无法复现专用控制器的时序、中断和状态机。时钟、内存和 PCI 设置是仿真假设，未验证与实机逐项对应。没有改动 sample.fw。

## 最远进度和失败原因

联网组的 [异常缓冲区原文](ppc/observe-lan/exceptions-36s.log) 来自来宾物理地址 `0x4300`，共 81 条。首条如下，原文件保留控制字符。

```text
data storage
Exception current instruction address: 0x018a69b4
Machine Status Register: 0x0002a230
Data Exception Address Register: 0x1fff10b8
Condition Register: 0x22000484
Task: 0x1fcefd30 "tRootTask"
```

后续 80 条的指令地址为 `0x019396c8`，数据地址为 `0x1fff11d0`。这两个故障点均为写指令。来宾内存中邻近区域有 `edrErrorLog`，从 `0x1fff1314` 提取的 [原始记录](ppc/observe-lan/edr-36s.bin) 包含 `excArchLib.c`、`tRootTask` 和 `fatal kernel task-level exception!`。[文本副本](edr.txt) 只将字段间的 NUL 换成换行。可确认错误记录过程中连续发生数据存储异常，现有证据不足以区分页表状态、板级内存布局或其他设备依赖造成的最初异常。

QMP 在后续多次采样中显示 PC 停留在 `0x01996610` 附近的等待循环，仍可见 DECR 定时器中断。长时组第 8 秒和第 75 秒的异常缓冲区与错误记录分别相同，见 [内存记录索引](ppc/observe/memory-index.txt)。未取得可用 shell、Web 服务或升级界面。

## HTTP 和网络边界

- 仅 `observe-lan` 使用 `e1000-82544gc`，网卡 MAC 为 `52:54:00:10:03:01`。QEMU user 网络设置 `restrict=on,ipv6=off`。其余组使用 `-nic none`。
- 宿主 `ss` 确认 PID 3455311 在 `127.0.0.1:36613` 监听。QMP 显示转发目标 `10.0.2.15:80`，这个地址是本次测试配置。没有证据表明来宾已获得该地址或绑定了端口。没有来宾侧 ss/netstat 可用。
- 已用 curl 禁用代理，对唯一的本机转发端口发出 `GET /`。原文为 `curl: (28) Operation timed out after 6002 milliseconds with 0 bytes received`。无状态行、响应头或正文。[http.raw](http.raw) 为 0 字节，[curl.stderr](curl.stderr) 保留详细过程。[抓包](ppc/observe-lan/frames.pcap) 只出现 3 次转发侧针对 10.0.2.15 的 ARP 请求，没有应答。不能据此判断实机缺少 Web 功能。

## 复现与清理

在远端运行 `cd ~/lab_runs/B10-03 && bash out/commands.sh`。脚本将复现实验写入独立的 `out/replays/ppc.*/out/`，路径和临时源端口随运行变化。依赖同目录下的 `ppc/` 脚本。执行过全部实验，脚本整理后又单独验证了解包、探测、引导代码生成和映射表一致性，见 [preflight.log](ppc/preflight.log)。仅核验这份已保存的结果可在项目目录运行 `~/.conda/envs/iotverify/bin/python -B out/ppc/check.py --clean`。

- 各次的 `monitor.txt` 和 `qmp.jsonl` 记录寄存器、TLB、内存布局和进程控制。`trace.log` 是 QEMU 调试输出，最多保留开头 2 MiB，超出时另留末尾最多 8 KiB。噪声过大时通过 QMP 停止调试输出，时间点见 monitor.txt 中的 `log none`。统计仅覆盖已记录部分。串口、curl、异常缓冲区独立保存。
- QEMU 的退出码表示宿主进程退出状态，多数组在观察结束时由 QMP 主动退出。原有 `01-main` 至 `15-sam-copy`、`initial/` 和其他历史材料已保留，未计入本次 26 组。
- 已删除 `_work/`，包括临时镜像、引导包装与内存快照。清理时 `pgrep -a qemu-system` 显示本项目 0 个，其余 3 个属于其他任务，未操作。转发端口已释放。
