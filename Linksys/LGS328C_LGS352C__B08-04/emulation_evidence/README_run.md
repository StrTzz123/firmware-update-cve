# B08-04 固件全系统仿真记录

**结论：部分启动。** QEMU 的 Malta 内核成功运行了固件的 BusyBox init、`/etc/rc`、`ubusd`、`uhttpd` 和 `telnetd`。三轮共 5 次 `GET /` 均返回 `HTTP/1.1 200 OK`。每份响应都是空的目录索引，未出现设备管理页。主程序 `Mercury.snos` 未完成初始化。本次仅验证了开机流程和 HTTP 根路径的可达性，未验证登录、管理 API 或升级流程。

实验在 SSH 别名 `Tsinghua` 对应的 Linux 服务器 `manakaao` 上执行。目录为 `~/lab_runs/B08-04/`。下表用服务器 UTC 时间，日期为 2026-12-28。日志路径均相对于本文件。

## 三轮全系统启动

|轮次与串口|时间（UTC）|QEMU PID|当时的宿主回环端口|来宾机表现|
|---|---|---:|---:|---|
|[原始启动脚本](console.log)|18:46:29–18:47:12|4168518|40255|板型读取失败后出现段错误。来宾仍运行，启动后 16.45 和 39.74 秒均可访问 HTTP。采样完成后主动结束。|
|[模拟板型](board/console.log)|18:47:56–18:48:20|757557|41523|主程序进入 RTCORE 初始化，CFA 任务失败。17.07 秒时可访问 HTTP，20.964 秒来宾重启，QEMU 按 `-no-reboot` 退出。未取得晚期快照。|
|[仅加日志的对照](control/console.log)|18:48:42–18:49:25|1155651|43139|原始板型环境。确认退出码 139 属于 `Mercury.snos`。16.41 和 39.81 秒时 HTTP 仍可访问。采样后主动结束。|

每轮只有一个本任务的 VM。表内端口都已关闭。QEMU 进程退出码 0 只说明模拟器正常退出。主程序的退出码来自来宾串口。

## 解包和架构

- [文件列表与 ELF 头](layout.txt) 包括外层 tar 清单、主程序的 `file`、`readelf -h` 和动态库、宿主展开目录以及原始 cpio 全部条目。样本为 18,534,464 字节，版本 `1.00.01.02`，头中标识 `belkin`。[SHA-256](sample.sha256) 在操作前后相同。
- 从 `sample.fw` 偏移 64 取出 GNU tar，得到 `image/series_vmlinux.bix`、支持列表和升级脚本。再从 BIX 偏移 64 解 LZMA，得到 21,461,500 字节的内核映像。从该映像偏移 4,299,144（0x419988）读取单个 gzip 流，解出 73,913,344 字节的 newc initramfs。原始探测输出见 [binwalk.txt](binwalk.txt)、[bix.txt](bix.txt)、[kernel.txt](kernel.txt)。以实际解压结果和内核版本字符串为准。
- [cpio 清单](cpio.txt) 共 692 项。宿主 `_work/rootfs` 仅展开目录、文件和链接，跳过 92 个设备节点。VM 直接使用原始 cpio 附加实验文件，保留原始节点及权限。未在宿主执行固件程序或升级脚本。
- `/init → sbin/init → ../bin/busybox`，其中 `/sbin → bin`。BusyBox、`/bin/Mercury.snos`、`/bin/uhttpd` 均为 ELF32 大端 MIPS32r2、o32 ABI，解释器为 `/lib/ld-uClibc.so.0`。原厂内核为 Linux 3.18.24，Realtek SDK 3.2.0。支持列表覆盖 LGS328MPC、LGS328C、LGS352MPC、LGS352C，不能从该通用包确定具体板型。

## 自动工具和手工启动

先按指定命令从 `~/IotAgentQemu` 执行 `emu_boot_probe.py --rootfs …/_work/rootfs --probe "GET /" --json …/out/boot.json`。[boot.log](boot.log) 返回 `arch=mipseb`、`libc=["uClibc"]`、`supported_by_substrate=true`、`web_daemon=""` 和 `outcome=NoWebDaemon`，退出码 1。工具在建 VM 前返回，因此没有 host_port 或探测结果。该分支仅向标准输出打印 JSON，[boot.json](boot.json) 是验证格式后按字节复制的同一份输出。框架在 `resource_closure.py` 中检查 `usr/sbin/uhttpd` 等候选位置，漏掉了本包的 `bin/uhttpd`。

