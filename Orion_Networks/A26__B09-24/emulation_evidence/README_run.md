# Orion A26 7.0.3.5(R0203.0032) 固件启动记录

**部分启动。** 服务器上的 QEMU Malta 4.19 内核可以运行固件原有的 BusyBox、初始化脚本和登录 shell。交换机主程序 `nos` 报中断和保留内存初始化失败，收到信号 11 后仍留在进程表中。四次套接字采样均为空，两次 HTTP 请求都没有收到响应。当前环境尚不能做 Web 界面或升级流程的兼容性测试。

本次在 `ssh -o BatchMode=yes Tsinghua` 登录的 Linux 服务器 `manakaao` 上执行。工作目录为 `~/lab_runs/B09-24`，日志时间使用服务器时区 UTC+08。QEMU 进程运行于 2026-12-29 03:51:20 至 03:55:45，详见 [timeline.tsv](timeline.tsv)。每轮等待本任务的上一进程退出，其他任务不受影响。

## 样本和启动链

- 原始文件 `sample.fw` 共 6,880,463 字节，SHA-256 为 `36e423bfa93f890e8d0eecb76a5870f024d48677c471b609176f2eaa37b8084d`。ZIP 中含 NOS 镜像、单独的 boot ROM、更新记录和校验文件。实验直接启动内核，未运行 boot ROM。
- `*_nos.img` 的 0x100 处是 uImage 头，头与数据 CRC32 校验均通过。从 0x140 解压 LZMA 得到 8,228,436 字节，内核版本串为 Linux 2.6.21.1。该数据的 0x22b000 处是 gzip 压缩的 newc initramfs，共 8,886,784 字节、211 项。解析记录见 [layout.txt](layout.txt)、[kernel-binwalk.txt](kernel-binwalk.txt) 和 [cpio.txt](cpio.txt)。
- 服务器非特权目录解包时跳过 `dev/*`，保留 cpio 原始清单。QEMU 直接使用含设备节点的原始 cpio。将 `nos.lzma` 另行解压用于架构检查，`nos` 和 `nos_console` 均为 ELF32 大端 MIPS-II、o32、动态链接，解释器为 `/lib/ld.so.1`。主程序长度 22,879,802 字节，入口为 `0x5ffee0`。
- `/init` 指向 BusyBox 1.19.3。`/etc/inittab` 先运行 `/etc/init.sh` 创建设备节点、挂载、解压主程序和模块、加载驱动，再由登录 shell 的 `/etc/profile` 启动 `./nos` 和 `./nos_console`。脚本原文见 layout.txt。

## 指定工具

先在 `~/IotAgentQemu` 运行以下命令，参数帮助见 [tool-help.txt](tool-help.txt)。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-24/emu_boot_probe.py \
  --rootfs ~/lab_runs/B09-24/_work/rootfs --probe "GET /" \
  --json ~/lab_runs/B09-24/out/boot.json > ~/lab_runs/B09-24/out/boot.log 2>&1
```

[boot.log](boot.log) 显示 `mipseb`、glibc、`supported_by_substrate=true`、`web_daemon=""` 和 `NoWebDaemon`。工具退出码为 1，在启动 QEMU、分配 host_port 和发出请求前结束。此分支仅打印 JSON，校验格式后将 boot.log 原样复制为 [boot.json](boot.json)。该结果只说明工具未匹配到独立 Web 守护程序。后续手工实验另记。

## 六轮全系统尝试

使用 `qemu-system-mips` 10.2.1、Malta、24Kf。下表的时长为服务器实测。每轮命令、PID、停止时间及退出状态见对应的 `*vm.log`，QEMU 标准错误见 `*qemu.stderr`。观察结束由运行器终止 QEMU，退出码 0 仅表示 QEMU 正常退出。

| 轮次 | 时长 | 运行方式与结果 |
| --- | ---: | --- |
| native | 0.25 s | 按 uImage 的加载地址 0x80001000 和入口 0x80210000 封装 ELF，载荷不变。物理区间 0x1000–0x7d9e54 与 Malta PROM 的 0x2000–0x3040 重叠。QEMU 拒绝加载，见 [native-qemu.stderr](native-qemu.stderr)。 |
| stock | 36.09 s | 服务器大端 `vmlinux-4.19.0-21-4kc-malta` 配原始 cpio，无网卡。执行到 `/init` 和 BusyBox 的 `/ #`，原厂模块加载失败，见 [stock-console.log](stock-console.log)。 |
| raw | 10.03 s | 以空 BIOS 和 QEMU loader 将原始内核装入物理地址 0x1000，CPU 从 uImage 入口执行。串口无输出，第一次寄存器采样超时，后两次见 [raw-registers.txt](raw-registers.txt)。 |
| rawlong | 42.10 s | 延长直接加载观察时间，三个串口文件均为 0 字节。五次采样均有 `EPC 0x8007e624`，见 [rawlong-registers.txt](rawlong-registers.txt)。无证据表明已到达用户空间。 |
| observe | 45.14 s | 4.19 内核，原始 cpio 后追加小型 cpio，在原厂 init.sh 之后插入网卡和观测脚本，保留登录 shell 及 profile。PID 93 的 `nos` 收到信号 11，之后两次 ps 均为 S。见 [console.log](console.log) 第 133–145、154–199、200–317 行。 |
| check | 95.18 s | 独立复核，保留 init.sh 和网卡配置，由观测脚本直接启动 `./nos`，省略登录 shell 和 nos_console。PID 88 与报错的 tid 一致。两次状态均为 `S (sleeping)`，主线程 `wchan=sys_rt_sigtimedwait`，最后采样时来宾已运行 91.75 秒。见 [check-console.log](check-console.log)。 |

