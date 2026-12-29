# B09-26 固件全系统仿真记录

清华服务器，2026-12-29，服务器时区 UTC+08:00。所有输出位于 `~/lab_runs/B09-26/out/`。下文路径均相对该目录。

**结论**　替换为 ARMv7 大端 Linux 6.6.90 后，QEMU 全系统可以运行固件的 BusyBox、原始启动脚本和主程序 `./nos`，到达串口 shell。设备业务初始化失败，未取得 HTTP 响应。原厂内核本身仅走到早期启动。本次没有执行登录、上传或升级操作。

## 主要证据

| 运行 | 结果 | 日志 |
| --- | --- | --- |
| 指定工具 | 返回码 1，`armeb`、glibc、`web_daemon=""`、`supported_by_substrate=false`，`UnsupportedArch`。未创建 VM，无 host_port 或探测响应 | `boot.log`、`boot.exit`、`boot.json` |
| 原厂 3.6.5+，vexpress-a15 | 串口 0 字节，从来宾内核日志缓冲区读出 65 行，最后是 `sched_clock` | `original.qemu.log`、`original.console.log`、`vendor-ring.qemu.log`、`original.printk.log`、`lpj.*` |
| 6.6.90，原始 CPIO | QEMU virt 上直接运行 `/init`，出现 `/ #`。未分区的模拟闪存缺少 mtdblock2，原厂模块无法加载 | `native.console.log`、`native.vm.json` |
| 加入模拟分区和观察脚本 | 92 秒，JFFS2 挂载成功，PID 107 执行 `./nos`，串口报告信号 11。8 组来宾网络快照，4 次 GET | `console.log`、`netstat.txt`、`vm.json`、`probes.txt` |
| 从样本重新执行 commands.sh | 再现同一启动失败，PID 108，信号 11 后仍见 `S (sleeping)`，3 个线程 | `replay-20261229-040116-Wi5j9t/` 内同名文件，串口的 `LAB_NOS_STATUS` 段 |

工具的 `UnsupportedArch` 路径在写 JSON 前已返回。保留原始标准输出和错误流合并文件 `boot.log`，验证它是合法 JSON 后原样复制为 `boot.json`。自建 VM 数据另见 `vm.json` 及 `observations.json`。

## 样本和启动路径

- 样本 SHA-256 为 `ff550d802166bbaba599fdb63518754ee6886cb3195d83368df4554b0c38fe1a`。ZIP 中有 DCN-DCWS-6028 的外置配置和 `DCWS-6028-R2_7.5.3.0(R0100.0053)_nos.img`。未把外置配置灌入来宾。
- 镜像偏移 `0x100` 是 uImage，`0x140` 是 gzip 数据，数据 CRC 校验通过。解压得到 ARM Linux 3.6.5+ Image。其中 `0x387950` 为 gzip 内核配置，`0x4e6e98` 为 gzip initramfs。解压出 23,198,208 字节 newc CPIO，共 303 条目。宿主解包时跳过 dev 子项，启动时使用带原始设备节点的 CPIO。
- `layout.txt` 含归档清单、file、readelf -h/-A、加载器和库依赖。主程序来自 `nos.lzma`，解压为 67,754,582 字节的 ARMv7 ELF32 MSB，EABI5 BE8，入口 `0x58fad1`，加载器 `/lib/ld-linux.so.3`。BusyBox 与 nos_console 同为大端 ARM。原始分层扫描见 `container.txt`、`kernel.txt`、`initramfs.txt`、`firmware-layers.txt`。
- `/init -> bin/busybox` 读取 `/etc/inittab`，先执行 `/etc/init.sh` 挂载、解压和加载模块，再启动登录 shell。`/etc/profile` 中有 `./nos &` 和 `./nos_console`。启动文件原文见 `startup.txt`。未在进程快照中观察到常驻的 nos_console。

## 原厂内核与替代内核

原厂配置为 `CONFIG_ARCH_IPROC=y`、`CONFIG_MACH_HX4=y`、`CONFIG_CPU_ENDIAN_BE8=y`。QEMU 10.2.1 的机型列表未提供 iProc/HX4。选用能容纳原厂加载地址 `0x81008000` 的 vexpress-a15。第一次 QEMU 报 `no default audio driver available`，见 `vendor.qemu.log`，随后加 `-audio none` 解决。原厂串口持续为空，约 2、6、11 秒时 PC 均为 `0xc037f268`。

第二次从本次 VM 的物理内存副本提取大端 printk 记录，保留消息文本，临时内存副本随工作目录清理。日志包含 `Machine: Broadcom iProc`、`BUG: not creating mapping for 0x61402000 at 0x48002000 in user region`、`iproc_clocksource_init` 和 `sched_clock`。追加 `lpj=8000000` 复测时，来宾实际命令行仍无此参数。没有进入用户态的证据。现象与平台映射和时钟设备不匹配相符，无法凭最后一行定位单一故障指令。参见 `platform.txt`、`machines.txt` 和 `vendor-3.6.5.config`。

服务器预置 arm_virt 是小端。为此在任务目录构建 Linux 6.6.90 大端 BE8 内核。原始裸 Image 试跑 24 秒无串口输出，见 `stock.*`。将同一 Image 包装成无压缩 uImage，加载和入口均指定 `0x40008000` 后成功。使用 QEMU virt、Cortex-A15、1 vCPU、512 MiB、PL011 串口、virtio-net。未将宿主磁盘或真实闪存挂入 VM。