[平台、模块标识和原始 rc 行号](platform.txt) 记录了可用板型。服务器上的 `qemu-system-mips` 10.2.1 提供 Malta 和空机器，缺少原厂 930X/931X 板模型。手工启动使用 TCG、Malta、24Kf、单 CPU、256 MiB RAM 和服务器已有的 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`。没有运行原厂内核。通过 `rdinit=/lab/init` 加载与替代内核配套的 `mii.ko`、`pcnet32.ko`，配置网卡，启动后台观察脚本，然后 `exec /init`，由固件自己的 inittab 执行 `/etc/rc`。首轮保留了原始启动脚本和程序。未挂宿主磁盘或共享目录。

### 启动卡点和对照

1. [首轮串口第 145–176 行](console.log) 记录了下列错误。Malta 上没有对应的 MTD、UBI 卷或 Realtek 交换芯片。原有的设备节点不能提供这些硬件。固件在挂载失败后自动执行了恢复分支，来宾对虚拟闪存的擦写尝试也失败了。没有持久化介质。原厂模块的 vermagic 是 3.18.24，与当前 4.19 内核不匹配。
   
   ```text
   Can't open /dev/mtd1: No such device or address
   ubiattach: error!: UBI is not present in the system
   [    4.855999] rtcore: disagrees about version of symbol module_layout
   insmod: can't insert 'drivers/net/switch/rtcore/rtcore.ko': invalid module format
   mount: mounting ubi0:rootfs on /mnt/data/iss_config/ failed: No such device
   NP_BOARD [SnBoardMagicNumberGet(1422)]: Fail
   Segmentation fault
   ```

2. 第二轮选用支持列表首项 LGS328MPC（`0x60412020`）作为实验假设。普通文件模拟环境分区在 `fw_printenv` 处报 `Cannot get MTD information: Inappropriate ioctl for device`。随即在来宾内存中恢复设备节点，改用 [board.sh](board.sh) 和 [board-read.sh](board-read.sh) 为 `fw_printenv` 提供板型和虚拟网卡 MAC，其他查询仍交给原程序。仅在这轮模拟了这些值。对 `/etc/rc` 的[日志改动](board/rc.diff) 用于记录主程序启动和退出。未修改其二进制。程序走到更后面的硬件初始化，但无法使用 Realtek 驱动。串口第 172–182 行及末尾摘录如下。

   ```text
   [LAB] starting Mercury.snos
   RTCORE Driver Module Initialize
   [2][] !rtkErr: unit 0 ioal_init fail
   ERROR[NP] - CfaNpInit returned failure
   Task Init Failed for <CFA>
   Requesting system reboot
   [   20.964067] reboot: Restarting system
   ```

3. 第三轮撤去模拟板型和 MAC 查询，只保留相同的 rc 日志标记。[附加文件清单](control/overlay.txt) 和 [串口第 175–181 行](control/console.log) 显示 `SnBoardMagicNumberGet` 报错后主程序发生段错误，随后打印 `[LAB] Mercury.snos exit=139`。对照表明提供板型信息能使初始化继续。未确定段错误的具体代码位置。要验证完整管理面和持久化升级，还需要与目标板匹配的驱动、交换芯片模型和闪存布局。

## 端口、接口与原始 HTTP

- [来宾 ifconfig](ifconfig.txt) 显示 `eth0 192.168.0.15/24`、`lo 127.0.0.1`。eth0 的地址由实验脚本指定。QEMU 采用 `restrict=on` 的用户网络，仅转发 `127.0.0.1:<临时端口> → 192.168.0.15:8000`。[宿主 ss](host-ss-early.txt) 记录了回环监听与 QEMU PID。
- [来宾 netstat](netstat.txt) 和 [进程快照](snapshots.txt) 显示 `uhttpd` 监听 TCP `0.0.0.0:8000` 和 `[::]:8000`，`telnetd` 监听 TCP `[::]:8088`。未转发或连接 8088。另见 `ubusd` 进程。五次采样未见 UDP 监听，也未见 TCP 80 或 443。原始 rc 第 208、214 行的 80 和 443 命令均被注释。
- 第 213 行实际执行 `uhttpd -p 8000 -h /www -u /api -a b -X d &`。`/api` 只是启动参数中指定的路径，未调用。按要求只请求 `GET /`，沿用探测工具的 `Host: 192.168.0.1`。来宾 `/www` 仅有 `.` 和 `..`，返回的 HTML 只有上级目录链接。每次 curl 退出码 0，含响应头和分块编码在内均为 403 **字节**，HTTP 状态码均为 **200**。
- 每轮的 `http-early.raw`、`http-late.raw`（如有）是 `curl --raw -i` 标准输出，保留 CRLF 和 chunked 边界。`curl-*.log` 为详细标准错误流，`probes.txt` 逐字节保留该轮最后一次完整响应。可对照 [首轮响应](probes.txt)、[模拟板型响应](board/probes.txt)、[对照响应](control/probes.txt) 和 [逐份校验](verification.txt)。

## 复现和清理

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-04/out/commands.sh'
```

[commands.sh](commands.sh) 将实际步骤整理成顺序执行的复现脚本，依赖同目录的 [run_vm.py](run_vm.py)、[guest-init.sh](guest-init.sh)、[observe.sh](observe.sh) 及板型脚本。重跑时新建 `out/replay-*`，动态选择回环端口，保留本轮原始证据。若 `_work` 已存在则停止，避免覆盖其他工作。各步骤本次分段执行，汇总脚本通过 `bash -n` 和 ShellCheck 警告级检查，未额外整套重跑。采样时间和重启前能否收到响应可能随宿主负载变化。

每轮目录中的 `manual.json` 和 `run.log` 记录 QEMU 及 curl 的完整参数、端口和时间。原始 `console.log` 包括内核和用户态串口，`kernel.log` 提取带内核时间戳的行，保留原有重复输出。`qemu.stderr` 记录模拟器标准错误。首轮、第三轮的 signal 15 是采集结束时发送给本任务进程的终止信号。

[清理记录](cleanup.txt) 确认本任务三台 VM 均已退出，三个宿主转发端口均无监听，`_work/` 已删除，样本哈希校验通过。通过 `pgrep -a qemu-system` 按本任务路径核对，未干预服务器上的其他作业。
