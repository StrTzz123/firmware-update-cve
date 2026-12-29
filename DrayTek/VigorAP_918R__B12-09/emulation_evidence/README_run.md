# B12-09 固件 QEMU 仿真记录

**OpenWrt 启动到了厂商 S99drayRC，管理 Web 服务没有保持运行。** 指定工具的 `ReachOK` 来自 uHTTPd 目录页。完整启动链中，厂商的 `goahead` 打印 `goahead terminate!!!` 后返回 0，未观察到管理端口监听。未取得管理首页或升级接口响应，无法据此判断升级流程兼容性。

## 最终实测

最后一次从样本重新解包，使用 `bash out/commands.sh --firmware-only` 复跑。原始证据在 [多网卡运行目录](replay-20261228-184843-1182615/nics/)。客体运行至 92 秒时仍可通过本地 ubus 读取系统状态。PID 1 是 procd，另有 ubusd、nvram_daemon、logd、crond、rngd、dray_sta_info、telnetd。创建了 br0、eth0、eth1 和 lo，其中 br0 为 192.168.1.2/24。

| 检查项 | 实测结果 | 原始记录 |
| --- | --- | --- |
| 客体服务 | 采样时只有 telnetd 监听 `:::23`，未向宿主转发 23，未交互登录 | [netstat](replay-20261228-184843-1182615/nics/netstat.txt)、[进程](replay-20261228-184843-1182615/nics/ps.txt) |
| Web 配置 | 默认 HTTP 80、HTTPS 443。两者均未见客体监听 | [GoAhead 输出与配置](replay-20261228-184843-1182615/nics/goahead.txt) |
| 服务器转发 | 127.0.0.1:40197 → 192.168.1.2:80，127.0.0.1:56555 → 192.168.1.2:443 | [ss](replay-20261228-184843-1182615/nics/host-ss.txt)、[启动命令](replay-20261228-184843-1182615/nics/qemu.txt) |
| HTTP | 经 40197 发送 `GET /`，连接重置，curl 退出码 56，收到 0 字节。443 未见监听，未发 TLS 请求 | [curl 原文](replay-20261228-184843-1182615/nics/curl.stderr)、[结果](replay-20261228-184843-1182615/nics/result.json) |
| 系统状态 | OpenWrt 15.05.1，Linux 6.1.0-50-armmp，机型 linux,dummy-virt | [ubus](replay-20261228-184843-1182615/nics/state.txt)、[串口](replay-20261228-184843-1182615/nics/console.log)、[内核日志](replay-20261228-184843-1182615/nics/dmesg.txt) |

串口仍有 `Unknown init handler ttyMSM0`、`[BOOT][ERROR] Data section attach failed.` 和 `Please upgrade uboot to v5 or later`。现有证据能定位到 GoAhead 进程退出，无法确认上述哪项造成退出。多网卡对照也未改变结果。没有执行后续登录、上传或升级操作。

## 样本和运行边界

所有命令均通过 `ssh -o BatchMode=yes Tsinghua` 执行。运行目录为 `~/lab_runs/B12-09/`。服务器记录的日期为 2026-12-28，时间线使用 UTC+08:00。任务每次只运行一台虚拟机。宿主机目录没有作为可写磁盘交给自建客体。自建 VM 使用 QEMU user 网络和 `restrict=on`，只向服务器的 127.0.0.1 转发 Web 端口。没有向其他主机发送探测，没有登录、提交升级或写入真实闪存。

- `sample.fw` 共 16,458,389 字节，SHA-256 为 `bd604fb4de4bc24a2fd6399bd2d2a0f6f34d9ae4911fc071244f9e18de0f6b87`。
- 7z 解出 `ap918_g1719_3fb086fe63_149.all`，uImage 标签为 `Draytek CAP2150 FW`。偏移 0x40 后为 UBI，擦除块 131,072 字节。卷 `kernel` 含 OpenWrt Linux 3.14.43 的 FIT 和 Qualcomm IPQ40xx 设备树，`ubi_rootfs` 是 13,440,418 字节的 SquashFS 4.0 XZ，`rootfs_data` 无数据块。镜像没有提供原设备的完整 NAND 和板级参数。
- `layout.txt` 收录原始镜像中全部 2,063 个条目及关键程序的 `file` 和 `readelf -h`。ELF 为 ARM 32 位小端、EABI5、软浮点，动态加载器为 `/lib/ld-uClibc.so.0`。发行版为 OpenWrt Chaos Calmer 15.05.1。另见 `archive.txt`、`binwalk.txt`、`ubi.txt`、`platform.txt`。
- `unsquashfs -s` 报 `xz: error reading stored compressor options from filesystem!`。解包产生 1,632 个文件、158 个目录和 272 个符号链接。唯一未落盘的条目是普通用户无法创建的字符设备 `dev/console`，解包退出码为 2。详细记录见 `squashfs.txt`。在独立 cpio 段加入 console (5,1) 与 null (1,3) 供客体使用。
- QEMU 10.2.1 没有对应 IPQ40xx 开发板机型。使用 `qemu-system-arm` 的 `virt,highmem=off`、Cortex-A15、512 MiB、`ttyAMA0` 和现有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。自建 initramfs 使用完整解包目录，`/b12/init.sh` 启动观察脚本后执行固件的 `/init`，随后由固件运行 `/sbin/init`、`procd` 及 rc.d。原厂 BootROM、U-Boot、3.14.43 内核和无线硬件没有得到仿真。

