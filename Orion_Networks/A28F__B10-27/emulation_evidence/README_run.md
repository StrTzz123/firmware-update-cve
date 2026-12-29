# B10-27 固件启动实测

**结论为部分启动。** QEMU 已执行 NOS 自带的 VxWorks 6.8 内核并启动用户应用。交换芯片和 VLAN 初始化期间，应用任务 `tRosApp` 因 TLB 读取异常停止。串口随后打印 `reboot`。未到达可操作的管理界面，未确认任何访客监听端口，也未验证升级流程。

本次在 `ssh -o BatchMode=yes Tsinghua` 连接的 Linux 主机 `manakaao` 上执行。目录为 `~/lab_runs/B10-27/`，记录从服务器时间 2026-12-29 05:09:47 +08:00 开始。25 次 QEMU 全系统试验逐个运行，最长观察 75 秒。时间、PID、串口长度、跟踪长度和退出码见 [runs.tsv](runs.tsv)。QEMU 退出码 0 仅表示仿真器已正常退出。

## 先看这些证据

| 文件 | 内容 |
|---|---|
| [layout.txt](layout.txt) | ZIP 清单、路径、哈希、二进制头、binwalk、file、readelf、BSP 构建字段、可用机型和 CPU |
| [boot.log](boot.log) / [profile.log](profile.log) | 原始目录和补充目录的工具输出，另存 JSON 和进程退出码 |
| [bootstrap.log](bootstrap.log) | 带 FAT12 卷的原始 Bootstrap 串口，来自 `modelromirq10fatwait/uart.log` |
| [console.log](console.log) | 75 秒 NOS 原始串口，来自 `modelirq11netlong/uart.log`，包括异常堆栈 |
| [milestones.tsv](milestones.tsv) | 两次最终 NOS 的启动函数、入口 PC 和对应 trace 行号 |
| [netstat.txt](netstat.txt) / [usernet.txt](usernet.txt) | 最后一次 QEMU 网络配置、按该 PID 过滤的主机 ss 和转发表 |
| [probes-early.txt](probes-early.txt) / [probes.txt](probes.txt) | 同次仿真约第 6、25 秒两次 curl 原始输出，保留请求头和错误 |
| [guest.pcap](modelirq11netcheck/guest.pcap) / [frames.txt](modelirq11netcheck/frames.txt) | 只记录本次虚拟机的 pcnet 网卡，附 tcpdump 解码 |
| [commands.sh](commands.sh) / [verification.txt](verification.txt) / [cleanup.txt](cleanup.txt) | 复现步骤、QMP 时序和退出验证、样本校验及清理 |

原始日志保留了控制字符、自动生成的地址和固件自行打印的引导配置。文件权限限当前用户，分享前请检查敏感字段。

## 镜像与工具

`sample.fw` 是 6,166,059 字节的 ZIP 升级包。解出 Bootstrap、NOS 和俄文说明，说明要求在更新前核对引导程序版本。两个二进制成员均有 32 字节头。只对工作副本做容器分离、zlib 解压和文件系统装配。

