# B09-13 固件全系统仿真记录

2026-12-28，Tsinghua 远端 Linux，时间以 run.log 的 UTC 为准。样本是 Barix Streaming Client Update Kit v322。主结果在 `stream-chain/`。

## 结论

**引导程序完成到主固件的交接，主固件取得 DHCP 地址并提供 HTTP。** 在 QEMU i386 的 PC 机型上做了板级适配。实测从升级包的原始复位指令进入 UNIFULL.SPB，随后固件自己转到 stream.rom。该结果可用于初步 Web 兼容性验证。外设、动态状态页、真实升级写入和复位回切尚未完整验证。

- `stream-chain/blocks.txt` 第 75–76 行记录引导程序重定位后进入 00030161，第 1506–1507 行记录 00030211 的 retf 和 000c002a 的 cli。`monitor.txt` 在交接点保存了 CS=c000、EIP=002a，`board.log` 记录所有适配阶段。
- 本轮只在服务器回环地址监听。QEMU PID 2337924 将 **127.0.0.1:43561 → 10.0.2.15:80/TCP** 转发至仿真设备。端口由系统临时分配，退出后即关闭。DHCP 服务器为 10.0.2.2，设备是 UDP 68 客户端。抓包有 Discover、Offer、Request、ACK，8 次来自设备 80 端口的 SYN-ACK 和 8 个 HTTP 200。
- `netstat.txt` 是远端宿主机 `ss -H -lntup` 按本轮 PID 筛出的原始行。裸机固件没有可执行 ss/netstat 的 Linux shell。来宾服务的证据来自 `stream-chain/guest.pcap`、`packets.txt`、`monitor.txt` 和 curl 原文。仅验证了明确配置的 80/TCP，不能推断其他端口是否开放。
- `stream-chain/console.log`（PC COM1）和 `tx-ff84.log`（板载发送端口的字节记录）此轮均为 0 字节，已原样保留。可见的引导串口文字在 `ram-cold/tx-ff84.log`、`ram-released/tx-ff84.log`。无 Linux 内核日志。QEMU 的复位、指令块和网卡原始记录见各轮 `trace.log`。此版本的 QEMU 输出 OBJD-T 字节串，`decode_tb.py` 用 Capstone 16 位模式生成 `blocks.txt`，仅为翻译块视图，不能按行数推算指令执行次数。

## 主轮 HTTP 结果

curl 强制走回环转发，Host 为 10.0.2.15，仅发 GET，不跟随跳转，不执行页面脚本。每项的 `.cmd`、`.stdout`、`.stderr`、`.exit` 在 `stream-chain/`。字节数包括响应头。顶层 `probes.txt` 依次拼接未改写的 stdout，含二进制字节，建议先读 `http.tsv` 和 `verification.json`。

|先后|路径|HTTP|字节|原文与说明|
|---|---|---|---:|---|
|1|/|200|521|curl5.stdout，Barix Streaming Client 首页|
|2|/menu.html|200|1655|curl8.stdout，菜单|
|3|/index.html|200|521|curl9.stdout，与首页一致|
|4|/uifstatus.html|200|407|curl11.stdout，状态页框架|
|5|/uiupdate.html|200|778|curl13.stdout，升级说明、版本表和 update.html 链接|
|6|/basic.css|200|232|curl16.stdout，正文与套件文件逐字节一致|
|7|/|200|521|curl18.stdout，与首个首页逐字节一致|
|8|/uistatus.html|200|3506|curl20.stdout，含 578 个非文本控制字节，尾部缺少 HTML 闭合标签，判为内容异常|

升级说明页显示 Firmware V03.22、Web UI V04.18、Bootloader V99.28、Setup V01.03、Song V10.18、Filesystem V02.08、Updater module V01.01。模块版本字段通过原始映像的相应地址读取，未改写 HTTP 输出。Song 后缀显示 (&)，Filesystem 和 Updater 的日期字段也与包说明中的组件日期有差异。不能单凭版本表认定所有扩展模块都已正常运行。对照轮 `stream-final/` 直接进入 ROM，先请求动态状态页后再取 CSS 和首页时，两份响应的偏移 214 都有异常字节。主轮把动态状态页放最后，保留了两次正常首页。有证据表明长页面的仿真不完整，具体原因未确认。

## 升级模块单独启动

