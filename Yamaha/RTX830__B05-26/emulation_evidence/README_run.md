# B05-26 固件全系统仿真记录

在清华服务器上通过 `ssh -o BatchMode=yes Tsinghua` 执行。以下相对路径均从 `~/lab_runs/B05-26/out/` 起算。远端时间 2026-12-29 01:05 起（UTC+8）。环境、工具版本和散列见 `environment.txt`。

**结论**　Yamaha RTX830 Rev.15.02.33 的双核 OSE 内核及核心任务已启动。主实验的串口打印了设备和版本，内存日志到达 `Core startup complete.` 和 `run_hooks2`。没有看到后续交互登录提示。以太网帧未能送入固件，HTTP 和升级流程兼容性仍未验证。没有提交表单、执行升级或读写物理设备。

## 证据入口

|文件|内容|
|---|---|
|`layout.txt`、`binwalk.txt`、`resources.txt`|样本头、各段大小和散列、file / readelf 原始输出、A32 入口、板级寄存器表、全部解出资源的名字和偏移|
|`boot.log`、`boot.json`、`boot.exit`|指定探测器的原始输出，退出码 1|
|`run.json`、`net/qemu.cmd`、`net-run.log`|手工启动结果、真实 QEMU 参数、各次暂停时的 CPU0 PC。各段等待时间为增量|
|`console.log`、`kernel.log`|最终仿真 16550 串口、内核 RAMLOG 的原始字节，与 `net/` 下同名文件一致。保留开头控制字符及嵌入的 NUL|
|`kernel_readable.txt`、`tasks.tsv`|可检索的日志副本及按启动顺序提取的任务名和 PID|
|`net/monitor.log`、`net/registers.txt`、`net/snapshot.txt`、`net/mtree.txt`、`net/trace.log`|QMP 交互、双核快照、内存、设备映射和 QEMU 译码及错误输出|
|`netstat.txt`、`probes.txt`、`net/packets.txt`|服务器上限定转发端口的 ss 原始输出、两次 curl 的 stderr 顺序拼接及抓包解码|
|`net/ss-*`、`net/curl-*`、`net/labnet.pcap`、`net/network*.txt`|探测命令、退出码、独立未加工 stdout 和 stderr、虚拟网段抓包、网络后端与转发表。两次 curl 的 stdout 均为 0 字节|
|`attempts/`|逐步试验的原始日志。每个目录有当时的 qemu.cmd、pid.txt、driver.log 与 qemu.exit。历史参数中的目录是归档前的位置|

## 解包与首次探测

样本大小 8,531,144 字节，原始 SHA-256 为 `42fe457d60e630741ce0a61e66fd08750799bb6079f15e3f5f00129cb076d5a8`。读取了 `emu_boot_probe.py` 源码，设置用户指定的 PATH、工作区内缓存和临时目录，禁用 Python 字节码写入。7z 只列出首个流并提示 `There are data after the end of archive`。按 binwalk 定位，用 Python zlib 分别验证并解开三个 gzip 流。

|文件偏移|解出字节|用途|
|---|---:|---|
|0x100|86,921,664|主程序 part1.bin。文件头给出加载地址 0x30000 和入口 0x30100|
|0x6f08a0|4,020,334|part2.bin，199 项文本资源，含 CSS、JS、HTML、字典|
|0x7ba090|413,228（含对齐）|未压缩图像区，199 项。原 gap.bin 还包括前面两个对齐字节和尾部加载器头|
|0x81efbc|30,344|part3.bin。其 256 字节头在 0x81eebc，加载地址 0x0f410000，入口 0x0f410100|

通过主程序内的两张资源表逐项检查连续偏移、大小、4 字节对齐及图像签名，恢复 398 个文件。提取名的三位数字前缀用于区分同名条目。包括 `contents_management_maintenance_firm.js` 和帮助脚本。资源清单不能用作已验证的 HTTP 路由列表。