## 指定探测工具

首轮命令与用户指定的参数一致，见 `commands.sh` 和 `help.txt`。脚本在返回前自动关闭虚拟机，因此用 `capture.py` 再运行一轮，在关闭前复制串口收到的原始字节、执行客体命令并从服务器回环端口发起 curl。未改写项目源码和原探测脚本。

| 轮次 | 服务器回环端口 → 客体 TCP 端口 | 工具结果 | 证据 |
| --- | --- | --- | --- |
| 首次启动 | 49069 → 80，59101 → 443，43467 → 8080 | ReachOK，30.102 秒 | `boot.json`、`boot.log` |
| 带日志复跑 | 35955 → 80，59927 → 443，55971 → 8080 | ReachOK，20.103 秒 | `capture.json`、`capture.log`、`console.log`、`kernel.log` |

两次 `GET /` 都返回 `HTTP/1.1 200 OK`，原始响应各 568 字节，工具报告正文 440 字节。复跑的 `ps.txt` 显示 `/usr/sbin/uhttpd -f -h /www -p 0.0.0.0:80`，`netstat.txt` 仅见 TCP 80，`network.txt` 显示 br0 为 192.168.0.1。页面标题为 `Index of /`，只列出上级目录和 `temp.txt`。厂商网页位于 `/etc_ro/web` 等目录。这个 200 只能确认 uHTTPd 可访问，不能证明管理界面可用。443 和 8080 仅在 `host-ss.txt` 中有 QEMU 转发。curl 含响应头及原始分块内容，见 `probes.txt` 和 `curl.stderr`。全过程只请求根路径。

## 整机尝试与原因判断

每轮独立冷启动，转发端口动态分配。各子目录的 `qemu.txt` 是当次命令，`console.log` 为串口，`qemu.stderr` 为 QEMU 标准错误，`result.json` 记录端口、耗时及退出码。若有 `netstat.txt`、`ps.txt`、`network.txt` 等，均从串口标记之间直接截取，含多个时间点，可能夹有并发内核输出。`snapshot` 表示观察脚本是否打印结束标志。`qemu_rc=0` 仅指仿真器退出状态。curl 无响应时 `probes.txt` 为空，错误保留在 `curl.stderr`。

