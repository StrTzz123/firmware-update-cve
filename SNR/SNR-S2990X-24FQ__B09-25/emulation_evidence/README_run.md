# B09-25 固件 QEMU 全系统仿真记录

**两版均能用替代内核启动到原固件 BusyBox shell，交换机管理服务未就绪。** 在配置内存闪存和网卡后，`nos` 已执行并报告信号 11。随后四次采样仍能看到进程，主线程都在 `do_sigtimedwait` 等待。客户机没有可观察到的 TCP/UDP 监听，HTTP 和 HTTPS 均未取得状态行。当前结果不足以开展 Web 界面或升级流程测试。本次只请求根路径，没有发起升级。

实验通过 `ssh -o BatchMode=yes Tsinghua` 在远端 Linux 上运行，工作目录为 `~/lab_runs/B09-25/`。时间采用服务器时区 UTC+8，主测日期为 2026-12-29。下文路径相对 `out/`，R1 的主测文件在本目录，R2 在 `R2/`。汇总数据见 [summary.json](summary.json)。

## 主测结果

| 观测项 | R1.0 | R2.0 |
|---|---|---|
| QEMU 运行区间 | 03:58:37 至 03:59:54 | 03:59:54 至 04:01:12 |
| 宿主 QEMU PID | 1823827 | 2574760 |
| 客户机 `nos` PID 与报错线程号 | 116 | 117 |
| 客户机 `netstat` 采样时刻，启动后秒数 | 20.68、35.85、61.02、76.21 | 20.00、35.21、60.35、75.52 |
| TCP/UDP 监听 | 四次均为空 | 四次均为空 |
| 宿主回环端口转至客户机 TCP 80 | 46657 → 80 | 35483 → 80 |
| 宿主回环端口转至客户机 TCP 443 | 33179 → 443 | 58413 → 443 |
| HTTP GET / | curl 56，连接重置 | curl 56，连接重置 |
| HTTPS / | curl 35，TLS 握手失败 | curl 35，TLS 握手失败 |

`eth0` 由采集脚本设置为 `10.0.2.15/24`，`lo` 为固件设置的 `127.0.0.1`。QEMU user 网络使用 `restrict=on`，两个转发均只绑定远端服务器 `127.0.0.1`。宿主 `ss` 显示的监听者是 QEMU。客户机 `netstat -lntu`、`netstat -ln` 与 `/proc/net/{tcp,tcp6,udp,udp6}` 均未出现服务记录。HTTP 请求发出后收到重置，HTTPS 在发送 HTTP 请求之前就失败了。无可确认的 Web 路由或升级接口。这些结果只覆盖本次启动及采样窗口。

- R1 的 [串口](console.log)、[内核消息](dmesg.log)、[进程与接口](system.txt)、[客户机监听](netstat.txt)、[宿主转发](host-ss.txt)、[curl 原文](probes.txt) 和 [运行参数](run.json)。
- R2 的 [串口](R2/console.log)、[内核消息](R2/dmesg.log)、[进程与接口](R2/system.txt)、[客户机监听](R2/netstat.txt)、[宿主转发](R2/host-ss.txt)、[curl 原文](R2/probes.txt) 和 [运行参数](R2/run.json)。
- 两版的 `probes.txt` 均保留了两条 curl 命令的完整输出，命令与时间在各自的 `curl.cmd`。HTTP 探测使用 `GET / HTTP/1.1`。HTTPS 探测带 `-k`，未完成握手。

```text
curl: (56) Recv failure: Connection reset by peer
curl: (35) Send failure: Broken pipe
```

## 镜像与架构

`sample.fw` 是 SNR-S2990X-24FQ 7.5.3.2(R0010.0185) 的 ZIP 发布包。随包说明按硬件版本区分 R1.0 和 R2.0，两份 IMG 都通过随包 MD5 校验。样本 SHA-256 为 `8ad62e9deeabc4c2d5048d68a533e1edc3b86193030bdb1bd2e28592eb3757c9`。

1. 对两份 IMG 分别读取 FIT（偏移 `0x100`）、Broadcom iProc zImage（`0x1d4`）和 gzip 流（`0x48ec`）。解压后在内核偏移 `0x6d9294` 取出内嵌的 newc CPIO，保留原始设备节点记录。宿主提取目录中只创建目录、普通文件与符号链接。
2. 从 `/nos.lzma` 解出主程序。R1 为 56,316,841 字节，R2 为 56,343,282 字节。两者及 BusyBox、`nos_console` 均为 ARMv7 ELF32 MSB、EABI5 BE8，动态解释器为 `/lib/ld-linux.so.3`。binwalk 对 zImage 的 little-endian 提示与 ELF、`file` 和内核配置不符。两份内核均开启 `CONFIG_CPU_BIG_ENDIAN` 和 `CONFIG_CPU_ENDIAN_BE8`。
3. [layout.txt](layout.txt) 包含 ZIP 清单、镜像头、哈希、根文件系统逐项清单、权限、设备号、符号链接和 `file`、`readelf -h/-A`。主程序 ELF 结果从第 399、879 行开始。原始内核配置见 `R1.kernel.config` 和 `R2.kernel.config`。启动文件、依赖和六个模块的版本信息见 [init-info.txt](init-info.txt)。

## 启动过程与阻塞位置

