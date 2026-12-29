# B10-08 · CH3HNAS 2.4.11 启动记录

**固件用户空间已启动，Web 页面可用。** 在 QEMU ARM 全系统虚拟机中，固件的 BusyBox init 以 PID 1 运行，经原厂 rc.sysinit 启动了 HTTP、SSH、Samba 等服务。五次 HTTP GET 都返回 200，正文逐字节等于样本中的对应文件。原厂 OXNAS 内核没有出串口，成功运行使用 Linux 6.1.0-50-armmp，并对临时副本的存储挂载做了四处行级替换。没有执行登录、上传、刷写、重启升级或持久化测试。

所有操作经 `ssh -o BatchMode=yes Tsinghua` 在 Linux 主机 `manakaao` 的 `~/lab_runs/B10-08/` 下完成。本文文件名均相对该目录的 `out/`。服务器时区为 UTC+8，最终一轮从 2026-12-29 04:30:16 开始，04:31:12 结束。QEMU 已退出，文中的转发端口只在当次启动期间有效。

## 本次可复核的结果

先看 `run.json`、`verification.txt` 和 `console.log`。原工具输出保留在 `boot.json`，记录的是第一轮失败。宿主 `ss` 记录见 `host-ss.txt`。最终一轮只有 `127.0.0.1:55499 → 192.168.0.35:80` 一条转发，QEMU 用户网络设为 `restrict=on,ipv6=off`，未桥接实体网络。

| GET 路径 | HTTP/1.0 | 正文字节 | 原始响应（含头） |
|---|---|---:|---|
| `/` | 200 OK | 212 | `index.html.http` |
| `/home.htm` | 200 OK | 6415 | `home.htm.http` |
| `/login.htm` | 200 OK | 2433 | `login.htm.http` |
| `/tool_firmware.htm` | 200 OK | 4020 | `tool_firmware.htm.http` |
| `/firmware_upgrade.htm` | 200 OK | 2862 | `firmware_upgrade.htm.http` |

首页标题为 NAS，页面脚本设置 `location="home.htm"`，HTTP 层返回 200。curl 未执行页面脚本。五份响应按表中顺序无分隔拼接成 `probes.txt`，共 16891 字节。`curl.trace` 保存请求命令和详细收发记录。`run.json` 含每个正文的 SHA-256、长度、curl 退出码和比对结果。这里只验证页面获取，无法据此确认浏览器交互、CGI 处理或真实升级链路。

### 来宾网络和服务

`eth0` 为 `192.168.0.35/24`，`lo` 为 `127.0.0.1/8`。最后两次来宾 `/bin/netstat -lnut` 的输出完全一致。以下归属来自 `net-tcp.txt`、`net-udp.txt` 与 `sockets.txt` 的 socket inode 对照。除 HTTP 外只观察了监听及进程状态。

| 协议 | 来宾地址 | 进程与用途 |
|---|---|---|
| TCP | `0.0.0.0:80` | BusyBox httpd，PID 300，`/sbin/httpd -h /var/www` |
| TCP | `0.0.0.0:22` | Dropbear SSH，PID 508 |
| TCP | 全部 IPv4 接口的 139、445 | smbd，PID 626，SMB |
| TCP | `127.0.0.1:5335` | DNSR，仅来宾回环 |
| UDP | 全部 IPv4 接口及 eth0 地址的 137、138 | nmbd，PID 603，NetBIOS |
| UDP | `0.0.0.0:514` | syslogd，PID 212 |
| UDP | `0.0.0.0:5353` | DNSR，mDNS |

`ps.txt` 中还有 crond、udevd、buttons_daemon、udhcpc 等。实际检查未见 TCP 443 或 8080 监听。固件日志先出现 `No DHCP Server, DHCP Start Failed`，随后记录 `DHCP Start Succeed`。首次快照中还没有 TCP 139、445，日志中有 `smbd deamon Start Failed`，后两次快照均可见 smbd 和两个监听套接字。以多次观察结果判断服务状态，未验证共享读写。