| 目录 | 变更及结果 |
| --- | --- |
| `initial-trial/` | 启动到 `procd`，观察脚本报 `can't open '/dev/null'`。手动核对本次 VM 的 PID 和路径后停止。后续加入设备节点。 |
| `firmware/` | 仅补设备节点、VirtIO 网卡与采集脚本。客体 `/proc/mtd` 只有标题，`S10boot` 期间 `ralink_init renew` 与 `nvramd reload` 不断重复。出现 176 条 `NVRAM CRC ERROR`。客体约 69.57 秒时 OOM 杀死 S10boot，随后观察进程也被杀。HTTP 连接重置。 |
| `ram/` | 首次尝试内存文件模拟 Config 与 0:APPSBLENV。固件出现 `upgrading to release version`、`!!! Write loader !!!`、`Data section attach failed.`，并在 insmod 期间发生两次客体内核错误。没有挂载真实闪存或可写磁盘，也没有提供 APPSBL 分区。客体请求重启，QEMU 因 `-no-reboot` 退出，未取得 HTTP 结果。 |
| `compat/` | 在客体内用空目录遮盖 3.14.43 的模块，等待设备目录稳定后再提供模拟分区。读取到 `ubootversion=v8`，但 `ralink_init` 报 `Could not get mtd device info`。普通文件不支持 MTD 设备查询，NVRAM 循环仍发生，提前停止以避免再次耗尽客体内存。 |
| `flash/` | 给客体 rc 脚本增加仅针对模拟 Config 文件的 MTD 适配。记录到 15 次设备信息查询和 4 次擦除，CRC 循环消失。出现 `dray_sta_info`、`dray_rs`、`telnetd`，TCP 23 仅在客体监听。eth0 为 192.168.0.1，HTTP 连接重置。 |
| `lan/` | 按固件脚本及默认配置将 VirtIO 网卡改名 br0 并设为 192.168.1.2/24。这里的 br0 是单网卡，并未创建交换桥。为 `S99drayRC` 增加 GoAhead 输出记录。出现 `Could not open mtd device`、`goahead terminate!!!` 和 `goahead exit=0`。仅 TCP 23 在监听，HTTP 请求未收到响应。 |
| `web/` | 再补充模拟 Factory，`config.sh` 识别为 AP918R。MTD 打开错误消失。串口第 345 行仍显示数据区挂载失败，第 457 行提示 `Please upgrade uboot to v5 or later`，第 571–572 行记录 GoAhead 主动退出。运行约 82 秒时 ubus 可查询，TCP 23 在监听。44529 → 80 的 curl 返回 56，原始响应为空。 |
| `replay-20261228-184843-1182615/nics/` | 从头验证复现脚本，在上一轮基础上提供两张额外的隔离网卡 eth0 和 eth1，以及客体易失的 /data 目录。清单与首轮逐字节一致。两次后期采样仍只发现 TCP 23，详见文首。 |

### 模拟范围与证据

`flash.c` 和 `flash-board.c` 使用 Clang 编译为客体 ARM 库，仅处理客体内存文件对应的基本 MTD 操作。在客体里给 rc.common 增加库环境变量，用内存中的 `/proc/mtd` 描述、`/dev/mtd*` 链接和文件模拟分区。Config 大小 2 MiB，按样本采用 128 KiB 擦除块、2 KiB 页。0:APPSBLENV 只放入固件自带的 `/usr/loader/version` 版本字符串。Factory 为另一个 2 MiB 内存文件，依据归档名中的 `ap918`，按 `/sbin/config.sh` 约定在 0x9010 放置数值 8。这是推定的 AP918R 板型，缺少原设备工厂数据，无法确认具体子型号。没有模拟完整 UBI 数据卷、无线校准数据、交换芯片或厂商内核驱动。

`web/goahead.txt` 记录固件读回的 LAN 地址和 Web 配置值。进程启动日志与客体 `netstat` 共同用于判断服务是否可用。监测脚本只为 `drayRC` 中的 GoAhead 启动行增加输出重定向与退出码记录。没有改动固件二进制文件，没有替换厂商 Web 服务。固件 `logread` 自身报 `can't find syslogd buffer: No such file or directory`，对应轮次保留串口、dmesg 及进程记录。启动器在采集完成后终止自己的 VM，故 `qemu.stderr` 中的 `terminating on signal 15` 是正常回收记录。

## 复现与清理

在本机可用下列命令驱动服务器复跑。脚本在远程 `out/replay-时间-进程号/` 中新建记录，保留此前输出。运行期间 `_work/` 需要独占。脚本按任务目录核对 QEMU，串行运行各轮，在正常结束时删除 `_work/`。运行所需的项目、指定 Conda 环境、内核和 VirtIO 模块沿用本服务器的路径。端口、时间和 PID 取决于当次运行。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B12-09 && bash out/commands.sh'
```

- 默认复跑指定工具、带日志的同一工具及最后的多网卡整机方案。`--firmware-only` 仅做解包和最后的整机启动，`--extract-only` 仅解包并记清单。
- `--trials` 会加跑早期对照，包括可能出现客体内存耗尽和自动重启的版本。最早缺少 /dev/null 的观察脚本错误仅保留原始记录，不在复跑时重复。
- `timeline.txt` 和各目录 `result.json` 记录执行时间及状态。服务器上存在其他作业，`pgrep -a qemu-system` 的持久化清单只保留命令行包含本任务路径的进程。没有停止其他作业。`cleanup.txt` 记录结束时的进程、样本校验和目录清理结果。所有动态转发端口均已随虚拟机关闭。

`verification.txt` 保存脚本语法、清单数量、响应一致性和每轮关键状态的核对输出。`checksums.sha256` 可在远程 out 目录用 `sha256sum -c checksums.sha256` 校验。
