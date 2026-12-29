# B09-01 固件全系统仿真记录

**结果为部分启动。** 最终一轮使用 QEMU ARM 整机、替代内核和样本的用户空间。原厂 init 进入运行级别 3，自动拉起 WTI TSM 8.13 主程序并配置网络。主程序持续运行至最后一次进程采样。串口明确提示 `Not in full running mode, skip saving configuration to flash`。这次仿真可复查启动过程和未认证访问，无法据此确认登录后的管理页、配置持久化和升级流程。

### 最终轮次 uart

| 项目 | 观察结果 |
| --- | --- |
| 来宾网卡 | eth0 由固件设置为 192.168.168.168/24，eth1 接隔离 hub，lo 为 127.0.0.1 |
| 原厂自动启动 | /bin/server 持续运行。sshd 监听 0.0.0.0:22 和 :::22，未转发 SSH，未发起连接 |
| Web | 自动启动观察期约 62 秒内未见 Web 监听。单独启动固件 Apache 2.4.68 并补充 Listen 80 后，lt-httpd 监听 :::80 |
| 实际 HTTP 请求 | 远端 127.0.0.1:60329 → 来宾 192.168.168.168:80。GET / 返回 HTTP/1.1 401 Unauthorized，Basic realm 为 WTI Device Site，正文 700 字节 |
| 其他端口 | 预留的 127.0.0.1:55551 → 来宾 443 未见服务监听，未发起 TLS 请求。未见 UDP 监听 |
| 尚缺设备 | AM335x 的实际 GPMC 外设、MTD/UBI、持久化分区、看门狗和 USB 外设。还有 iptables 表和内核模块缺失的日志 |

优先查看顶层 `console.log`、`guest.log`、`netstat.txt` 和 `probes.txt`，均与 `uart/` 下原始文件相同。终轮未经拼接的 HTTP 回包在 `uart/final-80.http`。本次转发端口仅在对应 VM 运行期间有效。

## 样本和工具

所有操作都在 `ssh -o BatchMode=yes Tsinghua` 连接的 `manakaao` 上完成。目录为 `~/lab_runs/B09-01`。记录按服务器 UTC 时间排列，串口里应用自身的时间有时为 PST。远端 Python 为 3.11.18，QEMU 为 10.2.1。

- `sample.fw` 共 39,816,411 字节。U-Boot 多文件镜像名为 `wti3352_tsm`，头部和载荷 CRC 均匹配。镜像标记的载荷之后还有 112 字节，未用来构建根文件系统。原样本 SHA-256 见 `sample.sha256`。
- 依组件长度表和 4 字节对齐分割。偏移 80 为 gzip zImage，6,043,040 为 gzip ramdisk，39,750,916 为 DTB。解压得到 256 MiB ext2 文件系统，DTB 标识 `ti,am335x-evm`。`layout.txt` 收录 7z 直接读取的 ext2 清单、解包副本的符号链接和 6 个主程序的 file、readelf 输出。主程序 `/bin/server` 为 ELF32 小端 ARM EABI5，soft-float，解释器 `/lib/ld-linux.so.3`。
- 在 `~/IotAgentQemu` 调用指定 Python 和 `emu_boot_probe.py`，只传入 `GET /`。识别出 armel、glibc、bus_mode none，返回 `NoWebDaemon`，退出码 1。这一步没有启动 VM，也没有 host_port 或 HTTP 结果。探测器候选名未覆盖本样本的 `/bin/lt-httpd`。此分支在写入 --json 前返回，故 `boot.json` 是经 JSON 校验后逐字节复制的 `boot.log`，未添加字段。各轮实际转发端口在相应的 `run.json` 中。

## 系统和硬件边界

`kernel-check.txt` 记录了从固件 zImage 内嵌配置读出的 5.4.0-g9eec79ed5、OMAP 支持和未启用的 ARCH_VIRT、VIRTIO_MMIO、VIRTIO_NET。可用的 QEMU 板型中没有 AM335x EVM。因此从 QEMU 直接引导现有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，使用 ARM virt、Cortex-A15、2 核、768 MiB、TCG。没有执行实机 U-Boot、原厂内核或原厂 DTB 引导链。

用只读 debugfs rdump 解包。非特权用户不能恢复原属主，原始警告在 `extract.log`。首次打包遇到不可读文件，详见 `build-permission.log`。只为解包副本的目录补充了属主访问权限，为两份不可读文件补充了属主读权限，名单见 `host-read-fix.txt`。重打包从 7z 的 ext2 清单恢复 UID、GID 和模式位，校验 3,722 个普通文件的大小，保留 342 个符号链接及两个 FIFO。未复原硬链接关系。76 个静态块或字符设备由来宾 devtmpfs 和初始 console 代替。镜像只有 RAM 后端，没有直通宿主设备、物理闪存或共享目录。

