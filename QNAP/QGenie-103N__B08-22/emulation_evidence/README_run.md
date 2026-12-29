# B08-22 · QGenie 恢复镜像 QEMU 仿真

**已启动至恢复模式，Web 主页可用。** 在清华服务器 Tsinghua 上运行 QEMU 全系统仿真。使用 Debian Malta 内核、PCnet 网卡和内存 NVRAM，运行样本原有的启动脚本及程序。原机 MT7620 内核未能在该板型上启动。原厂说明明确此镜像仅提供基础恢复功能。

## 关键结果

主记录取自 `auto/`，这一轮没有手动启动服务，也没有代替固件写入就绪标志。时间均为服务器当地时间 UTC+8。

| 检查项 | 观测与证据 |
| --- | --- |
| 冷启动 | 2026-12-28 19:17:44 启动，19:18:26 发起请求，19:18:37 结束。见 `run.json` |
| 启动路径 | `/init` 执行 `/etc/preinit`，由其执行 `/sbin/init`。PID 1 指向原厂 BusyBox 1.11.2。`/etc/inittab` 调用 `rcS R boot`，其中包含 `R12httpd` 和 `R99done`。见 `boot-path.txt` 及 `console.log` 第 474–490 行 |
| 就绪依据 | 固件 `R99done` 写入 `sysstat=ready`。观察程序仅轮询该值和 `pidof httpd`。来宾运行约 39.63 秒时已就绪，HTTP 请求后约 10 秒仍就绪，同一 httpd 进程 PID 1004 仍在。见 `state.txt`、`post-state.txt` |
| 网络 | 来宾 `eth0 192.168.60.1/24`，回环转发 `127.0.0.1:35457 → 192.168.60.1:80`。QEMU 用户网络设置 `restrict=on`，未接入宿主网桥。只转发了 Web 端口，测试结束已关闭 |
| HTTP | curl 退出码 0，`GET /` 携带 `Host: 192.168.60.1`，返回 `HTTP/1.1 200 OK`、`Server: EZPacket Web Server`，标题为 `Recovery Mode`。含头 5,589 字节，HTML 正文 5,390 字节。见 `probes.txt` 和 `curl.stderr` |
| 时间差 | 固件的 `/etc/init.d/boot` 设置来宾时钟至 2011-01-01，故响应 Date 与实测时间不同 |

### 来宾服务

| 协议和地址 | 进程与证据 |
| --- | --- |
| TCP `0.0.0.0:80` | `/usr/sbin/httpd -p 80 -d /www`，已验证主页 |
| TCP `192.168.60.1:23` | `telnetd`，仅观察到监听 |
| TCP `[::]:8123` | `dropbear -p 8123`，`/proc/net/tcp6` 本地端口 1FBB、状态 0A |
| TCP/UDP `0.0.0.0:53` 和 `[::]:53` | `dnsmasq`，DNS |
| UDP `0.0.0.0:67` | `dnsmasq`，DHCP |

来宾的 BusyBox `netstat -lntu` 此次只显示 IPv4，见 `netstat.txt` 和 `post-netstat.txt`。IPv6 记录来自同次采集的 `state.txt` 和 `post-state.txt` 中的内核套接字表。宿主机仅对本轮转发端口执行 `ss -lntp`，见 `host-ss.txt`。未向上述其他服务发请求。另有 `udevd`、`syslog-ng` 和日志进程。未观察到独立运行的 `upgraded` 进程。

### 与升级兼容性相关的观测

只请求了主页。页面的表单默认写作 `apply.cgi`，点击升级时页面脚本将目标改为 `upgrade.cgi`，文件字段为 `binfile`。页面脚本检查文件名以 `.bin` 结尾，但 ZIP 内文件及配套说明使用 `QGenie_Recovery.bix`。这两个扩展名的差异值得核对，说明中的设备恢复界面与本次启动后界面可能处于不同阶段。见 `probes.txt` 第 63–76、113–124 行及 `boot-path.txt`。未运行浏览器脚本、提交表单、上传、刷写或验证升级结果。

## 解包与启动记录

- `sample.fw` 是 ZIP，含 `Recovery_Instruction.pdf` 与 5,177,344 字节的 `QGenie_Recovery.bix`。uImage 头及数据 CRC32 均匹配。内核为 LZMA，解压后 4,127,404 字节。SquashFS 4.0 从 `0x1D0000`（1,900,544）开始，gzip，小端。见 `layout.txt` 和 `kernel-info.txt`。
- `unsquashfs` 创建 621 个文件、75 个目录、196 条符号链接。非特权用户无法在宿主机创建设备节点 `dev/console`，工具退出码 2。错误原文见 `unpack.log`。以 `squashfs.list` 中的 5:1 写入 newc 元数据，在来宾提供控制台。未在宿主机执行固件中的二进制。
- BusyBox、init、httpd、upgraded、nvram 均为 ELF32 小端 MIPS32 o32，解释器为 `/lib/ld-uClibc.so.0`。文件树和逐程序 `file`、`readelf -h` 输出见 `layout.txt`。

