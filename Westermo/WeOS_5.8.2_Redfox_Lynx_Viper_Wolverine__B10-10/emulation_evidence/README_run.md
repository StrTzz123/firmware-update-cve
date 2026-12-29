# WeOS 5.8.2 在 Tsinghua 的 QEMU 启动记录

**Dagger 已启动至运行级别 3，HTTP 和 HTTPS 的首页都返回了登录表单。** 原厂内核、PID 1、配置服务、DHCP 客户端和 Mongoose 均参与了本次启动。验证范围到匿名 `GET /`，未登录、上传固件、调用升级接口或执行升级。

以 [final.json](final.json) 和 [console.log](console.log) 为准。主记录来自 `full/`，服务器时间为 2026-12-29 04:44:31 至 04:45:26（UTC+08:00），客机日志采用 UTC。QEMU 进程约运行 55 秒。以下端口只在当次运行期间有效。

## Web 与网络

QEMU 10.2.1 使用 TCG、`virt,highmem=off`、Cortex-A15、单核、512 MiB 内存与 VirtIO PCI 网卡。用户网络设为 `restrict=on,ipv6=off`，只在服务器 127.0.0.1 转发两个 TCP 端口。原厂网络服务把 eth0 加到 br0，`vlan1@br0` 通过 DHCP 获取 10.0.2.15/24。最终运行没有手动设置网卡地址。

| 协议 | 服务器回环端口 | 客机端口 | GET / 结果 | 原始响应 |
|---|---:|---:|---|---|
| HTTP | 58355 | 80 | HTTP/1.1 200 OK，含响应头 2430 字节 | [probes.txt](probes.txt) |
| HTTPS | 33737 | 443 | HTTP/1.1 200 OK，含响应头 2430 字节 | [probes-https.txt](probes-https.txt) |

两次 curl 退出码均为 0。均使用与小工具相同的 `Host: 192.168.0.1`，实际连接到本地转发端口。HTTPS 协商 TLS 1.2，使用 `-k` 接受本次生成的自签名证书，未验证证书信任链。响应为 HTML，包含 `class="loginform"` 和登录标题。原始 curl 命令、请求及诊断见 `curl*.cmd` 与 `curl*.stderr`。没有复用 Cookie 或发送表单。

在客机运行约 32.67 秒时采集 [netstat.txt](netstat.txt)（含 `ss -lntup`），约 54.04 秒时采集 [netstat-after.txt](netstat-after.txt)。端口 22 在第二份快照中才出现。下表是客机监听记录，除 Web 首页外没有请求其他服务。

| 服务 | 客机端口 | 监听依据 |
|---|---|---|
| Mongoose | TCP 80、443 | `/sbin/mongoose /etc/mongoose/config`，根目录 `/www`，配置为 `80,443s` |
| SSH | TCP 22 | init 持有套接字，finit 显示 Dropbear 以 inetd 方式运行 |
| DNS | TCP、UDP 53 | dnsmasq |
| SNMP | UDP 161、回环 UDP 16161 | init / uredir 与 snmpd |
| SSDP | UDP 1900、TCP 1901 | ssdpd |
| mDNS | UDP 5353 | mdnsd，另见动态 UDP 端口 |
| Zebra | 回环 TCP 2601 | zebra |

## 样本和启动过程

- 原样本 SHA-256 为 `1f45db4d4328ad212dae31910bd1bef40412cdff157e5c30d0208175f3f87d04`。ZIP 内的 WeOS-5.8.2.pkg 是 Debian ar 包，随包 MD5 校验通过。仅用 unzip、ar、tar、unsquashfs 解包，没有执行安装脚本。文件目录、SquashFS 清单与主要 ELF 的 `file`、`readelf -h` 结果在 [layout.txt](layout.txt)。
- 两套系统分别为 Dagger（32 位小端 ARM EABI5、armel、glibc、XZ）与 Coronet（32 位大端 PowerPC、glibc、LZO）。选择具备可用 ARM 内核及 VirtIO PCI 支持的 Dagger 进行全系统启动。Coronet 只做了解包和工具识别。
- 从 [默认设备树](partitions.txt) 读取前 128 MiB 的分区。QEMU 的易失性 CFI 模拟了 Barebox 768 KiB、BareboxEnv 256 KiB、Linux_main 56 MiB、Linux_backup 56 MiB、Config 15 MiB。两个系统槽都初始化为同一个原始 Dagger 镜像，主备槽没有版本差异。只读虚拟盘提供初始数据，未接入宿主机物理设备。
- QEMU 直接载入包内 `/boot/zImage`（Linux 4.19.58-582）。临时 initramfs 中的 `mtd-boot` 在客机内确认设备和布局，初始化临时闪存，回读两槽各 16,297,984 字节，SHA-256 与提取的 Dagger 镜像一致。随后 `switch_root` 到 `/dev/mtdblock2` 只读 SquashFS，执行固件 `/sbin/init -> finit`。原厂挂载 `mtd:Config` 至 `/mnt`（JFFS2 可写）并挂载配置目录和 overlay。后台 `observe-auto` 只采集状态。
- 原始串口日志保留 NUL、CR 和 ANSI 控制符。按 LF 计数，247–250 行是镜像校验，280–295 行是挂载，386 行进入运行级别 3，424 行出现 DHCP 租约，517 行是 Mongoose 进程，524、588 行起为两次监听快照，658–659 行为 `MTD secondary CRC OK` 和 `MTD primary CRC OK`。可用 `grep -an` 检索原文。内核配置摘录、启动配置和版本见 [platform.txt](platform.txt)。

## 限制及错误原文

