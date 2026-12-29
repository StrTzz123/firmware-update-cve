# B12-22 固件全系统仿真记录

**结论为部分启动。** 原始主镜像在 QEMU Malta 上遇到板级地址映射异常。对临时副本做外设适配后，VxWorks 进入任务调度，挂接网络接口，并加载了备用界面资源。随后 EPT 初始化失败，callClientMain 退出，硬件命令仍在超时。未取得 HTTP 响应，尚不能开展在线 Web 界面或升级流程测试。未发送升级请求。

运行地点为通过 `ssh -o BatchMode=yes Tsinghua` 连接的 Linux 服务器，工作目录为 `~/lab_runs/B12-22`。记录时间取服务器时钟，2026-12-28 17:46 至 18:02，UTC+08:00。来宾日志中的时间为来宾自己的计时。环境见 [environment.txt](environment.txt)。

## 先看这些证据

| 文件 | 内容 |
| --- | --- |
| [layout.txt](layout.txt) · [binwalk.txt](binwalk.txt) | 原始扫描、分区边界、文件清单、架构和入口依据 |
| [boot.log](boot.log) · [boot.json](boot.json) · [boot.rc](boot.rc) | 指定工具的结果及退出码，和下述手工仿真分开记录 |
| [guest-tty.log](guest-tty.log) · [extended/guest-5.txt](extended/guest-5.txt) | 最后一次来宾 TTY 发送队列原始字节、取样元数据和资源匹配结果 |
| [console.log](console.log) · [extended/qemu.log](extended/qemu.log) · [extended/registers.txt](extended/registers.txt) | Malta 串口文件为空，另存 QEMU 指令及设备诊断和寄存器 |
| [netstat.txt](netstat.txt) · [ss-http.txt](ss-http.txt) · [usernet.txt](usernet.txt) | 宿主 ss 和 QEMU 转发映射 |
| [probes.txt](probes.txt) · [response.raw](response.raw) · [curl.rc](curl.rc) | curl 详细输出、原始响应和退出码，空响应文件保留 |
| [vm-runs.tsv](vm-runs.tsv) · [commands.sh](commands.sh) | 19 次顺序启动尝试的时间、PID 和退出码，以及主要实验的复现脚本 |

## 解包与原始探针

样本为 3,859,662 字节，SHA-256 为 `c2497b44cd269e9f44ec5dc514e49866355354cac0136e84f45c7325195b0dc1`。设备文本标为 Asterisk A25。容器标识含 PHON01MIMG。按标准 LZMA 文件直接解压得到 `Corrupt input data`。[unpack.py](unpack.py) 按大端长度界定分段，解析 RFS1 目录和 92 字节封装头，取出 5 字节 LZMA 属性后按原始流解码。没有把扫描器给出的零散 x86 特征当作主程序。

| 容器内数据范围，左闭右开 | 解包结果 |
| --- | --- |
| 0x66–0xdb186 | RFS_HTML，177 个文件，另展开 61 份压缩资源。此卷为探针的 _work/rootfs |
| 0xdb1ab–0x1784db | RFS_FONT，1 个字体文件 |
| 0x178537–0x3ac013 | image.z 数据，解出 8,745,712 字节。头中未声明解压尺寸，按压缩段长度截取 |
| 0x3ac073–0x3ae4ce | backup.mmiset 数据，解出 10,960 字节的备用 RFS1，共 12 个文件 |

主程序为大端 MIPS32 的 VxWorks 5.5.1 裸镜像，有 bcm91190_bsp 和 vxworks-mips32sfgnube 标记。`file` 返回 data，`readelf -h` 返回 `Not an ELF file - it has the wrong magic bytes at the start`。入口栈顶 0x80003fe0、绝对调用落点和实际执行轨迹均支持在物理 0x4000 加载，从 0x80004000 执行。这里没有独立的 Linux init 或 HTTP ELF 程序。手工启动直接执行固件自带的 RTOS，未混入 Linux 内核或替代 Web 服务。

在 ~/IotAgentQemu 中先按要求运行 emu_boot_probe.py，参数为 `--rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json"`。返回 `UnsupportedArch`，退出码 1，arch 和 libc 为 unknown，web_daemon 为空。该分支先于写 JSON 及建 VM 返回，未分配 host_port，也未发请求。校验 stdout 为合法 JSON 后逐字节复制 boot.log 得到 boot.json。

## 从原始镜像到诊断副本

QEMU 10.2.1，qemu-system-mips，Malta 24Kf，单核 TCG，32 MiB。使用 QMP stdio 暂停、读取寄存器和退出。各子目录的 command.txt 为实际 QEMU 命令，vm.txt 记录子进程，qmp.log 记录交互。qemu.log 是分阶段的 QEMU 跟踪，trace_bytes.txt 记录收到和保存的字节数。早期短试验在首次取样后关闭指令跟踪。退出码 0 只表示仿真器已正常退出。

