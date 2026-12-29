# B16-22 固件启动记录

2026-12-28 在 Tsinghua（manakaao）上运行，时间按服务器 UTC+08:00 记录。目录为 `~/lab_runs/B16-22/`。所有测试均通过服务器本机回环端口完成。

**结论**　通用 ARM 内核运行固件原有 init 和 rcS，138 秒到达串口登录提示。恢复原厂预初始化中的出厂配置解压后，管理入口从 HTTP 500 恢复到 200，返回跳转登录页的脚本。原厂内核启动和实际闪存升级仍未验证。

## 样本和文件系统

- `sample.fw` 共 50,556,394 字节。初始 SHA-256 见 `sample.sha256`。用大端的 4 字节类型和 4 字节长度逐项读取封装，按三个 gzip 段各自长度解压。未重打包原始固件，也未验证厂商签名。
- `0x1000` 段从字节偏移 3875 开始，长度 50,346,193，展开后为 119,951,360 字节的 GNU tar。它直接包含根文件系统，共 4,385 条记录。另两个 gzip 段 `0x5000` 和 `0x4000` 仅解压辨认，未当作磁盘挂入来宾。
- `/etc/release-info` 为 NETBIRD 5.0.0.104，封装中有 G-800.FFFF 标识。板级设备树文件为 `boot/am335x-hw26-prod1.dtb`，固件模块目录为 `lib/modules/5.15.211`。BusyBox、lighttpd、php-cgi、configd、swupdate 都是 ARM ELF32 小端 EABI5 硬浮点程序，解释器为 `/lib/ld-musl-armhf.so.1`。
- `layout.txt` 包含段表、文件列表与五个程序的 file、readelf -h、解释器结果。`/sbin/init` 和 `/bin/sh` 的绝对链接在宿主上由 file 报为 broken，来宾内的目标 `/bin/busybox.nosuid` 实际存在。`boot/zImage` 链接的目标文件不在归档中，原厂内核直接取自 `boot/kernel.bin`。
- `tools.txt` 记录工具版本、内核和模块的散列。`binwalk.txt` 为初扫输出，归档结构按 `tlv.txt` 和实际解压结果判断。

## 1. 指定工具的启动结果

17:48:21 至 17:49:16，`emu_boot_probe.py --probe "GET /"` 退出码 0。识别为 armhf、musl、bus_mode=none。工具报告 ReachOK，boot_s=54.545。它用自己的 init 启动了固件 Web 进程，没有跑固件的完整 rcS。

- 首次启动时 lighttpd 输出 `opening errorlog '/var/log/lighttpd/error.log' failed: No such file or directory` 和 `Opening errorlog failed. Going down.`。工具在来宾内创建日志目录和文件并重启服务，见 `harness-console.log` 第 393–394、498–521、632–646 行。
- 来宾 lighttpd PID 293 监听 0.0.0.0:80 和 [::]:80，php-cgi PID 296 使用 Unix 套接字 /var/run/php-fastcgi.socket-0。busd 是工具自身的辅助进程。回环端口映射 55281→80、38679→443、56373→8080 中，只有 80 有来宾监听证据。
- `GET /` 返回 HTTP/1.1 301，Location 为 `/admin/index.php`，正文长度 0，完整响应 137 字节。详见 `boot.log`、`boot.json`、`harness-http.txt` 和 `harness-netstat.txt`。工具运行完即释放虚拟机。串口记录由 `IOT_QEMU_ARM` 指定的 `qemu-arm-log` 添加，同时启用 restrict=on，实际命令在 `harness-qemu.txt`。

## 2. 尝试固件内核

17:50:14 至 17:50:34。QEMU 10.2.1 的机型列表没有对应 AM335x 的板型，尝试将原厂 ARM zImage 放在 virt 机器上，使用机器生成的设备树和 PL011 串口，不挂网卡。20 秒内串口 0 字节，timeout 退出码 124。原文为 `qemu-system-arm: terminating on signal 15 from pid 466525 (timeout)`。板型及串口不匹配是可能原因，无法仅由空串口确定停机位置。见 `qemu-machines.txt`、`stock-run.txt`、`stock-console.log`、`stock-qemu.log`。

## 3. 通用内核下运行固件自己的 init

