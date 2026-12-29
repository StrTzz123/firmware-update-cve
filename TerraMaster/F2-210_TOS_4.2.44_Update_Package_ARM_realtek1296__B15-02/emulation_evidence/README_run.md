# B15-02 · TOS 4.2.44 全系统仿真记录

2026-12-28，在 Tsinghua 的 Linux 主机 `manakaao` 上执行。目录为 `~/lab_runs/B15-02/`。时间以宿主 `run.log` 的 UTC 为准，串口方括号内为来宾开机秒数。来宾服务自行设置时区，日志按原样保留。

## 验证范围

**固件用户空间完成初始化，Web 初始化向导可访问。** 最终串口第 807–809 行记录了 `S99tosboot` 收尾和 `procd: - init complete -`。 QEMU 运行 ARM64 Linux，使用样本的 `/sbin/init`、`/sbin/procd` 和 `/etc/rc.d/S*`，由固件自己拉起 Web 服务。仅做只读 GET。没有提交向导、创建用户、登录、导入磁盘或执行升级。

采用通用内核和内存根文件系统。没有接入原机启动盘、NAS 数据盘或 RAID。串口的 `start RAID core failed` 及 `init: - switch root -: bootdev is not ready` 表明未切到设备上的 RAID 根分区。随后固件在当前 rootfs 继续初始化。原厂 `xt_iprange` 模块报告 `version magic` 不符，模块目录指向 `4.4.18-g8bcbd8a-dirty`，此处运行 `6.1.0-50-arm64`。不能据此判断存储、板级驱动、持久化或升级回写流程可用。

## 样本与环境

- `sample.fw` 为 XZ 压缩的 GNU tar，154,184,540 字节，解压后 379,648,000 字节。内含 `TOS3_A1.0_4.2.44`，型号字段为 `A1.0`，构建标记为 `2403260950`。
- SHA-256 为 `3addefe365c72dbc4f67d8845f97db25d373282f925da338a4257ff28a13acbd`。原件只读使用，首次记录见 `01-native/input.txt`。
- `layout.txt` 有 11 个主要文件的 `file`、`readelf -h` 结果，以及外层 7,776 项和内层 Web 包 2,895 项、PHP 包 273 项的清单。init、BusyBox、nginx 和 PHP-FPM 都是小端 ELF64 AArch64，动态解释器为 `/lib/ld-linux-aarch64.so.1`。
- 命令行的 `--probe "GET /"` 由原工具处理。它判断 `web_daemon=/usr/sbin/nginx`、`supported_by_substrate=false`，返回 `UnsupportedArch` 和退出码 1。这个分支在启动 VM 和打开 JSON 文件前返回，无 host_port、探测响应。将标准输出 `boot.log` 中的完整 JSON 逐字节复制成 `boot.json`，另存 `boot.exit`。自建 QEMU 的结果在 `vm.json`，二者分开记录。
- QEMU 10.2.1，`virt`、Cortex-A57、2 个 vCPU、TCG、2 GiB，串口 `ttyAMA0`。从清华镜像获取 Debian bookworm ARM64 安装器的 `linux` 和 `initrd.gz`，按同镜像的 SHA256SUMS 核对。只使用内核和 virtio_mmio、failover、net_failover、virtio_net 四个匹配模块。来源与校验见 `kernel.log`、`debian.sha256`、`deps-check.log`。
- `mkinitramfs.py` 用 tar 内的原始模式、属主和软链接生成 newc。外层 `/usr/www` 仅有版本文件，将样本内 `/usr/@appweb/www.bz2` 的内容展开到来宾的 `/usr/www`。该文件实际为 XZ tar。保留外层 nginx 和 PHP-FPM，未用 `/mnt/bootdev/php7-all.tar` 覆盖它们。未运行样本的 `install`。
- `guest-init.sh` 作为最初的 `/init`，准备挂载点及网卡，设置 `INITRAMFS=1`，在后台采样后执行 `exec /sbin/init`。最后两轮还从来宾 `/etc.default` 补入缺失的 `passwd`、`group`、`.default.sys`、`config/system`、`base/nasdb`、`TZ`、`localtime`、`mtab`、`fstab`、`resolv.conf`，保留现有文件。所有来宾改动随关机丢弃。

## 逐轮结果

| 证据目录 | 变动和观察 |
| --- | --- |
| `01-native/` | 未补默认文件。内核和 init 运行，PID 1 进入 procd。约 74 秒时仍仅见 ubus 的 Unix 套接字，没有 TCP 监听。HTTP、HTTPS 的 curl 退出码分别为 56 和 35。|
| `02-diagnostic/` | 增加启动调试，发现 `Failed to connect to ubus`。在来宾内单独调用原厂服务脚本，Redis 启动，nginx 和 PHP-FPM 因用户解析失败退出。原文见该目录 `console.log` 第 537–555 行，curl 仍失败。|
| `03-factory/` | 仅在来宾中补齐上述默认文件。procd 成功连到 ubus 并执行 S 脚本，备用手动启动分支未进入。经 127.0.0.1 的 57877、48845 端口分别收到了 HTTP、HTTPS 200，初始化向导返回 200。|
| 当前目录 | 清空上轮工作区后，使用 `commands.sh` 从样本和缓存重新构建。去掉手动启动分支，采样进程只记录状态。|