- `Bootstrap_3.1.10.Alpha-A28F.0.20170414` 去除容器头后得到 375,616 字节 ROM。原成员偏移 `0x4311` 的 zlib 流解为 936,880 字节平坦代码。ROM 从 `0xbfc00000` 执行，加入板级模型后可到达 `0x83500000`。其中的 ELF 魔数后跟无效类别字节，详见 layout。
- `NOS_4.15.1584.A28F-WEB.002.20190227` 从原成员偏移 `0x21` 解出 20,047,452 字节静态 ELF32，大端 MIPS32r2、o32，入口 `0x80100000`。两个 LOAD 段起点为 `0x80100000`、`0x81158000`。构建字段显示 `vxworks-6.8`、`bcm53001_vx68`、`ISCOM2100EAMAPWR-VX68`。Bootstrap 内的版本字符串单独记录。
- 未发现可供 Linux 启动的 rootfs、init 或独立 Web 进程。按要求先在 `~/IotAgentQemu` 运行 `emu_boot_probe.py --probe "GET /"`。解包目录 `_work/images` 得到 `unknown / UnsupportedArch`。仅为便于识别 ELF，在 `_work/profile/bin/NOS` 建立同一文件的硬链接后得到 `mipseb / NoWebDaemon`。两次退出码均为 1，均在启动 VM 前返回，未产生 host_port 和 HTTP 响应。工具的提前返回路径不写 --json 文件，已校验标准输出并逐字节复制成 `boot.json` 和 `profile.json`。此结果无法判断 NOS 内置的 Web 功能。
- NOS 包含自己的 RTOS 内核，故直接用 `-kernel NOS.bin` 启动，另一路用 `-bios rom.bin`。未加外部 Linux 内核或 initramfs。QEMU 10.2.1 的大端 MIPS 机型清单只有 malta 和 none。采用 Malta、74Kf、TCG、单核、128 MiB，QMP 走标准输入输出。

## 启动过程和失败位置

1. 基线 `nos/` 到达 ELF 入口后反复进入中断处理，CP0 Cause 为 `0x400`。原始 `rom/` 在 `0xbfc008f8–0xbfc00904` 等待 `0xb800f03c` 的 `0x10000000` 位。默认串口无输出。屏蔽 Malta PIC 的额外中断后，`io/` 记录到地址 0x300 的串口写入，`uart/` 用 ISA 串口复现 `sysToMonitor`、`ReadEPC8012ed18`、`ReadBVA00000058`。
2. 在 QEMU 内增加局部外设模型，未改写 NOS 或 ROM 指令。v1–v4 逐步加入 0x18000000 区域、设备枚举、时钟和就绪位。v5–v7 加入 UART 发送中断，分开各设备中断标识和 GPIO 状态。曾观察到 `pEnd is NULL`、`failed to init the flash DRV. Flash SIZE is 0.`、`Failed to Format DOS file device`。这些均为中间试验现象。
3. v8 在 0x1c000000 放置可擦写的 16 MiB 模拟 NOR。型号、容量和时钟设置是仿真假设。NOS 越过格式化并报 `chipc_spi_config: TIMEOUT after START at SPI`。v9 模拟 SPI 事务完成，寄存器数据主要为零。v10 支持在工作目录保存和重新载入临时 NOR。v11 进一步模拟 MDIO 读写完成。未实现完整的 Broadcom 交换芯片、收发 DMA、真实 PHY 链路或出厂 EEPROM。
4. **从 ROM 引导**。Bootstrap 打印 `ram size: 128 MB DDR  testing...done`、I²C 错误和 `read eeprom error`，成功格式化空白临时 Flash 并进入倒计时。按 ROM 中的文件名线索，将未修改的 NOS 升级成员作为 `system_boot.Z` 放到其创建的 FAT12 卷，卷偏移 0x200000。两份 FAT 均回读匹配，见 [volume.txt](volume.txt)。该布局是测试假设。两次倒计时后均显示 `boot device ... et` 和 `bcm.keystone`，随后出现 `PC 83587060 ... address error load exception`。该组无网络后端，未联系引导配置中的主机。未观察到 Bootstrap 跳至 NOS。
5. **直接启动 NOS**。最终两次跟踪覆盖 `usrInit`、`usrRoot`、IPNet 的 IPv4、IPv6 和回环初始化入口、`usrAppInit` 及 Flash 初始化。入口出现仅说明 QEMU 翻译过相应代码块。串口打印 `Target Name: vxTarget`、`Adding 32221 symbols for standalone.`、`Init User APP`、14 次 `Fail to open eeprom I2C`、`Done!` 和 `Init Switch Hardware ....`。
6. 两次均在 `muxDevLoad → bcmEndLoad → bcmInit → bcm_tms_ssp_init → bcm_tms_vlan_init` 调用链中发生 `Tlb Load Exception`。EPC 为 `0x80bce188`，Cause 为 `0x00000008`，访问地址为 `0x00000010`。串口末段和 QEMU 异常记录一致。早期自定义转储中的另一个 access address 字段与二者不一致，原样保留。75 秒一轮中，异常在 15 至 20 秒两次采样之间出现，`tRosApp` 停止，随后打印 `reboot`。45、60、75 秒 PC 都在 `0x80901d48` 自跳转。没有新的启动横幅。
7. 这些现象与板级外设、交换芯片或出厂配置缺失相符。仅凭局部模型无法确定唯一故障来源，也不能据此推断实机固件有同样问题。继续仿真需要匹配的板级配置、EEPROM 与 Flash 布局，以及可工作的 Broadcom 交换和网络设备模型。