`rupdate-pic/` 用独立复位桩进入 rupdate.rom，临时转发 127.0.0.1:36481 到 10.0.2.15:80。完成 DHCP 后观察到从 10.0.2.15:514 发往 10.0.2.255:514 的 UDP 广播。此为输出日志，不能当作入站监听证据。原始包在 guest.pcap，文本在 udp514.txt。tcpdump 的 syslog 解析显示 (invalid)，其 ASCII 负载可读。

```text
Starting automatic remote update process
Downloading update meta file.
ERROR: Cannot download the update meta file. Aborting the update process.
Returning to main application
Rebooting NOW
```

本次仅有隔离网络，没有设置可用的升级元数据服务。抓包没有取得升级元数据的证据，不能由此确定下载失败的具体网络原因。程序在 1000:0101 关中断，随后在 1000:0102 自循环，未见板级复位完成。两次 GET / 均超时（curl 28、0 字节）。自动升级模块和主固件的升级说明页是两条独立验证路径。未上传 compound.bin，未发起手动更新、持久化刷写或对真实设备的操作。

## 输入与标准探测

- `sample.sha256` 是解包前摘要，`layout.txt` 含 ZIP 列表、文件识别、readelf -h 原文、16 位入口代码和内部布局。`manifest.txt` 核对了 compound.bin 中 6 个 RST1 数据段，除奇数长度时的结尾补零外，均与 update_rescue 及 gold_unit 文件逐字节相符。WEB05 的 77 个 CoB1 资源也与 webuidevkit/streamapp 完全一致。
- 包中没有 Linux rootfs、init 或可单独启动的 Linux Web 守护程序。三个 i386 ELF 属于主机侧打包、转换和串口工具。主固件、升级 ROM 及引导体是非 ELF，readelf 原文为 `Error: Not an ELF file - it has the wrong magic bytes at the start`。16 位实模式指令流、复位向量、ROM 内的 LAN-DSTni 标记和版本记录支持使用 x86 兼容机尝试，不能据此认定普通 PC 等同于实际硬件。
- 按要求从 ~/IotAgentQemu 启动 emu_boot_probe.py。没有根文件系统时以解包后的顶层套件目录作为候选，传入 `--probe "GET /"`。工具退出码为 1，arch=unknown、web_daemon 为空、outcome=UnsupportedArch，未生成 host_port，也未发送 HTTP。该分支在处理 --json 前返回，故 `boot.json` 是 stdout `boot.log` 的原样副本，未用手工启动结果覆盖。工具用法见 help.txt。

## 如何达到启动

1. 直接把 SPB 末尾对到 PC 复位向量时，FF01:0006 指向错误窗口。原样执行串口加载桩时，0300 段在标准 PC 上对应 0x3000，与低内存初始化重叠。包内 linux_mac/main.c 的 write_rst1 以地址右移 8 位表示段，和标准 x86 实模式的右移 4 位不同。该差异也影响 DMA 与 Web 存储访问。
2. `stream/` 和 `rupdate/` 通过各自头中的入口 0x2a 直启，0xff84 原样记录 `FATAL ERROR 12/Setup: Contact tech support` 和 `FATAL ERROR 12/Setup memory: Contact tech support`。简单 GPIO 替代后 `*-io/` 变为 ERROR 01。读配置代码先检查 I/O 应答，再校验设备记录。结合对照结果，故障集中于缺失的板载配置存储器和时钟。
3. `board.py` 在 _work 私有 Unix 套接字上连接本轮 QEMU 调试端。模拟 2 KiB 只读 EEPROM，前 8 字节为自选本地 MAC 02:54:00:09:0d:01 和设备记录校验，偏移 8 放入原始 1,300 字节 config.bin，其余填零。在单字节接收处提供数据。将固件自己的计时 ISR 映射到 PC IRQ0，用 PIT 和 PIC 驱动。未改写样本、指令或 HTTP 响应。该适配依赖本样本的特定指令地址，不通用于其他版本。
4. 冷启动保留原始复位指令，SPB 前填 2 KiB，执行体从 +0x100 映射到 0x80000。重定位目标从 0300 段换算到 PC 的 3000 段，保留返回 IP 0161。按 RST1 和 UNIFULL.SPB 组装 4 MiB 临时 Flash 窗口，空隙填 FF。为主程序提供 C000:0000 别名，为 WEB05 提供 0x40000 资源窗口，按访问翻译目录、数据及版本字段指针。引导程序和应用识别到的容量由适配器设为窗口大小。通过寄存器和 RAM 中的指针修正段单位、外设地址与中断映射。
5. `ram-cold/` 串口输出 `FACTORY key pressed!`、`Bootloader V99.28`、`Release reset button now!`。设置模拟复位按键为松开后，`ram-released/` 输出 `No fw image!`，随后 `Wait for IP`。补充 Flash 窗口后 `ram-alias/` 成功交接，但只有引导程序适配，应用仍报 ERROR 01。最终 `stream-chain/` 让同一个 VM 内的引导程序和主固件连续使用 EEPROM 与计时器适配。
6. 网络使用 QEMU pc,hpet=off、486,-apic、TCG 单线程、16 MiB、PCnet。将网卡 I/O 移到 0x9800，提供与固件收发描述符相符的 PCnet 初始化块，调整接收 DMA 段，IRQ4 对应 INT 0Ch。user 网络 restrict=on、IPv6 关闭，仅向 127.0.0.1 动态转发一个端口。早期 `rupdate-net/` 记录了不兼容的 HMP /l 格式错误，后续使用 /w 和 /h。`*-lan/` 只看到虚拟网关 ARP，`*-dma/` 能收发 DHCP 初始包但计时中断不工作，`stream-pic/` 连通后有两次 HTTP 404。映射 WEB05 后才有 200。运行记录见 run.log、runs.json 及各目录 qemu.cmd、qmp.jsonl、monitor.txt、board.log。
7. 中间调试时一次变量冲突使 curl 两次连接到 127.0.0.1:64，均在建立连接时被拒绝，未发送 HTTP。已停止该轮，记录见 `rupdate-aborted/` 和 run.log 的 KeyboardInterrupt。后续分离变量，核对端口与 QEMU usernet 的实际分配。该轮不计为设备探测，也不重放。