## 阻塞点

本机型的 2.6.21.1 模块与 4.19 Malta 内核的版本、配置及 MIPS ISA 标记不同。内核拒绝了 `linux-kernel-bde`、`linux-user-bde`、`reserved_ram_kernel`、`interrupt_kernel`。创建相应的设备节点无法提供驱动功能。串口原文节选如下。

```text
mount: mounting /dev/ftla1 on /mnt/flash0 failed: No such device
mount: mounting /dev/ftlb1 on /mnt/flash failed: No such device
insmod: can't insert '/lib/modules/linux-kernel-bde.ko': invalid module format
mknod: /dev/intdrv: File exists
bsp_int_init fail!
bsp interrupt init fail!
reserved ram open fail!
reserved ram init fail!
recv signal 11, tid 93
```

固件内核中有 Broadcom、BCM95836 计时器相关字符串。服务器的该 QEMU 可选机型只有 malta 和 none，现有环境无法复现原板启动状态、交换芯片、保留内存、板级中断与闪存设备。日志支持板级依赖未满足这一判断，无法仅凭当前记录确定触发信号 11 的具体操作。后续需要与该板匹配的模拟平台或实机，且需能提供与固件相符的驱动和闪存内容。

## 网络与 HTTP

两轮都在受限的 QEMU 用户网络中运行。来宾的 `lo` 为 127.0.0.1，新增 PCnet 的 `eth0` 为 10.0.2.15/24，链路已启用。下表中的服务器端口仅由 QEMU 绑定于回环，均已释放。请求仅为 `GET /`，Host 头沿用工具的 192.168.0.1。未发起登录或升级操作。

| 轮次 | 来宾采样时间（启动后秒） | 服务器到来宾的 TCP 转发 | 结果 |
| --- | --- | --- | --- |
| observe | 17.53、35.87 | 127.0.0.1:59857 → 10.0.2.15:80 | curl 56，连接重置，0 字节 |
| check | 14.73、91.75 | 127.0.0.1:44563 → 10.0.2.15:80 | curl 56，连接重置，0 字节 |

- 来宾 BusyBox 输出 `netstat: applet not found`，也没有 ss。两份串口日志保留了 `/proc/net/{tcp,tcp6,udp,udp6}` 原始表。四次采样均只有表头。[guest_ss.py](guest_ss.py) 使用独立 PROC_ROOT，让服务器上的 `ss -lnut` 离线读取这些快照，结果见 [netstat.txt](netstat.txt) 和 [check-netstat.txt](check-netstat.txt)。
- 服务器实时 `ss -lntp` 只查询所分配的转发端口，启动期间和停止后的原文见 [host-ss.txt](host-ss.txt) 和 [check-host-ss.txt](check-host-ss.txt)。
- curl 原始诊断见 [probes.txt](probes.txt) 和 [check-probes.txt](check-probes.txt)，两次都返回 `curl: (56) Recv failure: Connection reset by peer`。包含响应头与正文的标准输出分别为 `http.raw` 和 `check-http.raw`，均为空，未收到 HTTP 状态行。未观察到可用的 Web 页面或升级接口。

## 复现与清理

从本地执行 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-24/out/commands.sh'`。脚本会先核验样本，使用同一服务器已有的内核、模块与工具。为保留本次记录，复跑结果放在 `out/replay-XXXXXX/out/`，端口和 PID 动态分配。辅助文件为 `wrap_kernel.py`、`run_vm.py`、`guest.sh` 和 `guest_ss.py`。两份 `*-inittab.txt` 记录了观测时覆盖的启动配置。未修改原始固件或厂商二进制文件。

本次已检查 [commands.sh](commands.sh) 及 guest.sh 的语法，复核解包、工具早退和套接字快照解析。各轮 QEMU 实际命令见运行日志。[cleanup.log](cleanup.log) 记录了 `pgrep -a qemu-system` 筛选结果、样本校验与工作目录清理。本任务没有遗留 QEMU，服务器上的无关任务未作处理。