未找到常规 Linux rootfs、ELF 或独立 init。file 将两个裸机程序识别成 `compacted data`，readelf 报 ELF 魔数不正确。A32 小端反汇编、文字地址交叉校验和运行时 Cortex-A9 日志互相印证，见 `bases.txt` 和 `layout.txt`。初次将平铺解包目录 `_work/rootfs` 传给指定工具，实际命令在 `first.sh`。工具返回 `arch=unknown`、`outcome=UnsupportedArch`，未分配 host_port，未发 HTTP。此分支在写 --json 之前退出，故将 stdout 的有效 JSON 逐字节复制为 boot.json。升级包带有自身的 RTOS 和加载器，后续直接运行这些代码。

## 全系统启动

使用远端 qemu-system-arm 10.2.1、TCG、xilinx-zynq-a9、双 Cortex-A9。机器列表中没有匹配的 Armada 385 板型。QEMU 给出 512 MiB 内存以容纳辅助代码，固件自身识别 256 MiB 和 2LAN。以 `-device loader` 将样本原样放入虚拟 RAM 的 0x0f600000，选择外部镜像输入，运行样本自带的加载器。CPU0 经 0x0f410100 到 0x30100，CPU1 等待 0xf1022224 就绪后进入 0x3c040。主实验未替换固件代码或启动其他 Web 服务。

板级辅助代码只适配当前服务器 QEMU 构建。它将 A9 私有寄存器、GIC、16550 和 ChipIdea USB 映射到固件需要的地址，补充简化的时钟、板级 ROM 调用、两块初值 0xff 的易失 Flash、两线串行总线和初值为零的 EEPROM、GMAC 管理寄存器。计时和外设行为不完全等同实机，Flash 的写擦方法不完整，不具备验证持久化升级的条件。串口通过额外 16550 获取，Zynq 原生串口为空。内核日志由 QMP 在暂停时读取 0x04d41e9c 指向的环形缓冲区，按起止游标提取。固件时钟初值和日志中的秒数不代表宿主经过时间。

### 失败与修正

|目录（attempts 下）|现象及处理|
|---|---|
|zynq、main、diag|将程序直接放在 0x30000 导致 Data Abort。恢复头部并使用 0x30100 后，固件调用空的板级入口 0x14300，在 0x24000 发生 Prefetch Abort，日志有 `KERNEL PANIC!` 和 `board reset ...`|
|external、chain、full|原加载器早期在未映射寄存器轮询。补寄存器后解压成功，首次双核交接仍停在 `ose_smp_start_other_cpus`，后续改为等待核释放寄存器|
|romnull、gic、dual|空返回的 ROM 诊断模型揭示 `Failed assertion: g_lowest_prio >= 0xF0`。补 GIC 后，单核出现 `ose_bind_process` 参数错误。直接双核同时启动又产生异常，需独立次核入口|
|smp、realtime、irq、timed、icount|IRQ 27 连续触发，日志停在激活 uart0。一次监控测试中 QEMU 异常退出（-11，驱动端 ConnectionResetError），已保留原文，复跑不使用该监控操作。单独 icount 测试停在 MMU 初始化。最终采用简化计数器和周期中断|
|pulse、release、eeprom|曾出现 `FLROM ER FAIL`、`rtfs api 65` 和 `Illegal PID 0x0d8dfdb4 encountered`。加入空白 Flash 仍复现。观察到配置名 config-1、RTFS PID 槽为零。修正 EEPROM 应答时序后得到 config0 和有效 RTFS 任务号|
|twsi、usb|先遇到 `Process 0x000100b0 returned`，关联 tEhci。映射 USB 控制器后出现串口横幅，CPU0 在 0x41e3c 等待 0xf1072004 的 MDIO 读取完成位|
|mdio|加入独立的 PHY 管理寄存器模型，首次记录 `Core startup complete.`。随后主实验 net 增加隔离的 QEMU 转发和抓包|