## 复现与清理

只从本机执行下面的 SSH 命令，所有仿真都在远端。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-13/out/commands.sh'
```

默认先运行指定探测器，再串行重放 stream-chain 和 rupdate-pic。追加参数 `web` 只重放主系统，`history` 还重放各诊断对照。脚本使用服务器原有 PATH 和工具，核对原样本摘要，在 out/replay-时间戳-PID 下写新结果，不覆盖本次记录。主目录的 qemu_run.py、board.py、network.py、manifest.py、decode_tb.py、collect.py、env.sh、check_qemu.sh 与 commands.sh 需一起保留。qemu.cmd 仅为单次底层命令，板级适配和探测由脚本负责，不宜单独运行。

一次仅运行本任务的一个 VM，无宿主磁盘、桥接或外网依赖。通过 QMP 退出并等待子进程，异常时仅终止本轮创建的 PID。pgrep.txt 按任务名及路径核对，其他任务只计数。启动脚本使用独占锁并拒绝复用已有 _work，退出时删除本次创建的 _work。SSH 仅用于连接 Tsinghua，环境变量禁止 Python 写入外部字节码缓存。

## 重放核验

首次从空 _work 重放的记录为 `replay-20261228T194540Z-3045484/`。主固件用 127.0.0.1:36351，升级模块用 127.0.0.1:38921。8 份 HTTP 原文均与主轮逐字节一致，包括状态页的异常。此轮结束时脚本仍在解包目录内，清理后使用相对路径校验，出现 `sha256sum: sample.fw: No such file or directory`。在样本所在目录复核成功，见该轮的 hash-after-recheck.txt。已将布局采集放到子 shell，清理前显式回到样本目录。

各轮时间以 run.log 的 UTC 为索引，pcap 记录的是虚拟网络包时间。顶层 boot.log/boot.json 与手工 QEMU 的 runs.json 分开，后者包含各轮 QEMU 退出码、转发端口、串口和 HTTP 结果。退出码 0 仅表示 QEMU 正常退出，应用可用性依据真实网络响应判定。

修正后再次完整执行默认命令，`replay-20261228T194718Z-3999235/` 中的两台虚拟机依次退出，脚本退出码 0。主固件端口 41627，升级模块端口 40695，均只在该轮使用。第二次重放仍有 8 次 200，原始响应逐一相同，升级模块重复报告元数据下载失败。对比明细见 `replay-check.txt`，可执行 `python -B out/verify_replays.py` 再核验。

完成后已确认 _work 不存在，本任务的 QEMU 进程数为 0，样本 SHA-256 仍为 `ce42f1eae05355104f98164549d7af2b63a475d6b5c22fcf7eeead9999ea5592`。
