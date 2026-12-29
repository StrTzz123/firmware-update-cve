# DNS-320L 固件 QEMU 启动记录

2026-12-28，在 Tsinghua 远程 Linux 上执行。路径为 `~/lab_runs/B02-02/`，以下日志名均相对 `out/`。时间以服务器 UTC+8 为准。最终一次运行从 22:21:51 到 22:22:59。来宾设置了自己的时区，串口和 HTTP 时间可能不同。

## 可用范围

QEMU 全系统启动已进入固件用户态。ARM virt 上的 Linux 6.1.0-50-armmp 启动后，预备脚本交给原厂 BusyBox 1.20.2 的 `/sbin/init`，执行 `/etc/rc.sh` 和 `system_init`。来宾运行约 62 秒时，两个原厂标志 `/tmp/boot_finished` 和 `/tmp/system_ready` 均已出现。HTTP 和 HTTPS 根路径都返回固件附带的登录页。

适合复测首页兼容性。原机 Linux 2.6.31.8、板级寄存器、MCU、NAND/MTD、JFFS2 配置持久化及真实硬盘没有完整复现。本次仅请求 `GET /`，没有提交登录、调用升级、刷写或重启验证。不能由首页成功推断 CGI、存储或升级流程可用。

## 最终观测

| 来宾服务 | 来宾监听或绑定 | 服务器本机转发及结果 |
| --- | --- | --- |
| lighttpd/1.4.28 | TCP 80，IPv4 与 IPv6 | `127.0.0.1:55529`，HTTP/1.1 200 OK |
| lighttpd/1.4.28 | TCP 443，`192.168.0.32`、回环及 IPv6 | `127.0.0.1:44355`，HTTPS 验证通过，HTTP/1.1 200 OK |
| php-cgi | TCP `127.0.0.1:5555` | 仅来宾回环 |
| avahi-daemon | UDP 5353、55764 | 未转发 |
| mserver、ddp | 分别为 UDP 24629、62976 | 未转发 |
| and | UDP 24680，组播 `224.0.0.1` 与 `224.0.0.10` | 未转发 |

- `egiga0` 的 DHCP 租约为 `192.168.0.32/24`，另有 `lo`。`guest.log` 第 102–263 行包含最终进程、接口、挂载、Web 配置节选、`netstat -lntup` 和内核套接字表。还观察到 xmldb、system_daemon、crond、syslogd、D-Bus、lighttpd-angel 等。`netstat.txt` 为原样截取，`host-ss.txt` 只显示 QEMU 在服务器回环地址上的转发。
- `probes.txt` 和 `probes-https.txt` 保存 curl 的原始响应头和正文，每份 11,240 字节。两次退出码均为 0，对应 `.stderr` 为空。两份正文都与 `/usr/local/modules/web/pages/login.html` 的 10,890 字节完全相同。SHA-256 为 `102cd2f04219020f0f341947c2ebb8d8db8cf72da6f3a3781a323fa433d01de9`。运行时文档根目录为 `/var/www/`，对应 `/var/www/web/login.html`。
- `run.json` 记录时间、PID、端口、完整 curl 命令和结果。`runner.log` 为运行器输出，`verify.txt` 为复核结果。端口为当次动态分配，关机后已释放。UDP 端口仅为快照，未做协议探测。

## 样本与解包

`sample.fw` 共 45,070,960 字节，SHA-256 为 `2e4b64890c503fe6e529e9de67c01bee245303d1fc8141d853239a42a628e86c`。7z 打开 ZIP，得到 `DLINK_DNS320L(LW).1.09b06(3.07.0111.2017)`。下表偏移相对该内层文件，单位为字节。

| 分段 | 起始偏移 | 段长 | 用途 |
| --- | ---: | ---: | --- |
| kernel | 128 | 2630616 | uImage 包装的 ARM zImage，版本 2.6.31.8 |
| ramdisk | 2630744 | 1750440 | uImage、gzip、ext2，提供 /bin、/etc、/sbin 等基础目录 |
| volume | 4381184 | 40695808 | 跳过 2048 字节后，从 4383232 开始是 SquashFS v4，放在 /usr/local/modules |
| extra | 45076992 | 9600 | gzip tar 的 default 目录，为 /usr/local/config 提供初始值 |

`unpack.sh` 读取开头 8 个小端整数。两个 uImage 都按各自头中的载荷长度截取并校验 CRC32，避免尾部填充。首次按整段校验失败的原文在 `header_first.log`，直接读 volume 的报错在 `volume_first.log`。`debugfs rdump` 以普通用户导出 ext2，`ramdisk.log` 保留宿主无法还原属主的警告，构造 initramfs 时统一设 uid/gid 为 0。

