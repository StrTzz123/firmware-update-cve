# B02-21 固件全系统仿真记录

实验于 2026-12-28 在 SSH 别名 `Tsinghua` 对应的 Linux 主机 `manakaao` 运行。所有路径均在远端。宿主记录为 UTC+8，固件控制台使用 GMT+6，HTTP Date 另有时区差异。串口中的内核秒数和 `guest.log` 各次 `/proc/uptime` 可用于比对启动阶段。

## 结论

**可启动到原厂用户空间的运行级别 3，Web 登录页可重复访问。** 原厂内核没有给出可用串口，成功的两轮都使用 ARM virt 和 Linux 6.1。首轮由交换芯片检测失败触发重启。第二轮在仿真副本停用 swctrl 后，QEMU 启动计时第 70、102、155 秒的三组请求都收到了根路径 302 和登录页 200，六份登录页正文逐字节相同。HTTPS 收尾仍有 curl 56 错误。第二轮由宿主在 156.03 秒主动结束，观察期间无来宾重启。此次结果可用于检查登录前的 Web 响应，无法证明实机升级流程或长期运行正常。

## 样本与运行环境

- `sample.fw` 共 40,297,320 字节，SHA-256 为 `df9634c82f34836cf55caf414e59d973250363bc3a37bc2dea2c77c01013a52e`。包内标识为 Eltex SMG1016M，SOFTTYPE=sip，版本 3.20.5，构建 3.20.5.4900。
- 外层为 gzip + GNU tar。解出的 `smg1016m_initrd` 解压后为 85,737,472 字节的 ext2 根文件系统，`smg1016m_fs` 与 `smg1016m_fs_upd` 分别是 gzip 压缩的 tar 应用包和附加包。实际 Web 主程序在前者的 `fs/webspp`，前端在 `fs/webs.tar.gz`。根文件系统单独解开时 `/usr/bin/smg` 为空。
- `file`、`readelf -h/-A` 确认 BusyBox、SysV init、webspp、mgapp 等是 32 位小端 ARM EABI5，ARMv5TE，动态加载器 `/lib/ld-linux.so.3`。详见 `layout.txt` 的各层目录清单、内嵌包清单、ELF 头和哈希。
- 使用 `debugfs rdump` 非特权导出。宿主不能还原文件属主，`extract.log` 原样保留 2,191 条 `Operation not permitted while changing ownership`。设备节点以 ext2 内的记录为准，`7z l` 清单保存在 `layout.txt`。打包 newc 时使用 uid/gid 0，应用包目录按原 tar 权限恢复，来宾挂载 devtmpfs。没有在宿主挂载固件或执行固件程序。
- QEMU 10.2.1。原厂为 Linux 2.6.22.18 ARM uImage，内核中有 `Feroceon-MV78XX0`、`smg1016m`。服务器 QEMU 机型清单中没有匹配的开发板，见 `platform.txt`，该文件也包含替代内核和模块的 SHA-256。

## 启动试验

1. 已读取 `emu_boot_probe.py` 源码，再于 `~/IotAgentQemu` 调用指定 iotverify Python，对 `_work/rootfs` 发起 `--probe "GET /"`。工具在分析 `/etc/config` 时走入 UCI 解析，退出码 1。原始异常为 `ValueError: UCI package name 'cfg.yaml' is not addressable on the uci bus`。此轮尚未创建虚拟机，没有 host_port 或响应，也没有生成原生 JSON。完整回溯见 `boot.log`，`boot.status` 和 `boot.json` 是根据退出码和回溯生成的补充记录，手工全系统结果另见 `results.json`。
2. 使用 `versatilepb`、ARM926 和原始 uImage、initrd 做限时试启动，无网卡。首次因 `no default audio driver available` 退出，改用 `-nodefaults -audio none` 后 12 秒超时，退出码 124，串口 0 字节。见 `vendor*.log` 与 `console.vendor*.log`。板级地址、启动参数或串口均可能不匹配，无法从空串口判断原厂内核的精确停点。
3. 两次自建启动均使用 `qemu-system-arm -M virt -cpu cortex-a15 -accel tcg -smp 2 -m 768M`、服务器已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和自制 cpio.gz。引导脚本载入同版 virtio_mmio、failover、net_failover、virtio_net、virtio_console 模块，使用固件默认的 eth0 地址 192.168.1.2/24，随后 `exec /sbin/init`。通过 ttyAMA0 采集串口，另由观察脚本通过 hvc0 输出进程、网卡、监听、挂载和校验值。两轮都由固件 SysV init 2.88 执行 rc.sysinit 与 rc.params。
4. 在来宾中按原始 ext2 元数据重建设备节点 `/dev/smg1016m`（字符设备 231:0），它只恢复节点，无法提供硬件驱动。对 `rc.params` 的两处 JFFS2 挂载增加回退，mtdblock6/7 挂载失败才将随包的 fs 和 fs_upd 目录绑定到 `/tmp/fs` 和 `/tmp/fs_upd`，由原厂 `install` 脚本安装。改动见 `rc.params.diff`。来宾内 `/usr/bin/smg/webspp`、`/home/web/index.html` 的 SHA-256 均与应用包相同，后者不同于初始 initrd 中的旧首页。
5. 首轮保留原始 inittab，证据在 `with-switch/`。首次 curl 尚处于安装阶段，连接被重置。进入运行级别 3 后，cfgmngr 就绪，webspp 监听 TCP 80、443。宿主第 70 秒通过 127.0.0.1 的 39141、35477 端口都收到了 302 转向 /login。HTTPS 读完响应时另报 curl 56。随后 swctrl 持续报交换芯片读取失败，出现 `Switch detection failed! Force restart!`，内核在 76.179820 秒打印 `reboot: Restarting system`。因使用 `-no-reboot`，QEMU 随即退出。该轮无法维持运行。
6. 第二轮仅在上轮的来宾文件树中注释 inittab 的 P13（swctrl），见 `inittab.diff`，其余启动项与两个安装脚本保持原样。串口显示 `INIT: Entering runlevel: 3`，进程表有 PID 1 `init [3]`，`/proc/1/exe` 指向 `/sbin/init`。来宾的 `runlevel` 命令单独输出 `unknown`，判定依据是前述串口和进程信息。配置服务就绪前 Web 日志短暂显示 `CFG IS NOT READY!`，随后出现 `config inited`、`Webs started.` 与默认证书生成成功的记录。