`pack.py` 直接从 tar 保留原始所有权、权限和链接生成 newc initramfs，加入 /dev/console、/dev/null、6.1 配套的 virtio 模块、临时 /init 和采集脚本。QEMU 使用 virt、Cortex-A15、TCG、768 MiB RAM 和服务器现有 Linux 6.1.0-50-armmp。未接宿主目录或物理磁盘。

`guest-init.sh` 挂载 proc、sysfs、devtmpfs 等，准备运行目录，启用 lo 和 eth0（192.168.0.1/24，由仿真设置），再 exec 固件 /sbin/init。原始 /etc/inittab 指向 /etc/init.d/rcS S boot。未改动固件 rcS 和各服务启动脚本。观察脚本通过独立 virtio 串口输出 uptime、netstat、ip、ps 和 lighttpd 日志末尾。SLIRP 开启 restrict=on，仅转发 127.0.0.1 的临时 TCP 端口到来宾 80。

### 短时观察

17:50:48 至 17:52:42，`native-init/`。BusyBox v1.35.0 已启动，PID 1 为 /sbin/init。S030system-info 第 133–136 行循环检查 /proc/sysinfo/modules-probed，每轮 sleep 1，最多 91 轮。第 100 秒访问 127.0.0.1:51879 时宿主 QEMU 正在监听，但来宾尚无 TCP 服务，curl 原文为 `curl: (56) Recv failure: Connection reset by peer`。最后一次快照仍在 S030，结束本轮后延长观察窗口。

### 延长等待

17:52:42 至 17:55:19，`extended/`。91 次缺少 modules-probed 的提示后脚本自行继续。串口依次出现 `Collected system info`、`Startup: NBXXX has been fired up in 141s` 和 `netbird login:`。这里的 NBXXX 是板级信息缺失时的名称。

- `extended/console.log` 第 337 行为 `Starting configd: .....................failed`，第 494 行为 `Starting lighttpd server: ERROR: cannot connect to configd`。即使如此，lighttpd 仍成功监听 80。
- 本机 53757 上 `GET /` 返回 301，访问它指向的 `/admin/index.php` 返回 500（633 字节含头）。`extended/logs.txt` 记录 `nb_configd_get(): unable to query configd (3/3)`。两次 curl 都成功收到了 HTTP 报文，故退出码均为 0。
- `extended/netstat.txt` 还记录 telnetd TCP 23、dnsmasq 回环 TCP/UDP 53、event-manager 回环 TCP 47011、chronyd UDP 123 和回环 UDP 323。这些端口没有转发给宿主，也没有发起连接。
- 排查发现 configd.reg 的 Factory 指向 `/etc/config/factory-config.cfg`，归档中仅有同名 .gz。原厂 `/etc/preinit` 第 169 行负责解压，直接交给 /sbin/init 的方式遗漏了这个步骤。

### 恢复原厂预初始化的后半段

`preinit/` 使用 `guest-preinit.sh` 在内存盘上挂载 tmpfs，随后直接执行固件 /etc/preinit 从第 139 行创建必要目录开始的原文。该段建立 /var/run 和 /var/lock 等链接，解压出厂配置后 exec /sbin/init。板级闪存挂载、fsck、overlayfs 与 pivot_root 未执行。没有替换服务、修改默认配置值或模拟登录。

17:55:43 至 17:58:20，最后一轮的串口结果见 `console.log`。第 337 行 `Starting configd: .. done`，第 491 行 `Starting lighttpd server: done`。第 522 行报告 `Startup: NBXXX has been fired up in 138s`，第 530 行出现 `netbird login:`。最后一次快照来宾运行时间为 152.67 秒，PID 1 为 /sbin/init，configd、lighttpd 和 php-cgi 均在运行。

## 4. 最后一轮的 HTTP 与监听状态

宿主使用 ss 确认 127.0.0.1:45675 当时属于 QEMU PID 3754009，映射至 192.168.0.1:80。curl 使用 HTTP/1.1，Host 为 192.168.0.1，禁用代理，分别请求两个路径。未携带登录信息。

| 请求 | HTTP 结果 | 含头字节数 | 原始文件 |
| --- | --- | ---: | --- |
| GET / | 301 Moved Permanently，Location 为 /admin/index.php | 137 | probes.txt |
| GET /admin/index.php | 200 OK，211 字节 HTML 正文，JavaScript 指向 /admin/login.php | 676 | index.txt |

