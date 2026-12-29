# B09-29 · SMG500 3.20.5.4900 的 QEMU 全系统仿真

**结论为部分启动。** 固件自带的内核、BusyBox init、应用安装脚本和原厂 Web 服务均已运行。来宾内的首页能稳定重定向到登录页。默认网络策略下，服务器上的 curl 访问转发端口超时。只在来宾内临时允许 QEMU 网关与 TCP 80 双向通信后，服务器成功取得登录页。撤销后再次超时。

板卡 GPIO、帧处理和 PCM 硬件未复现。`mgapp` 反复因硬件初始化失败退出，`sysmon` 也持续报板卡驱动错误。此结果可验证未登录 Web 入口。没有提交凭据、上传固件、触发升级或验证通话业务，也没有验证 HTTPS 握手、网页脚本执行或登录后的功能。

## 主要记录

以下路径相对于清华服务器的 `~/lab_runs/B09-29/out/`。最终复跑在 2026-12-28 20:21:06 至 20:22:10 UTC 完成。来宾没有可用 RTC，启动脚本把时钟设到构建日期附近。HTTP Date 和串口中的来宾日期不能作为实验时间。

| 文件 | 内容 |
|---|---|
| [layout.txt](layout.txt) | 5,788 行。包括样本与各组件的 SHA-256、封装格式、ELF 头、根目录树、应用及嵌套归档清单 |
| [boot.log](boot.log) · [boot.json](boot.json) | 指定工具的原始异常、由日志整理的失败记录。退出码在 `boot.exit` |
| [qemu.json](qemu.json) · [lab-web.log](lab-web.log) | 手工启动的结果、每次 curl 的主机时间、耗时、退出码和响应长度 |
| [console.log](console.log) · [observer.log](observer.log) | PL011 串口原文、独立 virtio 控制台采集的来宾 IP、进程、挂载、网络计数及应用错误 |
| [netstat.txt](netstat.txt) · [ss-host.txt](ss-host.txt) | 最后一次来宾 `netstat -lntup` 和服务器对应端口的 `ss -lntp`。八份来宾快照在 `lab-web/netstat-*.txt` |
| [probes.txt](probes.txt) · [login.http](login.http) · [guest-http.txt](guest-http.txt) | 服务器收到的首页响应、登录页响应和来宾内部首页响应，均保留响应头及正文 |
| [lab-web/qemu.cmd](lab-web/qemu.cmd) · [commands.sh](commands.sh) | 最终 QEMU 参数和可重建临时盘、启动与回收虚拟机的脚本 |
| [validation.txt](validation.txt) · [qemu-after.txt](qemu-after.txt) · [sample-check.txt](sample-check.txt) | 结果一致性检查、进程和清理记录、样本复核 |

## 样本与解包

- `sample.fw` 共 50,290,759 字节。SHA-256 为 `db9f89a88e0eaff5d829f7ca2d2210371ad0722ad9dc426c160f7c15a5ac6038`。镜像内 `BOARD_NAME=smg500`，`SOFTTYPE=sip`，`BUILD=3.20.5.4900`。
- `verify/prepare.sh` 将 gzip 外层展开为 GNU tar。`image/smg500_kernel` 是 ARM64 Linux 4.4.52 Image。`image/smg500_initrd` 为 U-Boot legacy ramdisk，除去 64 字节头再解 gzip 可得 128 MiB ext2。`debugfs rdump` 提取到 `_work/rootfs`。普通用户无法还原原文件属主，警告原文在 `rdump.log`。启动沿用 ext2 镜像及其元数据。
- `smg500_fs` 和 `smg500_fs_upd` 是单独的 gzip tar，分别提供 `fs/` 和 `fs_upd/`。`/sbin/init` 链接到 BusyBox。`file` 和 `readelf -h` 确认 BusyBox、`webspp`、`mgapp`、`networkd` 等为 ELF64 小端 AArch64，动态解释器为 `/lib/ld-linux-aarch64.so.1`。见 `layout.txt` 第 124、188、209、911 行附近。根树从第 1079 行开始，两份应用包清单分别从第 3583、3628 行开始。