`/lab/init` 用固件自身的静态 BusyBox 挂载虚拟文件系统，加载匹配替代内核的 VirtIO 等模块，配置网络，另起诊断脚本后 exec 到原厂 `/sbin/init`。PID 1 为固件 SysV init 2.88。原厂启动脚本、程序和认证配置保持原样。每轮从新建的 initramfs 启动，无跨轮状态。第一轮因预挂载 /dev/shm 出现兼容绑定警告，后续轮次改为创建 /run/shm 并交给 SysV 挂载。

网络使用 QEMU user 模式，`restrict=on`，IPv6 转发关闭。前六轮 eth0 的实验初始地址为 `192.168.76.10/24`，最终 uart 轮由固件自行配置，eth1 连接隔离的虚拟 hub，lo 为 `127.0.0.1`。QEMU 的 hub 未连接宿主网络警告符合该设置。转发只绑定清华服务器的 `127.0.0.1`。每轮为来宾 80 和 443 各预留一个动态转发端口，是否实际监听以该轮来宾 `/bin/netstat -lntup` 为准。curl 禁用代理，不携带凭据，不跟随重定向，只访问根路径。

## 逐轮记录

1. **sysv**。原厂启动基线。日志出现 `INIT: Entering runlevel: 3`。进程有 cron、klogd、syslogd 和 udevd。`/etc/rc3.d/S99rmnologin` 尝试启动看门狗、挂载 NAND、访问串口和检测开关。原文包括 `Failed to open /dev/watchdog: No such file or directory`、`ubiattach: error!: UBI is not present in the system` 和 `mount: /flash2: unknown filesystem type 'ubifs'.`。启动脚本执行 detectsw 后进入 /bin/login 分支，控制台停在 `login:`。未输入任何登录信息。三次快照都没有 TCP/UDP 监听。两次通过 36545 的 GET 均为 `curl: (56) Recv failure: Connection reset by peer`。
2. **services**。在出现 login 后另行启动固件主程序，保持原登录进程。输出 `WTI-1 /flash is_mounted: (0)` 和 `Cannot access MTD device /dev/mtd6: No such file or directory`。随后 SysV 切换到运行级别 0，出现 `reboot: Restarting system`。QEMU 因 -no-reboot 退出，未走到 Web 启动步骤。此轮 hvc0 尚未就绪，诊断原文也写入了 console.log，guest.log 为空。
3. **volatile**。增加两个 64 MiB tmpfs 分别挂在 /flash、/flash2。主程序报告挂载成功。随后出现 `Memory map failure in map_gpmc_registers(): errno = 1`、`TSM Version 8.13`、`Segmentation fault` 和退出码 139。该顺序支持硬件环境不完整的判断，无法仅凭这些日志断定崩溃的精确原因。原厂 `/etc/init.d/webs start` 报 `no listening sockets available, shutting down`、`AH00015: Unable to open logs`。配置检查为 `Syntax OK`，但配置里的 Listen 行均被注释。仅在启动参数中加入 `/bin/lt-httpd -C 'Listen 80'` 后，来宾 TCP 80 开始监听，PID 922。宿主 58629 两次 GET 均返回 HTTP 401，Apache 访问日志也记录了两次 401。
4. **registers**。在来宾 devtmpfs 内创建初值为零的稀疏文件并绑定到来宾 /dev/mem，给缺失的 MMIO 提供内存占位。主程序打印 `GPMC_CONFIG1_0 Register = (0x00000000)` 和 `*** "EXIT" jumper ON ***`，返回 0，未常驻。单独加 Listen 启动的 lt-httpd 为 PID 952，宿主 57555 两次 GET 仍返回 401。
5. **gpio**。按 DTB 中 4 个 GPIO 页面的位置，分别初始化为 0xff，将整页作为输入上拉的粗略近似。主服务仍显示 `"EXIT" jumper ON` 并返回 0。单独启动的 Web 服务 PID 965，在宿主 43675 两次得到 HTTP 401。
6. **bus**。保留 GPIO 设置，按 `board-dtb.txt` 的 gpmc ranges 将 CS1、CS2、CS3 三个连续 16 MiB 外设窗口以 0xff 初始化。仅向来宾内存占位文件写入初值，不涉及 NAND。此次出现 `After rmnologin2`，原厂脚本自动启动了 /bin/server，PID 897 一直出现在后续快照中。系统进入 system_init，eth0 改为 `192.168.168.168/24`，sshd 自动监听 TCP 22。原转发地址失效时一次 curl 超时，诊断脚本随后补回 `192.168.76.10` 别名。独立启动 lt-httpd 加 Listen 后，PID 1172 监听 TCP 80，宿主 37385 的两次 GET 返回带 700 字节错误页的 401。此轮反复出现 `GetDCD() failed` 和 `Set Attr problem in install`，见 bus/console.log。
7. **uart-slot0**。首次尝试加入 PCI 串口时，QEMU 报 `Unsupported PCI slot 0 for standard hotplug controller. Valid slots are between 1 and 31.`，退出码 1，内核未启动。保留原始命令、错误和时间。复现脚本已改为显式指定插槽 1 至 5，不重复失败的设备配置。
8. **uart**。在 bus 基础上给 QEMU 增加 PCI 桥和 5 个 pci-serial，后端均为 null，不接宿主串口。内核识别到 ttyS0 至 ttyS4，均为 16550A。上一轮反复出现的 GetDCD 错误在此轮消失。只将 eth0 置为 up，未为其指定 IPv4 地址或添加别名。固件自行设置为 `192.168.168.168/24`，QEMU 网段和转发目标随之调整。SysV 自行启动 `/bin/server`，PID 897。 固件运行约 62 秒后 native 快照仍只见 22 监听，前 3 次 curl 均收到连接重置。诊断脚本此时单独执行 `/bin/lt-httpd -C 'Listen 80'`，保留认证配置。final 快照可见 sshd PID 1078 和 lt-httpd PID 1162。curl 收到 1,037 字节的完整响应，退出码 0，HTTP 状态码 401。