首次带观察脚本的记录在 `first/`，该轮 BusyBox 不支持 netstat 的 -p 参数，且 sleep 未按预期等待，采样集中在启动前期。最终内核启用了 `CONFIG_COMPAT_32BIT_TIME`、`CONFIG_HIGH_RES_TIMERS` 和 `CONFIG_UEVENT_HELPER` 等选项，使用 `netstat -lntu`。最终配置与构建信息见 `arm-virt-be8.config` 和 `built-kernel.txt`。早期编译漏选头文件的原始错误保存在 `build-missing-header.log`，补入 tools/include/tools 后编译通过。其余日志见 `build.log`、`build-compat.log`、`tiny.log` 和 `configure.log`。

## 阻塞点

在原 CPIO 后追加仅含 `/lab_early` 的归档，后台采样后由 PID 1 执行 `exec /init`。观察脚本配置 eth0，未改动固件程序、启动脚本或厂商模块。模拟 32 MiB 空白 RAM MTD 分为 1+1+30 MiB，满足原 fstab 对 `/dev/mtdblock2` 的要求。`console.log` 第 108 行确认 `/mnt/flash` 挂载了 JFFS2。分区仅用于启动实验，不能代表设备真实布局或存储内容。

`console.log` 第 251–274 行可见原始错误。两个 Broadcom BDE 模块和 reserved_ram_kernel、interrupt_kernel、gpio_kernel、cpld_kernel 共六个模块均被内核以 `invalid module format` 拒绝。内核同时报告 `.gnu.linkonce.this_module` 结构大小不匹配。设备节点存在不能证明有驱动可用。随后出现以下日志。

```text
reg_map_init fail!
cpld init error!
cpld init fail:-1!
bsp_int_init fail!
bsp interrupt init fail:-1!
i2c init fail:-1!
reserved ram open fail!
reserved ram init fail:-1!
recv signal 11, tid 107
```

信号出现后 `ps` 仍列出 `./nos`。日志支持“硬件初始化未成功”，无法据此认定进程已退出，或确认某个驱动是信号 11 的唯一原因。若要验证整机业务启动，仍需与原厂内核和板级设备兼容的运行环境。未验证 Web 功能和升级流程。

## 监听与 HTTP

网络用 QEMU user 模式，`restrict=on`，仅向服务器环回地址转发一个端口。来宾接口有 `lo`（127.0.0.1）、`eth0`（脚本设为 10.0.2.15/24，另见 IPv6 链路本地地址）、`sit0`。没有观察到 Web 服务或可用的 HTTP 接口。

| 运行 | 服务器环回地址 → 来宾 | 来宾网络采样 | GET / 的宿主侧相对秒数 | 结果 |
| --- | --- | --- | --- | --- |
| 最终内核主试验 | 127.0.0.1:42225 → 10.0.2.15:80 | 8 组，末次 81.38 s | 20、49、70、87 | 4 次 curl 56，均 0 字节 |
| 121 秒复跑 | 127.0.0.1:56009 → 10.0.2.15:80 | 10 组，末次 111.74 s | 20、49、70、87、114 | 5 次 curl 56，均 0 字节 |

每次先用 `ss -lntp` 确认环回监听进程 PID 属于这台 QEMU，再用 curl 发送 HTTP/1.1 `GET /`，Host 沿用小工具的 `192.168.0.1`。TCP 到转发器可以建立连接，之后报 `Recv failure: Connection reset by peer`。没有 HTTP 状态行、响应头或正文。原始标准输出在 `curl-*.raw`，空文件是实际结果。完整请求和错误在 `curl-*.stderr`，汇总在 `probes.txt`，宿主侧记录在 `host-ss-*.txt`。

来宾 `netstat -lntu` 与 `/proc/net/{tcp,tcp6,udp,udp6}` 均无套接字数据行。18 组快照只覆盖采样时刻。转发端口属于 QEMU，关机后失效。较早的试验用过 127.0.0.1:48779，三次请求也均被重置，未计入上表。

## 复现与清理

在发起端执行以下命令。默认路径已从原样本完整复跑，使用保留的本次构建内核 `virt-be8.uImage`，重新解包、执行指定工具、启动带状态采样的 VM 121 秒并清理。每次新建 `out/replay-*`，若已有 `_work` 会停止以避免覆盖。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-26/out/commands.sh'
```

- `--original` 在通用内核前增加原厂内核复测。`original.sh` 合并原厂监视器采样与 printk 提取，并串行复测 lpj。原始尝试的 QEMU 参数保留在各自 `*.qemu.log` 首行。
- `--build` 可选重建内核。`rebuild.sh` 用 `arm-virt-be8.config`，下载 kernel.org 的 Linux 6.6.90 源码和 Debian 的 flex、ARM binutils、libbinutils，在工作目录中核对 `deps.sha256`、解包并用服务器 Clang 21.1.8 构建。无系统安装。构建时间与版本计数可能导致重建哈希不同。实际调试用两步配置，记录在 `kernel-first.config`、`arm-virt-be8.config` 和构建日志。可选脚本由实际分步命令整理，未再次整段运行这两个可选分支。
- `virt.py` 保留 QEMU 参数和关闭逻辑。`lab_early.sh` 是主试验观察脚本，`lab_check.sh` 为复跑版本，增加状态和两次晚期采样。脚本仅向来宾 RAM 添加观察入口，PID 1 随后执行固件原始 init。默认脚本从归档重新建立虚拟机，不会恢复先前的 RAM 内容。用 `summarize.py` 可从日志重建 `observations.json`。
- 任务使用 `ssh -o BatchMode=yes Tsinghua`，命令和输出均位于远程任务目录。任一时刻本任务至多一台 VM。监视器 quit 或受控终止后均等待进程退出。宿主日志中的 signal 15 是到时关闭。原始文件校验、工作目录和进程复核见 `cleanup.txt`，仅记录本任务匹配项。其他任务的进程未操作。