| 阶段 | 实测结果和原始日志 |
| --- | --- |
| 指定探测工具 | 识别 `mipsel / uClibc / nvram / /usr/sbin/httpd`。进程退出码为 0，但 `outcome=BootFail`、`ok=false`。`host_port=53229`，约 35.182 秒，`no TCP listener on guest port 80`，请求报 `ConnectionResetError: [Errno 104] Connection reset by peer`。见 `boot.log`、`boot.json`、`boot.exit`。工具配置的另外两条转发不能证明 443 或 8080 有服务 |
| 原厂内核 | `-kernel` 直接加载 .bix 报 `The image is not ELF`。按头部地址为解压内核封装 ELF 后报 `Some ROM regions are overlapping`，与 Malta PROM 物理地址区间 0x2000–0x3040 冲突。确认该区段全零后用两个加载段留出 PROM，15 秒超时退出 124，两个串口均为 0 字节。见 `uimage.*`、`vendor.*`、`split.*` |
| Malta 内核和原厂根文件系统 | `firmware/` 中可见原厂 init 及 Dropbear 的 TCP6 22 监听。固件报告 `/dev/nvram: No such device or address`，旧版 insmod 加载网卡失败，手动启动 httpd 后收到 SIGSEGV，退出 139。转发 35395 上 curl 退出 28，收到 0 字节。见该目录 `console.log` 第 1469–1585 行、`state.txt` 和 `curl.stderr` |
| 加载网卡并提供内存 NVRAM | `volatile/` 中 httpd 已监听，回环 57599 返回 200。观察程序重试服务脚本时 rcS 也在启动，脚本记录 `Killed` 和退出 137。无法据此独立确认自动启动，故另做无干预冷启动 |
| 无手动启动服务的复验 | `auto/` 等待固件自行完成启动后才查询 HTTP，结果见上表和 `result.json`。顶层 `console.log`、`dmesg.txt`、`ttyS1.log`、`probes.txt`、`netstat.txt` 等均为该轮原始记录的副本。末尾 QEMU 的 SIGTERM 来自采集器完成采集后的关闭动作 |

## 仿真条件与限制

QEMU 10.2.1 的 `qemu-system-mipsel -machine help` 仅列出 malta 和 none。原内核包含 Ralink、MT7620、串口 ttyS1、根设备 /dev/mtdblock5 的标记。没有取得原厂内核执行到哪一条指令的证据。板型、外设和闪存布局差异是不能确认整机原样启动的主要限制。

- 使用 Malta、24Kf、256 MiB、`~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta` 和匹配的 mii、pcnet32 模块。以 newc initramfs 从内存启动，根文件系统含原厂文件及少量观察和硬件适配文件。未挂接物理闪存或宿主目录。
- `init-nv.sh` 启动服务器项目里的 guest_busd，利用原有的 MIPS 小端 NVRAM 适配库，将套接字移至来宾 `/lab/nvram_socket` 以免被 /tmp 挂载覆盖，增加 nvram_fset 到内存写入操作的映射。通过 LD_PRELOAD 使用该库，未修改样本、固件程序或原厂 rc 脚本。配置由固件启动过程初始化，关机即丢弃。
- `observe-auto.sh` 通过 guest_busd 加载网卡模块，按随附说明配置来宾地址，采集进程、路由、套接字和内核日志。MTD、GPIO、I²C、硬件交换机、原无线网卡及部分固件模块仍无法正常工作。原文包括 `Could not open mtd device: rootfs`、`Error whilst opening /dev/gpio, wait a while and do again`、`interface ra0 does not exist!`。就绪标志及 Web 响应仅说明恢复模式用户态可用，无法据此判断硬件、持久化或完整升级流程。
- 原始日志中固件自身的 `nvram upgrade` 属于启动过程，未向 Web 界面发出升级操作。首轮工具的结果单独保存在 `boot.json`，最终成功结果保存在 `result.json`。

## 复现与核验

从客户端调用已复测的自动启动流程，所有仿真仍在远程执行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-22/out/commands.sh auto'
```

省略 `auto` 可依次重放首轮工具、原厂内核尝试、两轮诊断及最后的自动启动。全流程各阶段已分步运行，保存脚本后另行端到端复测了 `auto`。脚本使用当前目录内的 `sample.fw`、`emu_boot_probe.py`，以及服务器上原有的 iotverify、QEMU、Go、Clang/LLD、IotAgentQemu 项目和内核。实际命令与参数见 `commands.sh`、`build.py`、`run_vm.py` 和各轮 `run.json`。脚本要求没有遗留的 `_work/`，按顺序启动和关闭虚拟机，重放输出写入新建的 `out/replay-时间戳-进程号/`。端口动态分配，表内所列均为历史值。

2026-12-28 19:19:20 从样本重新生成 initramfs，复测经 127.0.0.1:56989 收到 200，状态仍为 ready。两次无手动启动服务的 HTML 正文逐字节相同。见 `replay-test.log`、`replay-20261228-191913-1985276/result.json` 与 `verification.txt`。

`sample.fw` 前后 SHA-256 均为 `ce54d0e819eb6410a80674b63f55ce652db8cf33c9689e2150499750c57d0222`。已删除 `_work/`。结束时使用 `pgrep -a qemu-system` 并按本任务的绝对路径核对，匹配项为空，见 `qemu.after` 和 `verification.txt`。共享服务器上的其他 QEMU 进程未操作。