可对照 `console.log` 第 181–189 行的串口识别、第 310 行的运行级别、第 406 行的启动分支、第 538–546 行的版本和初始化、第 618 行的持久化限制及第 631 行的地址设置。来宾的 `guest.log` 中有脚本介入前后的采样标记。只有先后顺序和运行现象得到验证，不能从内存占位的效果推断实机跳线状态或真实寄存器语义。

## 日志和复现

- `layout.txt`、`startup.txt`、`kernel-check.txt`、`board-dtb.txt` 分别记录文件和 ELF 布局、启动脚本相关行与工具哈希、内核兼容性、设备树 GPIO 和 GPMC 地址范围。设备树只说明映射关系，未提供真实板卡的输入电平或外设状态。MMIO 稀疏文件不实现时序、中断、UART、GPIO 或 NAND 控制器逻辑。
- 每轮独立保存 `qemu.cmd`、`qemu.log`、`console.log`、`guest.log`、`netstat.txt`、`probes.txt` 和 `run.json`。console.log 为 ttyAMA0 原始串口和内核日志，guest.log 为虚拟串口采集的进程、网卡、监听端口和服务输出。netstat.txt 按阶段截取原始监听表。每次 curl 的 stdout 与 stderr 单独保留在 `阶段-端口.http`、`阶段-端口.stderr` 中，0 字节代表对应流无输出。probes.txt 按时间合并命令、两个输出流和返回码。curl 的返回码 0 只说明 HTTP 传输成功。脚本看到 `=== DONE ===` 后结束本轮 QEMU，故 qemu.log 可能有收到信号 15 的正常结束记录。各轮没有并行运行。
- `commands.sh` 用于按同样步骤复现，调用同目录下的 `build_initramfs.py`、`run_qemu.py` 和每轮的两个 guest 脚本。重放前检查样本哈希，若已存在 _work 则停止以保护现有文件。新日志写入 `out/replay.*`，端口和 PID 动态分配。直接重放旧 qemu.cmd 会缺少清理掉的 initramfs，需用 commands.sh 重建。每轮设有超时，sysv 至 registers 为 110 秒，gpio 和 bus 为 145 秒，uart 为 210 秒。
- 在本机用下列命令通过 SSH 复现，可把最后的 `all` 换成单个轮次目录名。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-01/out/commands.sh all'
```

对本次归档可在实验目录执行 `python out/verify.py`。它核验运行时段无重叠、退出码、端口记录与原始日志的一致性、HTTP 长度以及样本哈希，实测结果在 `verification.txt`。此脚本用于检查本次归档，未要求重放得到相同的 PID 或端口。

清理检查见 `cleanup.txt`。只处理本任务创建的进程，保留共享服务器上的其他 VM。前后清单只记录 PID 和程序名，不收集其他任务的完整命令。没有执行登录、上传或升级，也没有写入真实闪存。
