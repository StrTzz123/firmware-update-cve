# B14-15 固件启动记录

2026-12-28，Tsinghua 远端 Linux，时间按服务器 UTC+08:00 记录。所有实验都在 `~/lab_runs/B14-15/` 进行，以下相对文件名均以 `out/` 为基准。

**结论：部分启动，未达到 Web 可用状态。** QEMU 执行到 VxWorks 根任务加载配置，随后硬件配置初始化失败，出现 TLB 异常。串口打印重启提示后，CPU 停在重启处理代码的自循环。早期和稍后的两次 `GET /` 均无 HTTP 响应，未验证任何可用 Web 接口或升级流程。

## 建议先看

| 文件 | 用途 |
|---|---|
| [console.log](console.log) | 最终一轮固件 UART0 原始输出，保留原始换行和寄存器转储 |
| [probes_early.txt](probes_early.txt) · [probes.txt](probes.txt) · [netstat.txt](netstat.txt) | 两次 curl 的原始输出与服务器回环监听记录 |
| [manual.json](manual.json) · [runs.tsv](runs.tsv) | 手动启动概要、各轮时间、PID、候选端口、串口字节数和进程退出码 |
| [layout.txt](layout.txt) · [parts.txt](parts.txt) | 文件列表、哈希、file/readelf 输出、架构判断、入口、分块和 CRC |
| [boot.log](boot.log) · [boot.json](boot.json) · [boot.exit](boot.exit) | 指定工具的输出和退出码，与后续手动 QEMU 分开 |
| [confirm/run.log](confirm/run.log) · [monitor.txt](monitor.txt) · [qemu.stderr.log](qemu.stderr.log) | 最终命令与时序、CPU 和网络快照、QEMU 错误原文 |
| [commands.sh](commands.sh) · [replay-check.log](replay-check.log) · [cleanup.txt](cleanup.txt) | 可重跑命令、解包复核和清理证明 |

## 样本和初次探测

原始 `sample.fw` 为 7,102,560 字节的 ZIP，唯一成员为 `SGS-6310-24P4X_2.2.0F_118865.bin`，大小 7,184,805 字节。SHA-256 见 [sample.sha256](sample.sha256)。7z 解 ZIP 后，binwalk 在 BDCO 内定位 54 段 RAR。按头部偏移 0x30 开始的大端长度表，从 0x2040 逐段读取，每段都有一个同名的 `.temp` 文件。使用 7z 标准输出依次拼接，逐块核对长度、CRC32，并核对压缩区终点 0x6a7656。得到 28,108,032 字节的镜像和 207,695 字节的独立尾部数据。详见 [unpack.py](unpack.py)、[archive.txt](archive.txt)、[binwalk.txt](binwalk.txt)、[payload.binwalk.txt](payload.binwalk.txt) 和 [tail.binwalk.txt](tail.binwalk.txt)。

没有识别出独立的 Linux 根文件系统。主镜像有 `2928E_MIPS34KC`、`VxWorks 6.5` 和 `WIND version 2.10` 字符串，结合入口的 CP0 操作和 QEMU 实际执行，判定为大端 MIPS32 单体镜像。版本号来自静态标记。file 将开头误识别为 Applesoft BASIC，readelf 返回 `Not an ELF file - it has the wrong magic bytes at the start`。唯一内嵌的 ELF 魔数后面类别和端序字段均为 0。没有用另一套 Linux 内核替代固件。

先读了 `emu_boot_probe.py` 源码。按要求切到 `~/IotAgentQemu`，将唯一解出的主程序目录作为工具的 `--rootfs` 输入。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
B=$HOME/lab_runs/B14-15
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python "$B/emu_boot_probe.py" \
  --rootfs "$B/_work/payload" --probe "GET /" --json "$B/out/boot.json" \
  >"$B/out/boot.log" 2>&1