虚拟机使用 QEMU 提供的设备树和通用网卡，直接从内核启动。未执行原厂 Barebox，也没有设备出厂环境区、真实交换芯片或默认设备树后半段的 128 MiB Spare 分区。闪存随 VM 关闭而消失。此次结果不能证明真实硬件转发、重启选槽、配置持久化或升级回滚可用。

- `envfs: wrong magic` 与空白 BareboxEnv 相符。系统随后成功进入运行级别 3。
- `tcu: Could not add qdisc to kernel: -10` 和 `Failed when setting up qdiscs` 表明队列配置存在兼容性问题。未确认具体缺失的功能。
- 日志还出现 `random: confd: uninitialized urandom read (4 bytes read)`、`WDT does not support PWR fail condition, treating as card reset.` 和 `lldpd` 连接 `/var/run/snmpmaster.sock` 的错误。Web 仍正常响应。监听端口本身不能证明各协议功能正常。
- 主记录的 `qemu.stderr` 中 signal 15 是收集完毕后由启动器结束本次 VM 的记录。

## 先前尝试

输入小工具先在 `~/IotAgentQemu` 中执行。Dagger 的 [boot.log](boot.log) 返回 `NoWebDaemon`，Coronet 的 [boot-coronet.log](boot-coronet.log) 返回 `UnsupportedArch`，退出码均为 1。两个分支都在写入 `--json` 之前返回，所以将可解析的标准输出逐字复制为相应 JSON。工具没有分配 host_port 或发送 HTTP 请求。识别器未列出 Mongoose，固件的 `/etc/mongoose/config` 也是运行时才生成的。

| 目录 | 结果与调整 |
|---|---|
| `vendor/` | 原厂内核在 initramfs 启动到级别 3。缺少 Config，且内核未启用 VirtIO MMIO，无 eth0。curl 报 `Operation timed out after 8002 milliseconds with 0 bytes received`。 |
| `finit/` | 通用内核 6.1.0-50-armmp 和 VirtIO MMIO 能识别 eth0。缺少 overlay、看门狗和部分桥接能力，过早探测报 `Recv failure: Connection reset by peer`。 |
| `pci/` | 切回原厂内核和 PCI，`switch_root: '/init' is not a regular file` 导致 PID 1 退出。补充 initramfs 的 /init 后解决。此轮 qemu.cmd 从当时启动器与端口记录还原，保留了原先未附加 PCI 参数的草稿。 |
| `disk/` | 只读系统盘与 ext3 Config 盘启动成功，HTTP、HTTPS 都返回 200。诊断脚本曾给 eth0 添加与 vlan1 重复的地址，最终方案撤掉了这一步。 |
| `flash/` | 直接用 QEMU loader 载入 128 MiB 时进程返回 -11（SIGSEGV），串口与标准错误均为空，具体原因未查明。后续改用只读虚拟盘。 |
| `mtd/`、`check/` | 早期临时脚本生成时把 PID 判断中的两个美元符号缩成一个，导致 `Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000100`。修复后可从主分区启动。 |
| `full/` | 最终成功的主记录，原始运行参数、日志、请求响应和进程时间均在此。 |

## 复现和清理

从客户端执行下列命令。脚本在服务器的 `~/lab_runs/B10-10/` 内新建 `_work/` 与独立的 `out/replay-日期-时间-PID/`。已有 `_work/` 时会拒绝覆盖。脚本依次解包、执行指定工具、构建临时启动环境、启动单台 VM、运行两个首页请求并检查结果，退出时删除本次工作目录。动态端口和进程号以新生成的 `final.json` 为准。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B10-10 && bash out/commands.sh'
```

[commands.sh](commands.sh) 只复现最终方案和指定工具，避免重放已知失败。保留同目录下的 `dtb.py`、`mtdprep.sh`、`mtd-boot`、`observe-auto`、`run_vm.py`、`summary.py`。其中 `mtd-boot` 是客机内的 PID 1 启动文件。早期脚本快照存放于 `history/`。每轮实际使用的参数见相应目录的 `qemu.cmd`，小工具与手动启动结果分开记录。

### 从空工作目录复跑

- [第一次复跑](replay-20261229-044625-378395/console.log) 和 [第二次复跑](replay-20261229-044756-1245177/console.log) 均在执行 `/lab-init` 前出现 `Kernel panic - not syncing: Fatal exception`。QEMU 的进程退出码为 0，但检查结果为失败。第二轮恢复早期归档中额外的四个未加载模块，仍出现同样的故障。不能将故障归因于缺少模块。两版打包脚本在 `history/replay1-prep.sh` 和 `history/replay2-prep.sh`。
- 当前 `mtdprep.sh` 只将临时引导脚本、观察脚本、基本目录和 bin、sbin、lib 顶层文件打进 initramfs。内核日志中释放的 initrd 内存由 20508 KiB 降为 13372 KiB。运行时根文件系统仍来自原始 SquashFS。此次调整后启动成功，尚未确定之前 panic 的根因。
- [最终复跑](replay-20261229-044840-1663773/final.json) 于服务器时间 04:48:57 至 04:49:54 执行，12 项检查全部通过。临时端口 59593 和 50163 分别转发到客机 80 和 443，两个首页均返回 200。两槽的 SHA-256 与固件 CRC 检查均符合预期。一次成功复跑不能保证每次冷启动都能成功。

### 运行后核验

[可读串口副本](console-readable.txt) 按原始 LF 行编号，便于定位，原始日志仍保留控制字符。[verification.txt](verification.txt) 列出了各次运行的 PID 和时间，各轮没有重叠。已用 `pgrep -a qemu-system` 按本目录路径或 `-name B10-10-` 筛选核验，匹配数为 0，故 `qemu-after.txt` 为空。未操作其他任务的 VM。所有转发已关闭，`_work/` 已删除。[运行后 SHA-256](sample-after.sha256) 与运行前一致。