每次只运行一个本任务 VM。部分早期中断风暴试验的 trace.log 只保存首 4,000,000 字节，另存末段 trace_tail.log，原总量见 trace.bytes。最终 net 的 trace.log 未触及上限。串口和 RAMLOG 单独保存。QEMU 进程正常退出仅表示监控器完成关闭，启动状态依据固件日志判断。

## 网络、进程与 HTTP

主实验从串口读到 `RTX830 Rev.15.02.33 (Tue Jul 15 12:21:51 2025)` 和 `Memory 256Mbytes, 2LAN`。两个 MAC 是空白设备参数下的仿真值。RAMLOG 中共有 144 条带 PID 的启动记录。关键项目如下。

|固件报告的任务|主实验 PID|能确认的层次|
|---|---|---|
|LAN、IPROUTE、UDP、TCP|0x1002a、0x1002b、0x10054、0x10055|网络相关任务已创建|
|MMI_HTTPD、HTTPD|0x10046、0x10064|HTTP 相关任务已创建|
|DNS、DHCPD、SNMPD|0x1006c、0x1006d、0x1006b|任务名与 PID|
|TFTPD、TELNETD、SSHDMASTER|0x10057、0x10058、0x10076|任务名与 PID|

本次没有取得 OSE 内部套接字表，不能从任务名推断监听端口。服务器上的 ss 确认了属于本任务 QEMU 的回环 TCP 监听。主实验 `127.0.0.1:43113`、干净复跑 `127.0.0.1:32979` 均转到 `192.168.100.1:80`。目标地址取自固件内 Web 示例，未确认实际分配。每次仅在核对监听 PID 后用 curl 访问回环地址的 `GET /`，Host 设为 192.168.100.1，不使用代理、不跟随跳转。

|实验|QEMU PID|串口 / 核心|两次 GET /|抓包|
|---|---:|---|---|---|
|net|2934383|255 字节，启动完成|各 5 秒超时，curl 28，均 0 字节|6 个 ARP 请求，0 应答|
|replay-zA6xrFnx/net|3893715|串口逐字节相同，启动完成|各 5 秒超时，curl 28，均 0 字节|6 个 ARP 请求，0 应答|

两次实验的 QEMU 都使用 `restrict=on`，仅为本机的测试设置了上述转发。QEMU 的用户网络后端接在 Zynq 的 `cadence_gem.0`，固件使用 Armada GMAC。辅助模型仅模拟管理寄存器及 PHY 读写，未实现 Marvell 收发队列、DMA 和到该网络后端的帧传递。抓包显示虚拟网段没有完成 ARP 解析，因此无证据表明请求抵达 HTTPD。无法据此判断固件是否监听 TCP 80、首页是否正确或任何升级接口是否可用。要验证页面，还需能接入 QEMU 网络后端的匹配网卡模型和可确认的 LAN 配置。

## 重放及收尾

从可访问该主机的终端执行以下命令。当前脚本只重放解包、指定探测器和最终的双核网络实验，先前用于定位故障的各个实验无需重复。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-26/out/commands.sh'
```

脚本会新建 `out/replay-XXXXXXXX/`，使用新的回环端口，编译临时板级辅助模块，结束后移除本次创建的 `_work/`。重放需保持同一 QEMU 构建，插件使用其机器模型内部接口。内核日志中的时间、任务交错顺序、端口和 PID 可以变化。已完整运行一次，见 `replay.log` 和 `replay-zA6xrFnx/`。首次实跑的分阶段命令由 `first.sh`、`build_mdio.sh`、`boot_arm.py`、`net/qemu.cmd` 及各个探测的 .cmd 文件保留。

收尾校验见 `verification.txt`、`cleanup.txt`、`sample.after.sha256`。对 pgrep 结果只记录本实验匹配项，服务器上其他任务未处理。所有材料在指定目录内，未保留解包工作树、VM 或转发监听。
