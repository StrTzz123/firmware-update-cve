# B09-02 固件全系统仿真记录

**部分启动成功。** QEMU ARM 虚拟机使用兼容内核，固件原有的 SysV init 2.88 进入了运行级别 3。原厂业务启动链停在控制台登录，未自动开放 Web 服务。手动为固件自带的 Apache 补充监听参数以后，匿名 `GET /` 收到 `HTTP/1.1 401 Unauthorized`。这验证了 HTTP 连接及认证挑战。没有提交凭据、访问登录后界面或执行固件升级。

## 运行位置和输入

- 使用 `ssh -o BatchMode=yes Tsinghua` 在远程主机 `manakaao` 操作。实验目录为 `~/lab_runs/B09-02/`，下文日志路径均相对 `out/`。时间以各次 `run.json` 记录的服务器时间（UTC+8）为准，串口中的来宾时间和 HTTP Date 可使用其他时区。
- `sample.fw` 共 39,791,879 字节，SHA-256 为 `afab933f6cf503909afff5e76d2f7b8a2216c6f0a39fb6d4e2af77b82cf13658`。`sample.txt` 保存初始哈希和文件头，`verification.txt` 保存结束复核。
- `file` 和 `binwalk` 识别出 `wti3352_vmr`。根据 U-Boot 多文件长度表解析三个分量，按 4 字节对齐，对前两项单独解 gzip。`binwalk.txt` 中位于第二项压缩数据内部的另一条签名没有作为额外分区处理。

| 分量 | 固件偏移（字节） | 存储长度 | 解包长度 |
|---|---:|---:|---:|
| zImage | 80 | 6044194 | 6078992 |
| ext2 ramdisk | 6044276 | 33682108 | 268435456 |
| 板级 DTB | 39726384 | 65383 | 65383 |

`debugfs rdump` 只读导出到 `_work/rootfs`。`layout.txt` 包含文件清单及 `file`、`readelf -h/-A` 输出。`/bin/init-arm`、`/bin/server`、`/bin/lt-httpd` 为 32 位 ARM 小端 EABI5、软浮点，使用 `/lib/ld-linux.so.3`。BusyBox 为静态 EABI4。`startup.txt` 记录启动分支、Apache 配置摘录和主程序哈希。

普通用户导出时无法还原所有者，`extract.log` 中有 4070 条修改所有者失败的警告。仅给解包副本中无法遍历的目录补了用户读和执行位，见 `traversal-fixes.txt`。初次 cpio 无法读取两个文件，见 `build.initial.log`。为副本中的 `run/crond.reboot` 与 `etc/security/pam_env.conf` 补充用户读位后重新打包成功。initramfs 统一使用 UID/GID 0，设备节点由 devtmpfs 提供，文件权限和设备行为与实机可能有差异。

## 工具与启动方式

1. 按要求设置 PATH 并阅读 `emu_boot_probe.py`。在 `~/IotAgentQemu` 按指定参数运行，退出码 1，`arch=armel`、`libc=glibc`、`outcome=NoWebDaemon`，未生成 host_port 或探测结果。该分支在实例化 VM 和写 `--json` 之前提前返回。`boot.log` 是原始输出，确认可解析后原样复制为 `boot.json`。下面的端口均由后续手动启动分配。
2. 固件 DTB 指向 TI AM335x EVM，原厂 Linux 5.4.0 的嵌入配置未启用 `CONFIG_ARCH_VIRT`、`CONFIG_VIRTIO_MMIO` 和 `CONFIG_VIRTIO_NET`。现有 QEMU 机型列表没有对应的 AM335x 板。详见 `vendor-kernel.txt`、`platform.txt`。因而没有直接使用原厂内核和 DTB。
3. QEMU 10.2.1 使用 ARM virt、Cortex-A15、TCG、2 核、768 MiB 内存和服务器已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。`/lab/init` 挂载基础文件系统、装入同版本的 VirtIO 模块、配置网卡，启动观察脚本后 exec 原有 `/sbin/init`。没有替换原有启动脚本或固件二进制。initramfs 每次从内存启动，未挂载宿主盘，也未传入真实 MTD 设备。
4. 网络使用 QEMU user 模式，`restrict=on`，只将来宾 `192.168.76.10:80` 映射到服务器回环地址。`ss` 校验转发端口属本次 QEMU 后，从服务器使用 curl 直接请求 `GET /`，Host 为 `192.168.76.10`。仅使用此路径，未测试其他 API。来宾监听以 `netstat -lntup` 为准，宿主转发存在并不代表来宾已监听。

## 分次观察

### 第一次，原始启动与 Web 服务

服务器 `127.0.0.1:55459` 转发至来宾 `eth0` 的 TCP/80。`attempt1/console.log` 第 316 行进入运行级别 3，随后可见 cron、klogd、syslogd 和 udevd。`/etc/rc3.d/S99rmnologin` 调用了看门狗程序和闪存挂载脚本。日志包含 `Failed to open /dev/watchdog`、`UBI is not present in the system`、`Cannot access MTD device /dev/mtd6`、`/dev/mtd9` 和 `/dev/mtd10` 缺失、`devmem: mmap: Operation not permitted` 等错误。根目录重挂载还遇到 `rootfs: Unknown parameter 'errors'`，后续 rc 仍继续运行。