## 启动过程及失败定位

1. 在 `~/IotAgentQemu` 运行指定工具，参数为 `--rootfs ~/lab_runs/B09-29/_work/rootfs --probe "GET /" --json ~/lab_runs/B09-29/out/boot.json`。`discover_firmware_profile` 调用 UCI 解析器处理 `etc/config/cfg.yaml` 时抛出 `ValueError: UCI package name 'cfg.yaml' is not addressable on the uci bus`。进程退出 1，尚未创建虚拟机或分配 host_port。原工具未生成 JSON。`prepare.sh` 根据原始日志另存 `HelperException`，`host_port` 为 null，`probes` 为空。
2. 直接用 `qemu-system-aarch64` 加载原厂内核和去掉 U-Boot 头的 initrd。`verify/stock/console.log` 第 222–291 行出现 `Unable to handle kernel NULL pointer dereference`，PC 为 `ReadFramer`，调用栈包含 `qfalc_initialize` 和 `device_init_module`，随后 `Kernel panic - not syncing: Attempted to kill init!`。只跳过 `device_init_module` 后又在 `pcmex_init_module` 崩溃，见 `verify/first-skip/console.log` 第 216–274 行。两次因 panic 触发重启，QEMU 使用 `-no-reboot` 退出，退出码 0 不代表来宾成功。
3. 内核参数增加 `initcall_blacklist=device_init_module,pcmex_init_module` 后挂载根盘。`verify/root-only/console.log` 第 249、291–294 行显示四个 `/dev/mmcblk0pN` 都无法挂载。缺少应用分区时 `rc.params` 找不到安装脚本。该对照组在 18 秒主动限时结束，返回 124。
4. `verify/disk-virtio.sh` 依据 `/etc/init.d/rc.emmc` 构造带 MBR 的稀疏盘，1 MiB 对齐，四个 512 MiB ext4 分区依次挂到 `/boot`、`/tmp/fs`、`/tmp/fs_upd`、`/tmp/disk`。中间两区分别预置应用和更新资源。第一、四区初始为空，故 `/boot/config.tar` 不存在，沿用镜像默认配置。QEMU 使用磁盘快照。
5. `verify/ram.sh` 仅往 ext2 副本写入 `/verify-init`。它建立 `vda1…4` 对应的 eMMC 设备名链接，启动观察进程，然后 `exec /sbin/init`。QEMU 10.2.1 采用 `virt` 自带设备树、GICv2、Cortex-A72、TCG 双核和 1024 MiB 内存。没有执行 U-Boot 或加载实板设备树。`console.log` 第 249 行在内核时间 5.26 秒挂载根盘，第 283–286 行挂好四个分区，第 315–316、377–378 行运行两份安装脚本，第 1157 行记录 `INITING WEBSPP OK!`。`observer.log` 第 88 行记录 PID 1 为 init。
6. `console.log` 第 211–214 行报告 GPIO 和板卡初始化失败，第 1106 行起重复 `SYSMON:/dev/smg500: Could not open, err: No such device or address (6)`。`observer.log` 第 207 行及后续应用日志为 `app init: unable to initialize hardware`。QEMU virt 缺少 SMG500 专用外设，当前无法验证完整业务启动。`Install filesystem-update...` 仅表示启动时装载更新资源。

## 网络与 HTTP 实测

来宾 `eth0` 为 `192.168.1.2/24`，网关 `192.168.1.1`。固件给 `eth1` 配置了 `1.255.254.250/28`，此接口未转发。两块虚拟网卡均使用 `restrict=on` 的 QEMU 用户网络。唯一宿主转发为 `127.0.0.1:46697 → 192.168.1.2:80`。此端口仅在最后一次仿真期间有效。每次请求前检查监听 PID，curl 禁用代理并发送 `Host: 192.168.1.2`。对 `/login` 的请求沿用同一本机端口。