| 目录 | 条件与结果 |
| --- | --- |
| malta-24Kf | 未改动的主镜像。0x8000a5f4 读 0xff400008 时出现 `TLB load exception`，转向 0xbfc00200。见该目录 qemu.log |
| map-only、map-status、status-be | 独立 refill.S 为 0xff400000 提供 8 KiB 测试映射。仅映射时重复等待 bit 1。初次用数值 loader 未生效，改为大端文件置 0x2 后进入中断初始化 |
| pic-mask | 再屏蔽 Malta 的 8259 中断。主镜像仍未改动，在 0x80012958–0x80012968 循环等待 0xbafe0c02 的 bit 0。Malta 对应物理区域为空槽 |
| flat-test、pci-*、pci18、pci32、bridge、relative | 空机型进程返回 -11，控制端报 `BrokenPipeError: [Errno 32] Broken pipe`。PCI 首次槽位被 piix4-isa 占用，其后发生配置写入宽度错误。改用 32 位访问后可见 BAR，但未得到有效的 CPU 侧外设读写。原始错误见各目录 qemu.log、vm.txt |
| io-page、io-watch | 从此阶段开始使用临时副本。将直接访问 SPI 窗口的部分地址映射到 RAM。可观察到定时调度及网络初始化。原发送队列在 512 字节处填满。地址差异见 mmio.txt |
| tty-watch | 从原镜像重新制作副本，只重定向首次状态轮询相关的两处地址并把 TTY 队列扩到 16 KiB。见 diagnostic.txt。日志报 `unzip the flash error`、`error mmifsaddr is nULL`，之后在 0x801e23c8 附近等待 SPI |
| spi-watch | 在 tty-watch 副本上进一步重定向状态寄存器地址，见 spi.txt。执行进入 EPT 初始化，仍有 Flash 与硬件超时 |
| flash-watch、extended | 用 flashread.S 提供只读 Flash 读取，在来宾 RAM 中放置由样本组装的 8 MiB 分区模型。最后一轮将 TTY 发送队列扩至 65,535 字节，启动 90 秒后发出 GET，约 96 秒时结束。见 flash.txt、extended.txt |

只读模型取自镜像中的分区表。主程序与备用包放在偏移 0x60000 的分区，前置 34 字节按读取逻辑构造。主 HTML 和字体分别暂放 0x2b0000、0x3f0000，这两个位置属于实验假设。未实现真实 SPI 芯片、可写 TFFS、Broadcom MAC/PHY 或语音外设。所有适配只用于 _work 中的派生文件。试验中没有把 sample.fw 当可写盘使用。

## 最远启动位置与局限

三路模拟串口均无输出。由 QMP 在暂停时读取本来宾物理内存 0x0085b2f0–0x01000000 的临时快照。[evidence.py](evidence.py) 验证 TTY 缓冲指针、容量和读写下标，逐字节保留队列内容。最后一次读取的下标为 0 和 37806，队列尚未满。guest-tty.log 为这 37,806 字节，和原始串口文件分开保存。来宾快照已随 _work 删除。

- guest-tty.log 第 10–19 行显示 `Opening /xdrv/eth0... OK`、`BCM1190 detected.`、`Attached TCP/IP interface to bcm unit 0` 和 `Attaching interface lo0...done`。运行内存中有 bcm0、tNetTask、tDhcpcReadTask、tDhcpcStateTask 等名称。未证实链路可用、已获 DHCP 租约或有 DHCP 服务端。
- 第 20–37 行显示 `Detected unsupported serial flash 0x0000`、`tffsDevCreate failed.`、`/sflash config error`、`Unable to open /romfs/etc.tar.gz` 和 `robo_read: timeout`。格式化提示来自隔离来宾，没有写入样本。
- 在 0x80cf47a0 匹配到完整备用 RFS1，并逐字节匹配备用 index.htm.lz 和 upgrade.htm.lz。未证实主 HTML 卷挂载成功。文件存在不能证明对应 URL 正在服务。
- 第 43 行开始初始化 EPT。第 335–336 行记录 `00:00:32.640000 (CC) ERROR: EPT initialization failed` 和 `callClientMain: EXIT`。累计 139 条 `hapiIOctl ERROR: Command response Sema4Take failed`。后续调度仍在继续。外设模型缺失和配置卷失败均会影响运行，未能把 Web 不可达归因于某一个错误。

## 监听与 HTTP

最后一轮使用受限的 QEMU 用户网络、PCnet 网卡，仅绑定宿主回环。QMP 与 ss 核实 QEMU PID 1538350 监听 `127.0.0.1:45773`，转发目标为 `10.0.2.15:80`。这个地址和端口是配置的测试目标，未证实来宾持有该地址或有 HTTP 监听。原固件使用 Broadcom 驱动，PCnet 的适配性未得到证明。来宾没有可用 shell，无法在内部运行 ss 或 netstat。宿主 ss 仅保留本次 PID 或对应转发端口的行。

按 [curl-command.txt](curl-command.txt) 请求 `GET /`，Host 与原探针一致。连接到本地转发器后 6002 ms 超时，curl 返回 28，响应为 0 字节，未取得 HTTP 状态行。原始 curl 输出见 probes.txt。没有确认 Web、升级 API 或其他对外服务端口。进程结束后该端口不再监听，见 ss-after.txt。

## 复现与收尾

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B12-22/out/commands.sh'
```

脚本按顺序复现主要对照和最终实验，另建 out/replay-* 保存结果。已用 `--prepare-only` 验证重新解包、原探针和构建过程，12 个中间文件哈希全部匹配，见 [重建校验](replay-20261228-180154-3255184/build-check.txt)。未再次执行完整 90 秒流程。早期无效配置的实测命令和日志保留在各自目录。实际监听端口在复现时动态分配。

19 个本次 QEMU 子进程均已回收，起止时间无重叠。服务器上存在其他任务的 QEMU，未操作这些进程。见 qemu.before.txt、qemu.after.txt、qemu.pid-matches.txt、cleanup.txt 和 hash-check.txt。样本 SHA-256 前后一致，_work 已删除。