按 `startup.txt` 所列的脚本分支，`detectsw` 返回 0 时进入 `/bin/login`，另一分支才启动 `/bin/server`。串口出现 `login:`，进程表里有 `/bin/login`，未见 `/bin/server`。没有向登录提示输入任何内容。

| 阶段 | 来宾监听及 HTTP 结果 |
|---|---|
| sysv | 未见 TCP/UDP 监听。curl 退出 56，`Connection reset by peer`，响应 0 字节。 |
| webs | `lt-httpd -t` 显示 `Syntax OK`，但直接运行 `/etc/init.d/webs` 报 `no listening sockets available, shutting down` 和 `AH00015: Unable to open logs`。仍无监听，curl 退出 56。 |
| final | 配置里的两行 Listen 均被注释。使用 `/bin/lt-httpd -C 'Listen 80' -C 'ServerName 192.168.76.10'` 后，来宾 `841/lt-httpd` 监听 `:::80`，IPv4 转发也可用。curl 退出 0，收到含响应头共 689 字节，状态 401，正文 421 字节。 |

`attempt1/console.log` 第 698、706、710 行分别显示监听、Apache 2.4.68 启动和访问日志。`attempt1/curl-final.raw` 保存原始响应，认证挑战为 `WWW-Authenticate: Basic realm="WTI Device Site"`。未更改认证配置。

### 第二次，双网卡和厂商主程序

服务器 `127.0.0.1:32929` 转发至来宾 `eth1` 的 TCP/80，`eth0` 仅接无外网的虚拟 hub。此时两块网卡均存在，原始启动仍进入登录提示，未见网络监听。匿名 GET 被重置。在原始观察之后单独启动 `/bin/server`，日志打印 `WTI-1 /flash is_mounted: (0)`、`Cannot access MTD device /dev/mtd6`、`Error: environment not initialized`，随后进入运行级别 0，`reboot: Restarting system`。`-no-reboot` 令 QEMU 退出，观察进程被停止，没有重启后的服务快照。见 `attempt2/console.log` 第 522–542 行。

### 第三次，给两个闪存目录挂载临时存储

保留第二次的网卡配置，服务器使用 `127.0.0.1:41791`。在执行 init 之前给来宾 `/flash` 和 `/flash2` 各挂载 32 MiB 的空 tmpfs。第 206–207 行可见挂载结果。该调整没有提供 NAND 分区内容、U-Boot 环境或硬件寄存器。

原始启动仍进入 `/bin/login`。单独启动主程序后，`attempt3/console.log` 第 528–532、603–605 行依次记录了以下输出。

```text
WTI-1 /flash is_mounted: (1)
Cannot access MTD device /dev/mtd6: No such file or directory
*** Memory map failure in map_gpmc_registers(): errno = 1 ***
VMR Version 4.08
/lab/observe: line 26:   842 Segmentation fault      /bin/server
[lab] /bin/server exited rc=139
```

与第二次相比，主程序通过了挂载检查并打印版本，随后退出。内核和 init 仍在运行。所有采样均未见 TCP/UDP 监听，三次 curl 退出码均为 56。实际板卡的 MTD、UBI 和 GPMC 等资源仍然缺失。仅凭上述先后顺序不能确定段错误的直接原因。当前环境可复现未认证的 Web 请求和 401 响应，尚不能据此判断完整管理界面或升级流程的兼容性。

## 复现与证据

从本机执行以下命令即可在同一台服务器上顺序重跑。脚本在 `out/replay-时间戳-进程号/` 保存新结果，端口由系统动态分配。该脚本是本次分段执行命令的整理版，含已修正的打包权限处理。各阶段和脚本语法已检查，未另外完整重跑整套脚本。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B09-02 && bash out/commands.sh'
```

- `commands.sh` 负责解包、运行探测工具、依次构建并启动三次虚拟机以及核查、清理。`build*.sh`、`guest-init.sh`、`observe.sh`、`server-check.sh` 和 `run_vm.py` 保留具体实现。
- `console.log`、`netstat.txt` 和 `probes.txt` 是第一次实验对应文件的逐字节副本。每次独立的 `attempt1/`、`attempt2/`、`attempt3/` 目录内有完整串口及内核日志、QEMU 命令和 stderr、各阶段来宾监听快照、宿主 ss 输出、curl 命令和独立的 stdout（`.raw`）与 stderr。连接被重置时原始响应文件为零字节。`netstat.txt` 取自串口中带阶段标记的原文，`probes.txt` 汇集原始输出并附分隔行。
- `run.json` 记录宿主 PID、起止时间、端口、每次请求状态、字节数与停止原因。`attempt1.log` 至 `attempt3.log` 为宿主控制脚本输出。第二、三次的 `hub 7 is not connected to host network` 是隔离辅助网卡的预期提示。
- 三次运行时间互不重叠。第一次和第三次采样完成后由控制脚本终止对应子进程，第二次由来宾重启触发 QEMU 退出。`verification.txt` 记录样本哈希复核结果、`pgrep -a qemu-system` 进程复核和端口检查。其他任务的 QEMU 只记录 PID 及程序名，未做干预。清理后只保留输入和 `out/` 下的记录与脚本。
