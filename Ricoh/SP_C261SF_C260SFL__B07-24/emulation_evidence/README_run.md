# B07-24 固件启动记录

## 结论

RICOH 打印机固件 V1.25 已在 Tsinghua 远端 Linux 主机 manakaao 上从引导程序进入 ThreadX，Web 服务器返回了真实的 HTTP 响应。主要验收点为串口完成固件加载、ThreadX 调度、网卡收发、HTTP 返回状态及响应体。打印、扫描、传真、USB、证书和固件写入未做功能验收。

## 样本与指定探针

- 使用 `ssh -o BatchMode=yes Tsinghua`，在 `~/lab_runs/B07-24` 内处理。时间取服务器本地时钟，见 `timeline.txt` 的 +08:00 时间戳。固件 RTC 显示 1970 年，其 HTTP Date 不能用来判断实验日期。
- 输入 ZIP 的 SHA-256 为 `df6449319cc823a8088aee5d9db9a50f32b36fd051af6dcb0aa3f52875676ac2`。包内有 1.25.brn、Windows 更新工具、说明书和设置文件。未执行更新工具。文件表、散列、file、readelf 报错、向量与复位指令见 `layout.txt`，扫描结果另见 `binwalk_main.txt`。
- BRN 外层头长 24 字节。内层头偏移 0x18，引导程序从 0x30 开始，加载到 0xf0800040，复位例程 0xf0806360。0x20018 至 0xa0018 之间为资源区，含 480×272 BMP。主镜像头偏移 0xa0018，0xa0030 的 zlib 流解压为 23,136,364 字节，加载到 0，复位例程 0x001ee240。两者的 A32 小端异常向量、复位代码和 ThreadX ARM11 标记相互印证。未发现可用的 Linux rootfs、init 或主程序 ELF。readelf 返回 `Not an ELF file`。
- 已读 `emu_boot_probe.py` 并运行 --help。在 `~/IotAgentQemu` 以解包镜像目录作为唯一可用的 --rootfs 输入，指定 --probe "GET /"。探针返回 1、`UnsupportedArch`、arch unknown、web_daemon 为空，无 host_port，尚未发出请求。该提前返回分支只打印 JSON，故将 `boot.log` 原文复制为 `boot.json`。该文件仅表示指定探针的结果，后续全系统启动另有记录。

## 实际仿真方式

- 使用服务器现有 QEMU 10.2.1，`qemu-system-arm -M none -cpu arm1176 -accel tcg,thread=single -m 4G`。机器列表见 `qemu.machines`，没有 Quatro5300 整板。4 GiB 为覆盖高地址 MMIO、SRAM、Flash 的平坦地址空间，启动程序报告 DRAM 256 MB、Flash 16 MB。没有加载替代 Linux 内核或外部 initramfs。
- 直接启动主镜像用于排查时钟和驱动。最终从原厂引导程序向量启动，低地址放置其前 64 字节的向量别名。将去掉外层 24 字节头的 BRN 装入模拟 Flash，未占用部分填 0xff。固件自行从 SPI 读取 0xa0000 处的头并解压主程序。串口的 `BIOSloadFirmware`、`BIOSfirmwareExecute - 23136364 bytes at 0` 和 TASKINIT 版本行确认交接。未修改原始镜像的代码。
- `board-22.c` 为最终 TCG 插件，提供按寄存器访问推进的计数器、时钟反馈、DDR 训练及 DMA、SPI Flash、显示及 USB 部分状态位、UART 发送和简化的 GMAC/PHY。延迟窗口、控制器版本、PHY ID 与链路状态等均为仿真假设。临时 Flash 写入只作用于内存或 _work 内的临时状态。读写模型未实现完整电气及时序行为。
- `run_arm.py` 单进程顺序运行 VM，QMP 采样并退出。`irq.py` 用本地 QTest Unix 套接字驱动定时器、Flash 和网卡中断。`nic.py` 在固件 GMAC 描述符和 QEMU 用户网络之间传递帧。网络使用 restrict=on，只将来宾 TCP 80 映射到服务器 127.0.0.1 动态端口。没有添加替代 HTTP 服务，也未对外部设备发请求。
- 空板的 `-serial` 后端没有连接 Quatro UART。各次 `serial.log` 为空，`uart.log` 为插件逐字节记录固件向 0xf0037010 写出的实际串口内容。ThreadX 没有可供运行 ss 的 Linux shell。监听证据由串口 NetServi、宿主 ss、QMP 和 curl 交叉确认。线程表从暂停时的 ThreadX 已创建线程链表读取，`threads.py` 校验 TCB 标记，保留原始状态值。以上方法均不依赖修改固件控制流。