`unsquashfs` 能显示超级块，但不支持 LZMA 解压，见 `unsquashfs_first.log`。`read_sq.py` 按此样本的 5 字节 LZMA1 头读取元数据、数据和片段，检查长度并核对 2,705 个 inode。`layout.txt` 包含归档清单、分区、合并后的 2,571 个普通文件、172 个符号链接、264 个目录及主程序的 `file` 和 `readelf -h`。BusyBox、Lighttpd、PHP-CGI 等为 32 位小端 ARM EABI5，解释器 `/lib/ld-linux.so.3`。`profile.json` 记录 armel 和 glibc。`environment.txt` 保存版本、内核及主要文件散列。

## 启动过程与故障

1. **指定工具**。在 `~/IotAgentQemu` 运行 `probe.sh` 中的命令，根目录为 `~/lab_runs/B02-02/_work/rootfs`。`IOT_QEMU_ARM` 指向 `arm-isolated`，只给用户网络增加 `restrict=on` 并记录串口。实际参数见 `harness-argv.txt`。工具识别出 `/usr/local/modules/sbin/lighttpd`。`harness-serial.log` 第 193–196 行依次出现 `can't create /dev/null: Read-only file system`、`__MVP_READY__`、`can't open /dev/ttyAMA0: no such file` 及 `Kernel panic - not syncing: Attempted to kill init!`。准备标志早于 PID 1 退出，随后串口命令超时。原始异常与退出码见 `boot.log`、`boot.exit`。**工具在写 JSON 前异常退出**。`boot.json` 是 `profile.py` 根据日志补记的摘要，`outcome`、`host_port` 均为 null，无 HTTP 响应。参数中的 45857、47565、59619 仅为配置的转发端口。
2. **第一次手工引导**。`vendor/` 保留原厂启动脚本未经来宾改写时的结果。固件已创建 `boot_finished`，但 BusyBox 报 `ip: applet not found`，eth0 未改名，DHCP 找不到 egiga0。证书生成报错，Lighttpd 读取 PEM 失败并退出，curl 退出码 28。串口还出现 `get RTime timeout`、时间回退至 1999 年、`Push Power off key` 和 `Push Reset default key`。没有操作实体按键。
3. **第二次手工引导**。`dhcp/` 记录改用固件自带 `/usr/local/modules/sbin/ip`、调整终端及跳过部分硬件调用后的结果。HTTP 通过 `127.0.0.1:57527` 返回原厂登录页。仅预放测试证书到配置目录未能保证最终使用它。`127.0.0.1:33667` 上的证书名称不匹配，curl 退出码 60，原文见 `dhcp/probes-https.stderr`。
4. **最终手工引导**。`build.py` 生成可写 newc initramfs，提供控制台设备节点、同版本 virtio 模块以及原包的 `/usr/local/tmp/image.cfs`。`start` 挂载 proc、sysfs、devtmpfs，加载模块，改名网卡并预设地址，随后固件 DHCP 获得同一地址。来宾 RAM 中将 inittab 的 ttyS0 改为 ttyAMA0，跳过 `chk_io` 和板载 `rtc -b/-a/-l`，保留虚拟机时钟。在 `operate_auth -l -r` 后安装 `test-cert.sh` 生成的两天期自签测试证书，未修改 Web 二进制或页面。`guest.log` 中 `TLS test file cmp exit=0`，curl 用 `--cacert` 校验这张证书。该结果只覆盖本地测试证书。临时私钥随 _work 删除。
5. **剩余故障**。`console.log` 第 226–259 行有闪存缺失、`Bus error`、JFFS2 挂载失败和旧模块版本不符。原厂驱动要求 2.6.31.8 ARMv5，运行内核为 6.1 ARMv7。第 320 行在磁盘检查输出后有 `Segmentation fault`，日志未标明具体进程。还存在 `op_server: not found`、USB/SCSI 路径缺失和反复的 `error: write`，未逐一定位。第 539 行显示 Web 服务启动。QEMU 使用受限用户网络，固件输出的外部地址查询命令不代表联网成功。

## 复现与清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-02/out/commands.sh'
```

默认按顺序执行解包、指定工具、最终手工引导和校验。`--manual` 直接复现最终方案，`--all` 还会重放两次中间尝试，`--extract` 仅核对解包。复现结果另存到 `out/replay-*/logs/`。各阶段脚本已分别执行，汇总脚本做过语法检查和 `--extract` 复跑，`layout.txt` 逐字节一致，见 `replay-test.log`。各轮完整参数可查 `qemu-command.txt`，需要新建临时文件，应通过汇总脚本重启。

所有尝试均串行，手工引导未连接物理磁盘。`observe` 仅采集来宾状态，`run.py` 在取证后终止并等待自己的 QEMU 子进程。`cleanup.txt` 记录 `pgrep -a qemu-system` 按任务目录和 PID 的复核，未停止其他任务。`_work/` 已删除，`sample.before.sha256` 与 `sample.after.sha256` 相同。