```

返回码 1，`arch=unknown`、`supported_by_substrate=false`、`outcome=UnsupportedArch`。程序在创建 VM 和写入 JSON 前提前返回，没有分配 host_port 或发出 HTTP 请求。将标准输出中完整的 JSON 原样复制到 `boot.json`，与 `boot.log` 逐字节一致。

## QEMU 全系统尝试

服务器的 qemu-system-mips 10.2.1 有 malta 和 none 机型。采用 Malta、单 CPU、256 MiB RAM、TCG。以空白 BIOS 占位，将未修改的裸镜像装到物理 0x10000，按 BDCO 头的两个 0x80010000 字段从 KSEG0 的 0x80010000 执行。使用 QMP 启停和采集。下表端口属于宿主机，均为临时值。

| 目录 | CPU / 临时端口 | 结果 |
|---|---|---|
| malta24 | 24Kc / 46667 | 进入固件，反复处理 Cause 0x400 的中断，串口为空 |
| masked | 24Kc / 43121 | 尝试用 loader 设置 PIC，读回 imr=00，未生效 |
| picio | 24Kc / 40153 | 启动前通过 HMP 设置 PIC，读回 imr=ff，进入 0x80757740 的空闲计数循环 |
| tick | 24Kc / 仅选取 41683 | 首次插件参数格式错误，QEMU 退出 1，未执行固件。原文见 [tick/stderr.log](tick/stderr.log)，随后改为 dir= 参数 |
| timer | 24Kc / 57435 | 加入串口、时钟，得到首行串口输出，随后在 0x800114cc 等待 SPI 就绪 |
| spi | 24Kc / 46085 | 加 SPI 就绪、标识和状态响应，串口开始加载配置，硬件配置失败并触发异常 |
| nor34 | 34Kf / 38835 | 加入内存中的空白 32 MiB NOR，观察 25 秒后请求，仍复现相同异常 |
| confirm | 34Kf / 35101 | 早期和 35 秒分别请求，确认根任务异常与最终停机位置 |

每轮目录中的 `run.log` 记录实际命令和进程退出码，`monitor.txt` 是带时间的 HMP 输出，`qmp.jsonl` 保留 QMP 返回，`trace.log` 为 QEMU 翻译的指令块及早期诊断，非逐指令执行计数。每轮轨迹保留上限 4 MiB，`trace.bytes` 记录原始总长。MMIO 日志最多记前 5000 次读写并附少量定时器和闪存事件。默认 Malta 串口 `confirm/console.log`、`serial1.log`、`serial2.log` 为空。固件用的是另一组串口地址，顶层 `console.log` 直接复制自 [confirm/uart0.log](confirm/uart0.log)，共 1368 字节。QEMU 退出 0 表示监控端正常收回进程。

### 手动外设模型与边界

固件访问的 0xb8002000、0xb8002100、0xb8003200 和 0xb8001208 分别落在物理 0x1800xxxx 段。默认 Malta 将相关区域显示为 empty-slot。为此在任务目录内编译 [board.c](board.c)，仅给本次 QEMU 加载。插件提供 UART 发送和部分状态位，以 CP0 Compare 对应 IP7 模拟定时器，并按固件实际访问提供有限的 SPI 操作。定时器重装值 10485，按 2²⁰ Hz 估计约 10 ms，记录见 [confirm/mmio.log](confirm/mmio.log)。实现参考 QEMU 10.2.1 的[内存区域接口](https://github.com/qemu/qemu/blob/v10.2.1/include/system/memory.h)、[MIPS 计时器](https://github.com/qemu/qemu/blob/v10.2.1/target/mips/system/cp0_timer.c)和[中断实现](https://github.com/qemu/qemu/blob/v10.2.1/hw/mips/mips_int.c)。该插件依赖这台服务器的 QEMU 内部接口，跨版本需重新核对。

选择 34Kf 是因为包内标记为 MIPS34KC，当前 CPU 列表没有 34Kc。模拟的 SPI 标识 0xef4019 取自固件中的比较值，无法据此确认真机闪存型号。NOR 的直接读窗口设为 0x14000000，初始全 FF，所有擦写仅发生在进程内存中。记录到对 0x00260000 等位置的虚拟擦写。未提供真机 BootROM、板卡出厂信息、交换芯片或 PHY 的完整模型。没有把配置片段当作真实出厂数据注入，也未修改固件代码。

## 失败现场和网络观测

最终串口的关键行按原始顺序摘录如下，完整输出保留在 [console.log](console.log)。

```text
bootrom_init failed,rc:-9.
bsp interface init failed,rc:-2
System startup OK
product_info_init error
 wrong filesys info,format it
Error! bootrom_info has not been initialized!
Please wait for loading startup-config to be finished.
[2][init] !rtkErr: Hardware profile not exist!
*** [RT_ERR] hwp_init.c:1730: In function 'hwp_init_sys'
             Error Code: 0xFFFFFFFF
Exception Type:2-TLB miss exception (load or instruction fetch)
TaskID=85dadaa0, TaskName=root
```

异常 PC 为 0x80af34a0。随后串口打印 `System is rebooting, flag=0xf0004` 和 `System reboot stub done`。第 8 秒起多次采样 PC 均为 0x8028d704，轨迹末尾为跳回自身。未观察到第二轮正常启动。串口明确报告缺少硬件配置。结合前面的 BootROM、BSP 和产品信息错误，推测当前仿真缺少板级初始化所需的环境。现有证据无法确定是哪一项缺失单独导致了异常。继续提高还原度需要匹配板型的 BootROM 运行参数、出厂分区和交换芯片模型。

尾部配置含 `interface vlan 1`、`ip address dhcp`、另一段 `ip address 192.168.0.1 255.255.0.0` 和 `ip http server`。这些仅是静态线索，未确认哪一段生效。为本地 GET 选用 PCnet 和受限用户态网络，`restrict=on`，仅绑定回环地址，最终转发为 `127.0.0.1:35101 → 192.168.0.1:80/TCP`。该配置没有实现原交换芯片的数据通路。

- 串口首次出现启动提示约 1.39 秒时开始第一次 GET，触发时的字节见 [confirm/uart_at_get.log](confirm/uart_at_get.log)。curl 约 4001 ms 超时，退出 28，收到 0 字节。
- 启动 35 秒后再次 GET，约 4002 ms 超时，退出 28，收到 0 字节。两次都没有 HTTP 状态行。
- 服务器 ss 仅确认 QEMU 进程监听转发端口。QMP 的 `info usernet` 显示 HOST_FORWARD 和 SYN_SENT，stderr 有 `Slirp: Failed to send packet, ret: -1`。没有来宾 shell 可执行 ss/netstat，没有确认来宾监听、活动 VLAN、HTTP 服务或升级接口。未发送升级请求。

## 复现与回收

从客户端运行 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-15/out/commands.sh'`。默认重复最终一轮。参数 `all` 依次运行全部有效的手动启动配置，`check` 复核解包、探测工具和插件编译。每次在 `out/replay.XXXXXXXX/` 建立独立目录，原始结果保留，退出时删除该轮的 `_work/`。脚本使用 [run_vm.py](run_vm.py) 管理单个子进程，端口随运行而变。

本次各轮进程按时间串行运行，正常轮由 QMP quit 退出，插件参数错误的一轮自行退出。通过 `pgrep -a qemu-system` 对照本次 PID，其他任务的进程不处理，记录仅保留 PID 和程序名。结束时复核样本 SHA-256，删除 `~/lab_runs/B14-15/_work/`。详见 [qemu.after.txt](qemu.after.txt) 和 [cleanup.txt](cleanup.txt)。