第二轮直接错误如下，对照后两轮可见补齐运行时配置解决了启动阻塞。多项文件一并恢复，不能把 ubus 失败归因于某一个特定文件。

```text
nginx: [emerg] getpwnam("root") failed (2: No such file or directory) in /etc/nginx/nginx.conf:1
grep: /etc/passwd: No such file or directory
[28-Dec-2026 12:20:47] ERROR: [pool TOS] cannot get uid for user 'root'
[28-Dec-2026 12:20:47] ERROR: FPM initialization failed
```

## 最终复跑的服务和页面

来宾为 `10.0.2.15`，网络使用 QEMU 用户模式 `restrict=on`。宿主只在服务器自身的 IPv4 回环地址转发 nginx 两个端口。串口第 259–265 行为存储错误，第 367–369 行为 ubus 连通和启动 S 脚本，第 373 行开始为开机 40.20 秒的采样，此时 nginx、PHP-FPM 和 nasips 已在运行，`S99tosboot` 尚未完成。第 507–509 行显示 ubus 查询成功、固件生成完成标志。53.31 秒的采样已见下表各项。

| 来宾监听 | 进程 | 此轮宿主转发 |
| --- | --- | --- |
| TCP 8181 | nginx，HTTP | `127.0.0.1:60013` |
| TCP 5443 | nginx，HTTPS | `127.0.0.1:46757` |
| TCP 80、443，UDP 57057 | nasips | 无 |
| TCP 6379 | redis-server | 无 |
| TCP 5050 | TOSDeamon | 无 |
| `/tmp/php-fpm1.sock` | PHP-FPM，nginx 的 FastCGI 上游 | 无 |
| `@/var/run/ubus.sock` | ubusd | 无 |

`netstat.txt` 由串口中带标记的 `netstat -lntup` 和筛选后的 `netstat -lx` 原文组成。程序名按当时的权限显示。`host_ss.txt` 只记录这两个转发。端口为该次运行动态分配，停止 VM 后即释放。

| 请求 | 结果 | curl 原始输出 |
| --- | --- | --- |
| HTTP `GET /` | 200，TOS Loading | `http.raw` |
| HTTPS `GET /` | 200，TOS Loading | `https.raw` |
| HTTP `GET /databack/complete` | 200，Content-Length 为 0，符合空标志文件 | `complete.raw` |
| HTTP `GET /Enter.php` | 302，Location 为 `/wizard/` | `enter.raw` |
| HTTP `GET /wizard/` | 200，标题 Initialization | `wizard.raw` |

首页返回的是等待页。后续请求按页面引用和同源重定向逐项验证，确认可到达初始化向导。请求均来自宿主 curl，未在浏览器执行 JS。没有把 80、443 的 nasips 监听认作已验证的 nginx 页面。HTTPS 使用 `--insecure`，只验证 TLS 连接和 HTTP 内容，没有验证证书链和主机名。

`probes.txt` 和 `ui-probes.txt` 保存命令、输出和返回码。每份 `.raw` 是 curl 的 `-i --raw` 标准输出，含响应头和未经 curl 解码的正文。每份 `.stderr` 是同名请求的标准错误。两个失败轮次的空响应文件与对应错误一并保留。`console.log` 为原始串口流，含内核、启动、进程、网卡、监听及服务日志。QEMU 自身的标准错误在 `qemu.log`，包括采集结束时的 SIGTERM。

## 复现和清理

执行下面的命令会在服务器重新解包、运行原探针、构建来宾、启动一台 VM、等待固件标志、发起五次 GET 并退出。脚本已在远程 Linux 主机 `manakaao` 上验证，后续运行会新建 `out/replay-*`，保留当前记录。若 `_work` 已存在，脚本会在创建目录时退出，以免覆盖另一轮运行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-02/out/commands.sh'
```

`arm64.tar.xz` 为复跑保留的 8.7 MiB Debian 内核和四个模块，不含样本文件。完整下载命令在脚本注释中，回放使用已校验的缓存，避免依赖镜像的 current 版本。`versions.txt` 记录宿主工具版本。`qemu.cmd` 记录本轮真实参数，单独执行需要先重建 `_work`。前三轮各目录保留了当时的来宾脚本、启动器和完整日志，目录移动前的绝对路径仍按原样出现在历史命令中。

本任务四轮 QEMU 串行执行，每轮由启动器发送 SIGTERM 并等待子进程退出。最终复跑的 PID 为 625445，用时 92.46 秒，进程退出码为 0。进程检查只对本任务目录和所启动的 PID 判断，服务器上的其他任务未改动。最终检查见 `cleanup.log` 及 `verification.txt`。未保留 VM、转发、展开的 rootfs 或临时内核目录。