| 最终复跑距启动时间 | 状态与请求 | 原始记录 | 结果 |
|---|---|---|---|
| 32.55 s | 默认策略，GET / | `lab-web/curl-4.stderr` | 5 秒超时，退出 28，0 字节 |
| 38.58 s | 来宾临时规则生效，GET / | `lab-web/curl-5.http` | HTTP/1.0 302 Redirect，368 字节 |
| 45.13 s | 重复 GET / | `lab-web/curl-6.http` | 302，Location 为 `http://192.168.1.2/login` |
| 45.16 s | 按重定向请求 GET /login | `lab-web/curl-login.http` | HTTP/1.0 200 OK，4,053 字节，标题 Login |
| 51.25 s | 临时规则已撤销，GET / | `lab-web/curl-7.stderr` | 再次超时，退出 28，0 字节 |

`verify/management/observer.log` 中 `SRV_IN` 对 80 的 REJECT 计数从 1 增至 8，`SRV_OUT` 也有匹配源端口 80 的拒绝规则。最终复跑仅在一次性来宾的 `eth0` 上允许虚拟网关与本机 TCP 80 的请求和回包。`observer.log` 第 522–523、672–673 行记录临时规则启用和移除。没有修改服务器网络或防火墙。来宾分别对本机网卡地址和回环地址各发出两次 GET /，均返回 302。来宾 curl 和 netstat 的输出先写文件，再经 Base64 送出并解码，避免串口转换换行符。主机 curl 的 stdout、stderr 和退出码分别在 `lab-web/curl-*.http`、`*.stderr` 和 `*.exit`。

| 来宾监听范围 | 进程与端口 |
|---|---|
| 通配地址 | `webspp` TCP 80、443，`sshd` TCP 22，`telnetd` TCP 23 |
| 仅回环 | `dnsmasq` TCP/UDP 53，`epmd` TCP 4369，`beam.smp` TCP 24904（本轮），`mod_conf` 9944，`cfgmngr` 9977，`swctrl` 9978，`pa_h323` 9979 和 9980，`pa_ipnet` 9983 和 9984 |

除 TCP 80 外，仅记录来宾的监听信息。`verify/dual-nic/` 保存第一版双网卡顺序导致转发落在错误接口的记录。`verify/eth0/qemu.log` 保存调整顺序时一次参数重复的 `Duplicate ID 'aux' for netdev` 错误，未启动内核。已修正顺序和缺少串口文件时的错误处理。`verify/management/` 为修正后的默认网络对照，`verify/lab-web/` 为首次成功测试，端口 47017。两次成功测试均观察到撤销规则后转发超时。

## 复现与清理

从工作站执行下列第一条命令可重做工具探测、建盘、启动、请求和回收。第二条还会顺序运行内核与网卡对照组。两者都在清华服务器上操作，输出写到新的 `out/replay-*`。运行期间只需一个 B09-29 虚拟机实例。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-29/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-29/out/commands.sh --all'
```

本轮从已有实验退出后开始，探索阶段单独使用 `out/verify/_work/`，最终复跑使用 `_work/`。原有同名记录备份在 `prior/`，旧的 `baseline/`、`localweb/` 等目录保留。最终命令为 `bash out/commands.sh --record >out/record.log 2>&1`，该一次性模式防止覆盖已有结果。`verify/` 下的脚本是复现入口的依赖。

最终 QEMU PID 2394572 在采集结束后收到 SIGTERM，约 57.87 秒时由启动程序回收，退出码 0。未执行来宾关机流程。两处临时目录均已移除。`pgrep -a qemu-system` 未发现本样本实例，其他任务的虚拟机未操作。`verify/validate.py` 核对了 14 项结果，原始证据副本逐字节一致。
