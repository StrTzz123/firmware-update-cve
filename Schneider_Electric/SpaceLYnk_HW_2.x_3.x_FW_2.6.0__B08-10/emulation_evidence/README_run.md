# B08-10 · spaceLYnk 2.6.0 HW 2.xx / 3.xx 启动记录

在 Tsinghua 的 `~/lab_runs/B08-10/` 执行。**QEMU 全系统启动已进入固件用户态，原厂 rcS 执行完毕，HTTP 与 HTTPS 均到达认证入口。** 使用通用 ARM 内核和内存根文件系统。未验证原机引导链、持久化分区、物理总线、登录后页面或刷写升级。两轮 VM 已依次退出，本文的端口均为当时的临时映射。

首轮结果见 `boot.json`，自建 VM 的结果见 `result.json`。主机时间为 UTC+8，来宾日志为 UTC。自建 VM 运行时间为 2026-12-29 02:55:35 至 02:56:36（主机时间）。

## 样本与解包

- 样本 SHA-256 为 `01b7dd092d5e6cd43ae5901c93e3f9d59bbb69510ae460bdfe9ecf5b534066f3`。前后校验一致。
- 7z 解出 3 份 PDF 和 `spaceLYnk-2.6.0_hw2.xx_hw3.xx.img`（18,268,030 字节）。IMG 起始 12 字节为 `SLX6 1637813`。binwalk 在从零开始的偏移 1,637,825（0x18FDC1）识别出 gzip。截取该位置至文件末尾，gzip 解出 24,186,880 字节的 GNU tar。解到 `_work/rootfs/`，含根目录共 1,792 个 tar 条目。未采用镜像前段作引导内核。
- `layout.txt` 保存容器清单、头部、binwalk 结果、完整 tar 路径与权限、链接、主要程序的 file 和 readelf -h 输出及分层哈希。BusyBox、Nginx 等为 ELF32 小端 ARM EABI5 硬浮点，解释器为 `/lib/ld-musl-armhf.so.1`。`/sbin/init` 指向 BusyBox。`/sbin/sysupgrade` 是 shell 脚本。
- 工作目录和缓存都放在任务目录中。原始样本、探测器、IotAgentQemu 代码和外部内核均未改写。

## 第一轮 · 指定探测器

在 `~/IotAgentQemu` 使用 iotverify Python 运行 `emu_boot_probe.py --rootfs …/_work/rootfs --probe "GET /" --json …/out/boot.json`，完整调用在 `probe.sh`。用法见 `help.txt`。脚本退出码 0，但 JSON 中的 `outcome` 为 `BootFail`，`ok=false`，耗时 56.491 秒。识别为 armhf、UCI、`/usr/sbin/nginx`。回环转发 37589 → 80、55069 → 443、34815 → 8080。原文见 `boot.log` 和 `boot.json`。

```text
no TCP listener on guest port 80
ConnectionResetError: [Errno 104] Connection reset by peer
```

静态复查得到 `web_daemon_cmd '/usr/sbin/nginx'`、`web_config_files ()`、`companion init daemons []`。固件的 S45nginx 会创建运行目录、生成自签证书、准备配置，并运行 `nginx -c /tmp/nginx.conf`。首轮可能缺少这些准备步骤。探测器没有导出 Nginx 的启动错误，无法据此确定唯一根因。配置和脚本依据在 `init-info.txt`。

## 第二轮 · 固件原有启动流程

1. `build.sh`、`mkinit.py` 从相同的 tar 内容和元数据打包 newc initramfs。加入初始 console、null 设备节点、内核匹配的模块和 `/lab` 启动与观察脚本。仅在内存镜像的 inittab 末尾追加 `::once:/bin/touch /tmp/rc-finished`，用于判断 sysinit 是否返回。原有 sysinit、rcS、服务脚本、页面与认证配置均保留。
2. 使用 QEMU 10.2.1，ARM virt、Cortex-A15、单核 TCG、512 MiB，内核 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。未挂接宿主磁盘或目录。内核、模块、initramfs 的哈希和工具版本在 `build.log`。完整启动命令、PID、curl 命令及退出记录在 `run.log`。
3. 内核从 `rdinit=/lab/start` 进入。用 `module.S` 编译的 ARM 小程序通过 finit_module 加载 virtio_mmio、failover、net_failover、virtio_net、virtio-rng，五项均返回 0。随后执行固件 `/etc/preinit` → `/sbin/init`（PID 1）→ `/etc/init.d/rcS S boot`。未手工拉起 Nginx。脚本安装和配置了 fbeditor20、touch，生成了证书。
4. `console.log` 为串口全量输出，包含内核启动、sysinit、状态快照和 logread。来宾 uptime 10.89 秒时已见 Redis，26.51 秒时仍在安装应用，34.74 秒时首次采样到 80、443。44.45 秒时已见 rcS 返回标记，56.82 秒时再次确认监听。采样时间只给出观测上界。
5. 来宾 `eth0` 由固件配置为 192.168.0.10/24，MAC 52:54:00:08:10:01，`lo` 为 127.0.0.1。QEMU 用户网络使用 `restrict=on`，仅转发下表的两个 TCP 端口到服务器回环地址。`ifconfig.txt` 含接口与路由，`ss-host.txt` 和 `forwards.json` 记录转发。