## 从样本到四轮启动

### 解包与架构

- `sample.fw` 为 RAR v4，7814798 字节。SHA-256 为 `6147bc003278a136b2b12ae11508bde324554c1ca7a261e8e5e71d3294d701a0`。内部含两份升级说明和 GNU tar 格式的 `Firmware/CH3HNAS-Funplug.2.4.11.bin`。tar 内三个镜像的配套 MD5 全部通过。版本文件记录 `CH3HNAS_v2.4.11`。
- `bootfs.bin` 通过 gzip 展开为 3 MiB ext2。用 debugfs rdump 提取。非特权用户不能还原 root 属主，原文见 `bootfs_extract.log`。镜像元数据见 `ext2.list`。逐项核验 382 个目录、普通文件或符号链接，跳过 114 个设备节点。打包时指定 uid/gid 0:0，来宾用 devtmpfs 创建设备。
- `filesystem.bin` 是小端 SquashFS-LZMA 3.1，开头为 `shsq`。unsquashfs 报 `FATAL ERROR: Can't find a valid SQUASHFS superblock`，见 `unsquashfs.log`。改用 7z 解出，依据 `squashfs.list` 恢复权限和 190 个链接，核验 288 项。没有改镜像头。
- `layout.txt` 收录分层清单、校验结果、启动脚本和组合根目录。第 918 行附近为 file、readelf -h 输出。启动盘的 BusyBox 是 ARM ELF32 小端 EABI4 静态程序，挂载 /usr 后的 BusyBox 为 ARM EABI4 动态程序，解释器为 `/lib/ld-uClibc.so.0`。/bin 和 /sbin 都指向 usr/bin，httpd 是 BusyBox 链接。
- `uImage.bin` 载入及入口地址均为 `0x48008000`。内层 zImage 解出的内核字符串包含 Linux 2.6.24.4、ARM926EJ-S 和 arch/arm/mach-oxnas。工具版本、机型清单、替代内核及模块哈希见 `platform.txt`。

### 1. 给定探针

从 `~/IotAgentQemu` 调用原样的 `emu_boot_probe.py`，根目录为挂好 /usr 的 `_work/rootfs`，探测 `GET /`。见 `probe.sh`。通过 IOT_QEMU_ARM 指定 `probe-qemu`，仅添加进程名、网络限制和串口日志，保留探针的串口连接及转发。实际参数在 `probe-qemu.argv`。

工具进程退出码为 0，但 `boot.json` 报 `BootFail`、`ok=false`、`tcp_listening=true`，耗时 36.103 秒。识别为 armel、uClibc、bus_mode none，守护程序为 /usr/sbin/httpd。回环端口 36107、37169、39807 分别转发到来宾 80、443、8080。探针与独立 curl 都收到 `HTTP/1.0 404 Not Found`，原文见 `boot.log`、`probe-curl.txt` 和 `probe-curl.trace`。就绪检查原因是 `HTTP 404 is not an accepted readiness status`。

`probe-console.log` 第 216 行显示 `(cd /www 2>/dev/null; /usr/sbin/httpd)`。解包目录没有 /www，固件服务脚本明确指定 `-h /var/www`。目录差异可以解释 404，后续原厂脚本启动时同一首页返回 200。

### 2. 原厂内核试跑

`original.argv` 使用 QEMU virt、Cortex-A15、512 MiB、单核 TCG，直接提供原始 uImage 和 bootfs，关闭网络。约 2.5 秒和 8.5 秒两次 QMP 采样均为 `R15=48008b34`。QEMU 仍处于 running，`original-console.log` 和 `original.stderr` 均为 0 字节。经 QMP quit 退出，见 `original.qmp`。机型列表没有 OXNAS。结果与板级初始化或串口不匹配相符，无法从空串口确定具体停滞指令，也无法证明原内核进入了 init。