## 网络与兼容性

QEMU 使用 `restrict=on` 的用户态网络，仅转发 HTTP 和 HTTPS 到宿主 127.0.0.1。虚拟网段与物理网络隔离，无桥接、外部设备或宿主目录共享。`ports.json` 记录映射，`host-ss.txt` 只保存本次 QEMU PID 对应的宿主监听，`netstat.txt` 是来宾 `netstat -lntup` 的最近一次完整输出。下表中的地址和端口仅对第二轮运行期间有效。

| 来宾监听或绑定 | 进程 | 宿主转发和观察 |
| --- | --- | --- |
| TCP :::80 | webspp | 127.0.0.1:50357，HTTP |
| TCP :::443 | webspp | 127.0.0.1:41351，HTTPS |
| UDP 0.0.0.0:22222 | rtpproxy | 未转发 |
| TCP/UDP 127.0.0.1 和 ::1 的 53 | dnsmasq | 仅来宾回环 |
| TCP 127.0.0.1 的 4369、9977、9979、9980 | epmd、cfgmngr、pa_h323（后两项） | 仅来宾回环 |
| TCP 127.0.0.1 的 9944 | mod_conf | 仅来宾回环 |
| TCP 127.0.0.1 的 9985、9986、12791 | sorm_extractor（前两项）、beam | 仅来宾回环，beam 端口在两轮间不同 |

另有快照显示来宾回环 TCP 9997、9998、9999，进程列为 `-` 时不推定归属。保留 swctrl 的首轮还有回环 TCP 9978。进程表中可见 networkd、msgcore、inetd 等，进程存在不能证明相关业务均可用。

- `GET /` 使用 `Host: 192.168.1.2`，得到 `HTTP/1.0 302 Redirect` 和 `Server: SMG`。Location 为对应协议的 `192.168.1.2/login`。脚本取出同一来宾的跳转路径，通过原来的宿主回环转发端口单独请求 `GET /login`。
- `GET /login` 得到 `HTTP/1.0 200 OK`，HTML 标题为 Login。每次输出共 4,053 字节，正文 3,920 字节，包含闭合的 `</html>`。HTTP curl 正常退出。HTTPS 使用 `-k` 读取来宾自动生成的证书，未验证证书链。HTTPS 虽收到响应，curl 仍报 `(56) OpenSSL SSL_read: OpenSSL/3.5.5: error:0A000126:SSL routines::unexpected eof while reading, errno 0`。这与 TLS 连接结束不完整相符，未做抓包确认。
- 原始 stdout 逐次保存为 `http*.raw`，stderr 保存为同名 `.stderr`。空文件表示该流没有输出。`probes.txt` 汇总了带时间戳的 curl 命令、响应、错误及退出码。`results.json` 和 `verification.txt` 另列各次状态、长度、正文摘要和一致性检查。登录页正文 SHA-256 为 `b702894aa92cd06d2c80d8a726618705c48b577fe705cfde6fd0ff17a22cd590`。

## 仍然受限的功能

- 无法从实体存储恢复配置。mtdblock8/9 的数据库和磁盘分区挂载也失败，相关目录仅存在于易失性文件系统。未模拟真实 Flash 写入、持久化与重启后的升级状态。
- sysmon 无法打开板卡驱动，出现 `INIT: Id "P17" respawning too fast: disabled for 5 minutes`。交换芯片和其他专用硬件功能未验证。`mgapp.sh` 报缺少 `/etc/config/scripts/device_settings`，不能据此判定业务进程正常。
- 原厂 2.6.22.18 的 compat_xtables 与 xt_geoip 在 6.1 上报 `invalid module format`，iptables-restore 无法初始化 filter 表。日志中还存在 PCI ECAM 冲突。本次网卡和观察通道走 virtio-mmio。仿真环境不宜用于判断实机网络策略。
- 本次只读取根路径及其登录页。未提交凭据、发起升级或写入固件，未验证登录后的页面和实际升级流程。

## 复现与证据

在工作站执行下列命令。所需原始样本、探测器、IotAgentQemu 与内核均沿用服务器现有路径。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-21/out/commands.sh'
```

脚本检查样本 SHA-256，使用独占的 `_work` 目录，逐轮运行，在 `out/replay.*` 创建独立记录，端口由运行时选择。脚本依赖同目录的 `scripts/`。本次按阶段执行其中命令并检查结果，重放入口已做语法检查。原始控制台和宿主启动参数分别见 `console.log`、`qemu.log`，来宾完整快照见 `guest.log`，最近进程表见 `processes.txt`。首轮对照使用 `with-switch/` 下同名文件。输入校验见 `sample.sha256`，退出与清理检查见 `cleanup.txt`。