| 来宾绑定 | 进程 / 用途 | 主机端点 |
| --- | --- | --- |
| TCP 0.0.0.0:80 | Nginx HTTP | 127.0.0.1:44279 |
| TCP 0.0.0.0:443 | Nginx HTTPS | 127.0.0.1:38445 |
| TCP 127.0.0.1:6379 | Redis | 无转发 |
| UDP 0.0.0.0:5353 | Avahi，spaceLYnk.local | 无转发 |
| UDP 127.0.0.1:999、2828 | Lua，ipblocker、Modbus 插件 | 无转发 |
| UDP 127.255.255.255:6720 | Lua，场景、组监控和 Modbus 进程 | 无转发 |

`netstat.txt`、`ps.txt`、`syslog.txt`、`nginx.log` 从最后一组串口快照按字节截取。netstat 将 PID 373 显示为 nginx.conf，ps 确认其为 Nginx 主进程。还可见 crond、D-Bus、ntpd 等进程。早期 ntpd 使用了变化的 UDP 源端口。未见固定 UDP 123 监听。最后的 Nginx 错误日志为空。

## HTTP 核验

从服务器本机对回环转发端口使用 curl，Host 为 192.168.0.10，HTTP/1.1，关闭代理，不跟随跳转，不提供凭据。HTTPS 使用 -k 配合自签证书，观测到 TLS 1.3、CN=spaceLYnk。该测试未验证证书信任链。

| 方法与路径 | HTTP | HTTPS | 正文或响应头 |
| --- | --- | --- | --- |
| GET / | 200 OK | 200 OK | 113 字节，均与解包的 /www/index.html 逐字节一致。HTML meta refresh 指向 /apps/ |
| GET /apps/ | 401 Unauthorized | 401 Unauthorized | WWW-Authenticate 为 Basic realm="spaceLYnk" |

四次 curl 均退出 0。`probes.txt` 汇集命令、详细连接信息和响应。`http/*.response` 为 curl -i --raw 的原始标准输出，保留 HTTP 头和分块格式，`http/*.trace` 为对应标准错误。未提交登录或升级请求。

## 非致命错误与适用范围

```text
rootfs: Unknown parameter 'nodelalloc'
mount: mounting /dev/root on / failed: Invalid argument
sysinit: Failed to initialize libusb: LIBUSB_ERROR_OTHER
sysinit: killall: gpiod: no process killed
sysinit: lua: /etc/openvpn/boot.lua:0: attempt to index a nil value
```

- preinit 尝试用 ext4 选项重挂载内存根文件系统，内核拒绝 nodelalloc。当前根目录可写，服务继续启动。没有仿真真实闪存分区或跨重启保存数据，无法据此确认升级写盘与回滚。
- virt 机型未提供目标板的 USB 和 GPIO 外设。未确认实际 KNX 或其他总线通信。OpenVPN 脚本出现 Lua 空值异常，具体缺失项未确认。Avahi 报 NSS 支持与 resolv.conf 警告，之后报告 Web 服务发布成功。原文和堆栈在 `console.log`、`syslog.txt`。
- `qemu.log` 中的 signal 15 是采集结束后由运行脚本主动停止 VM，QEMU 退出码为 0。两轮启动顺序执行。只检查和管理本任务进程。共享主机上的其他 QEMU 未作处理。

## 复现与清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-10/out/commands.sh'
```

`commands.sh` 汇总本次分步命令，依次运行解包、指定探测、自建 VM 和结果核验。复现会检查样本哈希，独占新建的 `_work/` 并写入单独的 `out/run-日期时间-PID/`。端口动态分配。复现脚本在第 4 次等待快照后会检查两个 Web 监听是否已出现，以免机器负载较高时过早发起请求。本次实跑在该快照已看到两项监听。脚本做过语法检查，未另行重跑整套流程。

`verify.py` 已在清理前完成 PID 1、rcS 返回、首页一致性及认证响应检查。清理后通过 `pgrep -a qemu-system` 检查任务目录和两个已记录的 VM PID（3838864、758762），匹配数 0。`qemu.before.txt` 和 `qemu.after.txt` 仅保留共享主机进程的 PID 与程序名。`ss-after.txt` 显示五个临时端口均已释放。样本前后摘要、清理记录见 `sample.*.sha256`、`cleanup.log`。已删除 `_work/`。