## 关键试验与故障

| 目录（trials 下） | 观察 |
| --- | --- |
| 01-loader、01-main | 分别在时钟状态 0xf0031030 和计时器 0xf0004024 等待。PC 与指令见 monitor.txt、trace.log 和顶层两个 init.txt。 |
| 02 至 06 | 逐步加入计数器、时钟、DDR 容量和设备状态。03-main 启用 MMU 后发生 Prefetch Abort，IFAR 0x1ec698。加入容量寄存器后越过此处。 |
| 07 至 11 | 加入 SPI DMA 和中断后出现 V1.25、Inferno MAIN。11-main 运行 82 秒，27 个线程，`USB 2.0 Host Controller failed to reset!`，随后在 usbh20.c:1563 断言。 |
| 12 至 16 | DDR 测试窗口模型使引导程序进入自检。USB 复位自动清除及完成状态使主镜像继续到 63 个线程，仍出现 `Engine not ready`。16-loader 缺少 SPI 完成中断，报 f/w header read failed。 |
| 17 至 19 | 为附加串口提供发送就绪。17-main 被外层限时中断，见 17-timeout.txt。19-main 独立运行 96 秒，142 个线程，完成 IPP 与 mDNS 初始化，但出现 `FNS eth0 not installed.` 和 `gmac_nx_get_state_ptr is NULL,waiting`。 |
| 20 至 21 | 完成引导程序到主固件的连续启动。21-loader 的 GMAC 可打开，未接入网络，最后报告 `No IP Address, not serving the network`。 |
| 22-loader | 使用前序试验留下的临时 Flash。DHCP 地址 10.0.2.15，服务器回环端口 40373，GET / 返回 HTTP/1.1 200 OK，Server 为 bsa/1.2。82 字节 HTML 通过 meta refresh 指向 index.asp。 |
| 23-cold | 只使用发布包，临时 Flash 从空白开始。固件从 NVRAM 默认值选取 11.22.33.44，转发仍指向 10.0.2.15，故 56723 上的 curl 超时，返回 28。见 uart.log、nic.log 与 probes.txt。 |
| 24-cold | 用默认命令从原始 ZIP 再跑全流程。按 23-cold 的观测设置隔离网段 11.22.33.0/24，回环转发 33543 → 11.22.33.44:80。两次 GET 均返回 200。暂停时创建线程表有 158 项。 |

## 冷启动验证与网络证据

本次复现的完整目录是 `out/replay-NLCO5x48/out/trials/24-cold`，顶层的 `out/trials/24-cold` 也指向这里。2026-12-29 02:52:40 +08:00 启动，约 109 秒后 QMP 正常退出，PID 3305283。网络为 QEMU 内部隔离子网。11.22.33.44 是固件自行设置的虚拟地址，所有 curl 仅连接 127.0.0.1。不要从外部网络访问这个地址。