第二次请求与前一轮的 500 对比，表明恢复预初始化后管理入口已能生成跳转响应。未执行 JavaScript、请求登录表单、登录或提交升级文件。HTTP 原始记录按字节保存，可能含临时会话头，文件权限限当前用户。

| 来宾服务 | 监听地址与端口 | 备注 |
| --- | --- | --- |
| lighttpd | 0.0.0.0:80、[::]:80 TCP | 只有该服务转发到宿主回环 |
| php-cgi | /var/run/php-fastcgi.socket-0 | Unix 流套接字 |
| dropbear | 0.0.0.0:22、[::]:22 TCP | 仅记录监听 |
| telnetd | [::]:23 TCP | 仅记录监听 |
| dnsmasq | 127.0.0.1、::1 的 TCP/UDP 53 | 来宾回环 |
| event-manager | 127.0.0.1:47011 TCP | 来宾回环 |
| chronyd | 0.0.0.0:123 UDP，127.0.0.1、::1 的 UDP 323 | 来宾内 |
| dbus-daemon、udevd | /run/dbus/system_bus_socket、/run/udev/control | Unix 套接字 |

最终未观察到 TCP 443 或 8080 监听。网卡为 lo 和 virtio eth0，IP 与路由见 `interfaces.txt`。表中位于回环和通配地址的端口来自来宾 netstat，宿主监听另见 `host-ss.txt`。各次转发端口均已随 VM 退出释放。

## 5. 兼容性边界与错误

- 原厂内核在 virt 上没有可见串口输出。成功的是通用 ARM Linux 内核运行原厂用户空间。缺少厂商 /proc/sysinfo、板级设备描述与相应硬件，原始网络启动逻辑报告 `This piece of software requires at least one Ethernet port`。实际 HTTP 依赖临时 /init 配置的 virtio 网卡。
- 当前通用内核的网络过滤模块没有随固件提供。串口中出现 `modprobe: can't change directory to '6.1.0-50-armmp': No such file or directory` 和 iptables 表初始化错误。不能据此评估真实设备的网络策略。
- `console.log` 第 346–356 行记录启动时的 S280update。它输出 `No backup found`，随后 `/proc/sysinfo/partitions/root*/mtdIndex` 缺失，挂载 /dev/mtdblock 失败。虽然脚本最后打印 `Software has been installed successfully`，第 520 行仍显示 `Start eMMC setup: missing`。该消息来自开机收尾分支。本次无真实 MTD、eMMC 或持久化双分区，也没有运行一次升级事务，无法确认写入、分区切换或重启后状态。

## 6. 复现与证据

从客户端重跑可使用下列命令。脚本只针对本样本，先检查哈希，并要求工作目录尚不存在。新日志位于 out/replay-日期时间-PID/，不会覆盖本次结果。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-22/out/commands.sh'
```

- `commands.sh` 串联本次实际用到的辅助脚本和参数。各步骤在服务器执行过，汇总后的重放脚本做了语法检查，未再全程重放。原始工具、QEMU 工程、内核及模块均在原路径只读使用。
- `summary.json` 对照各轮结果。首轮看 `boot.json` 和 `harness-console.log`。后续每个子目录的 `run.json` 含时间、QEMU 与 curl 命令、PID、退出状态。原始串口、QEMU 标准错误、独立采集口分别见 `console.log`、`qemu.log`、`observation.log`。采集口记录历次快照，netstat、interfaces、processes、logs、uptime 各 txt 文件是末次抽取。空的 stderr 表示该条命令没有标准错误。
- 顶层 `console.log`、`netstat.txt`、`host-ss.txt`、`interfaces.txt`、`processes.txt`、`probes.txt` 和 `index.txt` 为最后一轮 `preinit/` 对应文件的逐字节副本。可在服务器上执行 `bash ~/lab_runs/B16-22/out/verify.sh` 复核。
- 本任务各轮依次运行。控制器在采集后向自己的 QEMU 发 SIGTERM 并等待退出。原厂内核尝试由 timeout 终止。17:58:48 完成清理，`pgrep -a qemu-system` 无本任务进程，其他任务仅保留进程号与程序名，未干预。已删除 _work/，样本 SHA-256 前后一致，见 `cleanup.txt` 和 `verification.txt`。