### 3. 替代内核和原始启动脚本

`stock/` 保留此次参数、串口、网络、挂载和进程记录。QEMU virt 使用服务器已有的 6.1.0-50-armmp 和重新打包的 initramfs。`early.go` 是临时引导和记录程序，加载匹配内核的 virtio 模块，启动只读观测进程后 exec 固件 /sbin/init，保留 PID 1。初始 /usr 仍是 ext2 内的静态 BusyBox，解包的 SquashFS 单独置于 /lab/payload。

`stock/console.log` 第 198–203 行确认交接后报错。原 `service_mount_system` 需要从 /dev/mtdblock3 复制到 /dev/ram1，再挂载 SquashFS。虚拟机缺少对应的闪存和块设备，出现 `mount: mounting /dev/ram1 on /usr failed: No such device`，接着写 /proc/mp_leds 失败，脚本走 exit 分支。/usr 未切换，因此 /bin/netstat 不存在，`stock/netstat.txt` 为空。此次 /proc/net/tcp 和 udp 仅有表头。配置用的 /dev/mtdblock4 也是后续依赖。

### 4. 替代内核和临时存储适配

在另一份 initramfs 副本中只改 `service_mount_system` 的四行，差异见 `storage.diff`。不再复制 MTD，改把 /lab/payload 绑定至 /usr，用内存目录 /lab/cfg 分两次绑定至 /mnt 和 /etc/sysconfig/config，沿用固件自身的首次配置复制流程。配置随关机消失。保留原厂 inittab、rc.sysinit、网络设置、HTTP 启动命令和 Web 文件。引导程序不启动 HTTP 服务。

`console.log` 第 198–215 行为引导交接、三次挂载及硬件报错。第 217、417、620 行附近为三次采样，最后有 `[lab] observations complete`。每次记录 ps、ifconfig、netstat、挂载、内核套接字和系统日志。带 .1/.2/.3 的文本为串口分段提取，无编号文件对应最后一次。第二次采样后进行 curl 测试，第三次后由宿主发 SIGTERM 并 wait，`qemu.stderr` 中的 signal 15 为计划内终止。

还有以下兼容性限制。

- usbfs 挂载失败，/proc/mp_leds 不存在，`swapon: /home/.swap: Invalid argument`。没有仿真实际 NAS 数据盘、RAID 或闪存分区。
- 原厂 usb_storage 模块的版本为 2.6.24.4 ARMv5，与替代内核 6.1 ARMv7 不匹配。虽然启动脚本异步记录了成功，内核明确报告 version magic 不符。
- 固件脚本将系统日期设到 2009-09-16，HTTP Date 和部分 syslog 时间随之变化。时间线按宿主 `run.json` 和串口顺序判断。

## 复现与清理

在有同一份素材、工具和内核的服务器上执行以下命令。脚本使用新的 `out/replay-时间戳-PID/`，保留本次证据，动态选择空闲回环端口。执行前要求本任务的 _work 不存在，以免误删其他工作。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-08/out/commands.sh'
```

`commands.sh` 串行调用 `prepare.sh`、`layout.sh`、`probe.sh`、`original.sh`、`pack.sh` 和 `run_vm.py`，使用 `verify.py` 复核 HTTP 与监听，`finish.sh` 检查进程、校验样本并清理。实际各轮参数保存在 *.argv。各阶段均已单独执行。整合后另跑了 `commands.sh --prepare-only`，从空目录完成解包和两种 initramfs 打包，未再次启动 VM。复查的 layout 与 storage.diff 除时间戳外相同。

`cleanup.txt` 记录本次四个 QEMU PID 的退出、样本摘要检查和工作目录移除。共享服务器上另有无关 QEMU，pgrep 输出仅保留其 PID 和进程名，没有停止它们。`sample.before.sha256` 与 `sample.after.sha256` 相同。