| 证据类型 | 本次观察 | 对应原始文件 |
| --- | --- | --- |
| 完整引导 | V1.01 解压 V1.25，内存、以太网及 SPI Flash 自检通过 | console.log、trials/24-cold/dma.log |
| 来宾网络 | eth0 Link UP，11.22.33.44/24，另有回环与 IPv6 地址，wlan0、wlan1 未安装 | console.log、network-events.txt |
| 主机监听 | QEMU 仅在 127.0.0.1:33543 监听转发，现已关闭 | netstat.txt、monitor.txt、trials/24-cold/ss.txt |
| 实际 GET / | HTTP/1.1 200 OK，bsa/1.2，82 字节 HTML，指向 index.asp 的 meta refresh | probes.txt 为 curl 详细输出，http.raw 为含响应头的原始输出 |
| 实际 GET /index.asp | HTTP/1.1 200 OK，4,344 字节 HTML，标题 Index | index.verbose、index.raw |
| 固件报告接受连接 | HTTP 80、IPPS 443、IPP 631、gcp-privet 6006 | console.log 中 NetServi 序号 2188–2191。只实测了 HTTP 80 |
| 其他服务迹象 | mDNS 注册 515、9100、631、443、6006，NetBIOS 启动，IPP USB 端点 4–7 | 这些记录没有证明外部可达性。未对其他服务发请求 |
| 独立核对 | 两个 curl 退出码都为 0，固件在序号 2417、2422 报告 code is 200，GMAC 模型统计发 86 帧、收 17 帧 | trials/24-cold/{curl.exit,index.exit}、console.log、nic.log |

两次成功的入口验证分别来自保留模拟 Flash 的 22-loader 和全新 Flash 的 24-cold。地址差异为实验观测，不能据此断言每台设备的默认配置。Web 入口可用，但仍有外设错误。引导程序的 USB Host、USB Device PHY 自检和 EEPROM I²C 读取失败。主程序报告 Flash ID 0、全 ff 的 MAC、部分 NVRAM 校验错误、ERR_ENGINE_COMMUNICATION_11、扫描器状态失败和部分文件写入问题。M3 日志表示主 CPU 尝试装载协处理器代码，本实验只运行一颗 ARM1176。没有单独运行 M3、DSP 或模拟全部机械部件。没有登录、上传或提交升级，也未验证固件升级的写入与回滚。页面仅验证 HTTP 获取，未执行浏览器脚本。

## 复现和文件说明

在 SSH 客户端执行以下命令即可复现，服务在测试结束时自动关闭。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B07-24/out/commands.sh'
```

1. 默认流程已实跑验证。自动创建独立的 `out/replay-XXXXXXXX/out/`，把本次结果路径打印到标准输出。该流程使用新临时 Flash，从解包、指定探针、编译插件到 QEMU、curl 和清理均在服务器完成。当前机器使用 iotverify 的 Python、Capstone、binwalk 及系统 GCC、glib、QEMU、curl、ss。ARM 仿真依赖此服务器上的插件 ABI 和本版本固件的寄存器、地址布局。
2. `commands.sh` 的 `--all` 分支还列出按执行顺序整理的探索命令。默认跳过探索，直接重跑最终冷启动。17-main 在重跑时给外层超时留出了退出时间。各次真实启动参数保存在 `trials/*/argv.txt`，启动时的 fd、端口和临时路径会变化，单独复制 argv 不能建立 QTest 或网络套接字。`runs.tsv` 汇总 34 次串行试验，rc 是 QEMU 退出码，不能作为开机成功判据。
3. `trials/*` 内保存原始 QMP 会话、CPU 采样、QEMU 翻译块与异常、QTest、抽样 MMIO、DMA、串口和端口记录。较大的 trace、irq、qtest 日志用 gzip 无损压缩，可用 zcat。trace.size 记录 QEMU stderr 总量和保存上限，03-main、11-main、19-main 仅保留前 8 MiB，24-cold 完整保留。同名顶层成功证据来自 24-cold。`boot.json` 与 `boot.log` 保持原始探针失败结果。
4. `sample.sha256`、`integrity.txt`、`qemu.before.txt`、`qemu.after.txt` 和 `cleanup.txt` 用于复查。服务器有其他任务使用 QEMU，未操作任何其他任务的进程。只核对本项目 PID、名称和路径。原始样本未改变，主目录和复现目录的 _work 均已删除。