1. **先运行指定工具。** 读取 [帮助](help.txt) 和源码后，在 `~/IotAgentQemu` 下以 iotverify 环境的 Python 分别传入两个 rootfs 及 `--probe "GET /"`。两次均返回 `UnsupportedArch`、`arch=armeb`、`supported_by_substrate=false`、空 `web_daemon`，退出码 1。工具在启动 VM 前返回，没有分配 `host_port` 或发送请求。该分支只向标准输出打印 JSON，故将原始 `boot.log` 逐字复制到 [boot.json](boot.json) 和 [R2/boot.json](R2/boot.json)。后面的端口和请求来自手动仿真。
2. **原厂内核。** 在 QEMU 10.2.1 ARM `virt` 上直接启动每份原始 zImage，采用虚拟机生成的设备树。各运行约 12 秒，串口均为 0 字节，无法由此确定内核停在哪条指令。原始设备树指向 Broadcom Greyhound2 GH2/RG3，内核 4.4.39-svn147799 启用 XGS iProc、关闭 `ARCH_VIRT` 和 PL011。QEMU 的 [机型列表](environment.txt) 中没有对应板型。硬件和串口不匹配很可能导致无输出。原始记录位于 `original/`、`R2/original/`。
3. **替代内核对照。** 服务器现有的 armmp 内核是小端。在任务目录中用 Clang 21.1.8 和 GNU ARM ld 2.44 构建 Linux 6.12.123 BE8，启用 PL011、32 位时间系统调用、VirtIO、MTD、JFFS2、UBI 和 UBIFS。采用 TCG、Cortex-A15、单核、768 MiB。先以原始 CPIO 和 `rdinit=/init` 启动，无网卡和模拟闪存。两版均执行原始 `/init`，出现 `/ #`，同时报闪存缺失和板级初始化失败。最终内核复核日志见 [R1](baseline/console.log) 和 [R2](R2/baseline/console.log) 第 77–122 行。
4. **带闪存与网络的主测。** 在原始 CPIO 末尾追加单独的 `/lab` 采集归档，`/lab/start` 在客户机准备 `/dev/mtd4`，启动后台采集进程，然后 `exec /init`。原始 `/init → bin/busybox`、`/etc/inittab`、`/etc/init.sh`、`/etc/profile`、`nos` 和 `nos_console` 均未替换。64 MiB 内存 MTD 按实验需要分为 1、1、2、16、44 MiB，分区尺寸不代表真机。空卷第一次挂载出现 `No such device`，原脚本随后在虚拟闪存上格式化并建卷。第 127、167–168 行确认 `/mnt/flash` 和 `/mnt/nandflash` 分别以 JFFS2、UBIFS 读写挂载。没有映射宿主磁盘或物理闪存。
5. **业务初始化。** 两版主测串口第 118–150 行均显示原厂内核模块的 `vermagic` 为 `4.4.39-svn147799 SMP preempt mod_unload ARMv7 p2v8`，当前内核要求 `6.12.123 mod_unload ARMv7 p2v8`。两项 BDE、保留内存、中断、GPIO、CPLD 驱动均因 `invalid module format` 加载失败。设备文件存在也无法提供这些硬件功能。两版程序随后均报告板级初始化错误和信号 11。R1 原文如下，R2 对应的线程号为 117。

```text
cpld init error!
cpld init fail:-1!
mknod: /dev/intdrv: File exists
bsp_int_init fail!
bsp interrupt init fail:-1!
i2c init fail:-1!
reserved ram open fail!
reserved ram init fail:-1!
recv signal 11, tid 116
```

信号出现后，`nos` 仍有两个线程，采样时主线程状态均为 `S (sleeping)`。未观察到程序完成管理服务初始化。无采集脚本的对照组也出现相同硬件错误。当前证据支持板级驱动和设备依赖阻塞启动，无法单凭这些日志将信号 11 归因于某一个驱动。要进一步验证完整业务启动，需要匹配的 Broadcom 板级环境、驱动支持或对应硬件。

## 复现和清理

在有相同 SSH 配置的客户端执行

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-25/out/commands.sh'
```

[commands.sh](commands.sh) 顺序执行解包、工具探测、原厂内核尝试、替代内核对照和主测。默认核对并复用 [virt-be.zImage](virt-be.zImage)，新结果进入 `out/replay-*/`，动态宿主端口以该次 `run.json` 为准。设置 `REBUILD_KERNEL=1` 可重新构建，届时需联网获取 Linux 源码与 Debian 的 flex、ARM binutils 和 libsframe1。下载地址、SHA-256、配置与编译命令见 `prepare-kernel.sh`、`virt-be.fragment` 和 `build-kernel.sh`。工具包只在 `_work/` 内展开。系统现有工具和内核文件均保留原状。

- `boot-vm.py` 使用独占锁串行运行。每次的 `qemu.cmd` 为实际启动参数，`run.json` 记录时间、PID、停止原因和返回值。`qemu.log` 的信号 15 来自采集结束时主动终止 VM。程序等待对应子进程退出，未停止其他任务。
- `early-observer/` 保留早期调试记录。当时内核缺少 `CONFIG_COMPAT_32BIT_TIME`，首次采集过早，`nos` 仍在解压，出现 `Text file busy`。补齐内核选项并等待解压完成后重新测量。`jffs2-only/` 保留 R1 只设置 JFFS2 的中间结果。两者均未计入主测。初次精简源码时缺失的构建文件已补齐，早期错误见 `kernel-build.*.log`，最终编译见 `kernel-build.log`。
- `netstat.txt`、`system.txt`、`dmesg.log` 按串口分隔标记逐字节提取，已同 `console.log` 核对。`probes.txt` 原样合并 curl 标准输出和错误。进程检查运行 `pgrep -a qemu-system`，只保留带本任务名称的行，空文件表示无匹配。最终清理记录见 [cleanup.txt](cleanup.txt) 和 `qemu.final.txt`。