## 网络边界和 HTTP 结果

除下表外均为 `-nic none`。有网络的轮次只使用受限 user 网络，禁用 IPv6，转发仅绑定 Linux 服务器的 127.0.0.1。每次 curl 前检查该监听套接字属于当前 QEMU PID。没有登录、提交升级或访问外部地址。

| 运行目录 | 宿主 TCP 端口 | 访客转发目标 | GET / |
|---|---:|---|---|
| modelirq7net | 44229 | 10.0.2.15:80 | 超时，0 字节 |
| modelirq8net | 38493 | 10.0.2.15:80 | 超时，0 字节 |
| modelirq9net | 54687 | 10.0.2.15:80 | 超时，0 字节 |
| modelirq11netlong | 48251 | 10.144.2.126:80 | 约 60 秒时超时，0 字节 |
| modelirq11netcheck | 57925 | 10.144.2.126:80 | 约 6 秒、25 秒各一次，均超时，0 字节 |

前一地址是 QEMU DHCP 预设，后一地址来自 Bootstrap 配置。均未证明访客实际持有该 IP。全部 6 次 curl 退出码为 28，超时上限 5 秒。主机连接由 QEMU 转发器接收，访客方向保持 `SYN_SENT`。最后一轮 36 秒抓包中只有 5 个询问 10.144.2.126 的 ARP 请求，没有应答。未确认任何访客监听服务、可用网口、HTTP 状态码或管理接口。没有可供执行 ss/netstat 的访客命令行，所附 ss 为服务器侧结果。所有本次临时端口均已随虚拟机退出而关闭。

## 复现和清理

从客户端执行以下命令。默认复现基线、引导卷和两轮最终 NOS，追加 `--all` 可按顺序复现全部 25 轮。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-27/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-27/out/commands.sh --all'
```

- 新日志写入 `out/replay-时间-PID/`，临时目录为同一实验目录中的 `_work/`。预先存在该目录时脚本退出以保护已有文件。复现时 PID、时间、地址、端口和出错时序可能变化。
- `board.c` 为 v7，其他版本各自从该文件应用 `versions/v*.patch`。插件使用服务器当前 QEMU 的内部 ABI，`build.sh` 校验 QEMU 和探测脚本哈希。本次已逐一编译所有版本并比对使用过的源码。样本哈希见 `sample.sha256`。
- 各轮 `argv.txt` 为实际参数，`qmp.log` 含控制命令和时间，`state.txt` 是寄存器采样，`trace.log` 是 QEMU 跟踪及标准错误。短测仅在初期打开跟踪。单轮最多保留前 8 MiB，两次 v10 ROM 异常循环触及上限，`trace.bytes` 记录总字节数。原始串口完整保留。默认串口文件可以为空，板级 UART 在各目录的 `uart.log`。v1 的早期参数写法导致文件名带 `=on` 后缀。MMIO 日志按地址限制重复次数。
- `verification.txt` 核对每次 QMP 关闭事件及时序，`finish.sh` 在删除临时目录前后检查 `pgrep -a qemu-system`。无关任务只保留 PID 和程序名，未干预其他用户或项目的进程。未改动样本、探测脚本或 IotAgentQemu 目录。
