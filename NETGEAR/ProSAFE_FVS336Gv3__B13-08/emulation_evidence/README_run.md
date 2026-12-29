# B13-08 · NETGEAR FVS336Gv3 4.3.3-6

执行位置为 Tsinghua 上的 `~/lab_runs/B13-08/`，服务器主机名为 `manakaao`。时间以宿主机 UTC 为准。固件执行时会自行调整客体时钟，串口里的日期只反映客体状态。每次都从内存根文件系统冷启动，未挂载宿主磁盘或共享目录。下文的端口只在所在轮次存活。

## 结论

QEMU 全系统模式下，**替代内核与硬件兼容适配可以启动原厂用户空间，取得真实 Web 登录页**。原厂内核未能在 QEMU Malta 板上直接引导。系统到达 `/sbin/rc complete` 和 `FVS336GV3 login:`，进程 1 为原厂 BusyBox init。Web 服务和 CGI 仍使用样本中的原始可执行程序。未登录、未写入升级包、未测试升级。

以下为最后一次冷启动 try11（2026-12-28 UTC）。顶层 console.log、netstat.txt、host-ss.txt、probes.txt、guest-https.raw、guest-page.raw、run.json 和 after-ss.txt 均与 try11 对应原件逐字节相同。工具的 boot.json 单独记录最初自动识别的结果。

| 观察位置 | 结果 |
| --- | --- |
| 客体串口 | 13.42 秒时只见 23/tcp。31.58 秒采样已见 80、443，之后启动脚本完成并出现登录提示。SQLite 结构导入返回 0，读取到 238 张表。 |
| 客体监听 | PID 406 的原厂 httpd 监听 TCP 80、443，PID 112 的 telnetd 监听 TCP 23。采样内未见 UDP 监听行。 |
| 宿主机 curl | 127.0.0.1:47471 → 10.0.2.15:80。GET / 返回 HTTP/1.0 301 Moved Permanently，Location 为 https://192.168.0.1/。原文见 try11/02-http.raw 等。 |
| 宿主机 TLS | 127.0.0.1:58717 → 10.0.2.15:443。端口可连，主机 curl 8.18.0 / OpenSSL 3.5.5 在握手时报 unsupported protocol（退出 35），没有取得 HTTPS 正文。 |
| 客体 HTTPS | 固件自带客户端对 127.0.0.1:443 发送 GET /，返回 HTTP/1.0 200 OK，HTML 指示自动跳转至 /scgi-bin/platform.cgi。随后 GET 该路径也返回 200 OK，含响应头共 6313 字节，页面标题为 NETGEAR ProSafe™ - NETGEAR Configuration Manager Login。 |

## 样本与工具

- `sample.sha256` 保存原件 SHA-256，`originals.sha256.txt` 另存关键组件摘要。外层 ZIP 包含 IMG 与发行说明。IMG 中偏移 `0x40` 为大端 CramFS，偏移相对于 CramFS 起点的 `0x4c` 为 gzip 压缩的原厂 64 位 ELF 内核。该内核解压后在 `0x47c000` 处包含 gzip 压缩的 newc initramfs。
- 从 initramfs 提取 BusyBox、运行库、`/sbin/rc` 等。按原厂 rc 对 `/pfrm2.0/bin` 的检查，把 CramFS 放到 `/pfrm2.0`，不需要实际 MTD2。7z 只用于展开文件数据，`prepare.py` 从原 CramFS 元数据恢复权限和 122 个链接。第一次恢复链接时遇到 `ValueError: embedded null byte`，已重新解包并去掉链接目标尾部的 NUL，重新跑清单和探测。设备节点仅在客体里创建。
- `layout.txt` 收录主程序 file、readelf -h、解释器、原厂 cpio 文件清单和组合后的目录树。用户态为大端 MIPS64r2 Octeon N32 ABI（ELF32，abi2），解释器为 `/lib32/ld.so.1`。不能只依赖工具的 `mipseb` 判定。工具没有识别 `/lib32` 下的 glibc。
- 指定探测命令见 `probe.sh`。工具在启动虚拟机前返回 NoWebDaemon，退出码 1，未产生 host_port 和 HTTP 数据。该提前返回分支只打印 JSON，故 `boot.json` 由通过 JSON 检查的 `boot.log` 原样复制，两个文件字节一致。真实启动链为 `/sbin/init → /sbin/rc boot → /pfrm2.0/etc/platformInit → sslvpnInit → /pfrm2.0/sslvpn/bin/httpd`，最后一个路径不在工具固定候选表内。

## 启动实验

| 记录 | 方法与观察 |
| --- | --- |
| vendor | 原厂 Linux 2.6.21.7-Cavium-Octeon 内核，QEMU Malta + Octeon68XX，12 秒内无串口输出，timeout 返回 124。只证实超时，未确定停在哪条指令。QEMU 的板型列表没有相应 Octeon 板。 |
| try1 | 用 Debian 4.19.0-21-5kc-malta 大端 64 位内核，支持 N32，配 Octeon68XX，约 26 秒仍无串口输出后终止。现有服务器 4kc 内核为 32 位。 |
| try2 | 同一内核改用 MIPS64R2-generic。内核解包成功，启动 /lab/start 时 PID 1 退出，内核报 exitcode=0x00000004（SIGILL）。 |
| try3、try4 | 在工作目录内编译 QEMU 10.2.1，通用 CPU 增加 INSN_OCTEON。退出码变为 0x0000000a（MIPS SIGBUS）。重复时捕获 address error load。旧版 libc 在启动时使用寄存器 $26 作线程指针，与通用内核约定不同，见 try4/interrupt-tail.log 和 runtime-abi.txt。 |
| try5 | CPU 启用 UserLocal，在返回用户态时将线程指针同步给 $26，见 tls-register.sh 与日志。原厂 init、rc 可到达登录提示。原厂 rc/平台脚本保持原状，只有 23/tcp 监听。system.db 为 0 字节，找不到 sqliteLock。 |
| try6 | 仅将平台脚本 stderr 接到串口并记录关键返回码。umi.ko 与替代内核不兼容，dmesg 显示 sqlite3 和 platformd 在 UMI 用户库内 SIGSEGV，导入返回 139。httpd 打印 Octeon_init success 后报 Illegal instruction，返回 132。 |
| try7 | 仅在客体平台环境用 umi.c 给不可用的 umiIoctl 返回 ENODEV，不模拟成功或设备数据。原厂 SQLite 建表成功，238 张表。首次尝试切换 OpenSSL 引擎未生效，httpd 仍返回 132，守护脚本还出现 undefined symbol: ENGINE_get_first。这一尝试只保留作失败记录。 |
| try8 | 保留 UMI 适配，移除上一轮的软件引擎选择库，跳过不存在的 /dev/octcrypto 节点。httpd 仍在加载硬件引擎后报非法指令。 |
| try9 | 只在客体 initramfs 中将动态加速插件 `/pfrm2.0/lib/libocteon.so` 覆盖成 `engine.c` 的兼容实现，调用固件自身 libcrypto 的 OpenSSL 软件方法。httpd 返回 0，进程持续存在，80 与 443 真正监听。主机的 curl、wget 和 openssl s_client 都无法完成 HTTPS 握手。 |
| try10 | 冷启动复测。约 13.5 秒仅有 23/tcp，32.4 秒时已见 80、443。宿主机 46963 → 80，47045 → 443。客体固件自己的 OpenSSL 0.9.8zc 使用本次开机生成的自签证书作为信任来源，经 127.0.0.1:443 取得首页，305 字节含响应头，正文 107 字节。 |
| try11 | 再次冷启动，在客体内只跟随首页明确给出的同站 meta refresh，不传登录信息、Cookie 或表单。具体结果见上方及 try11/。 |

## 证据和限制

- `console.log` 保留启动串口原文，包含内核、原厂脚本、诊断采样与登录提示。`netstat.txt` 是串口中各次 `netstat -lntup` 和内核 socket 表的原始区段。BusyBox 在 IPv6 通配地址旁显示了异常的作用域数字，按本地端口、LISTEN 和 /proc/net/tcp6 交叉验证。进程列表里出现的 firebase、smm 等不能据此算成对外服务。
- `host-ss.txt` 为远端宿主机针对两条转发的监听记录。QEMU 使用两块 PCnet 网卡、restrict=on，只有 80 与 443 经 127.0.0.1 转发，未转发 Telnet。客体可见 lo、eth0、eth1 与 eth0.4093。10.0.2.15/24 是观察脚本添加的 eth0:lab 地址，192.168.0.1 仅为请求 Host 和服务端返回的跳转地址。没有向真实局域网地址发请求。
- `probes.txt` 包含带时间的远端 curl 命令、响应、错误和退出值。各轮的 `NN-http.raw`、`NN-https.raw` 为未加工的 curl 标准输出，错误在同名 .stderr。开机早期失败和服务启动后的记录均保留。主机 curl 加了 -k 以兼容自签证书，仍报 unsupported protocol。没有据此断言具体协议版本。客体内的响应通过第二个串口用 Base64 传出，`decode.py` 恢复原字节，`guest-serial.log` 保留传输记录。客体客户端的结果不能证明现代客户端能直连。
- 原厂 2.6.21.7 系列内核模块与 Malta 4.19.0 内核模块 ABI 不同。缺少真实闪存、交换芯片、Octeon 加速和 UMI 消息机制。/flash 是临时目录，rc 对 /dev/mtd3 的原厂重试均报设备不存在。部分配置恢复、网络和防火墙脚本有错误。没有验证路由、VPN、持久化、认证或固件升级，不应将到达登录提示解释为硬件功能完整。
- `out/commands.sh` 是整理后的可执行重放脚本，运行 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-08/out/commands.sh'`。会在同一任务目录创建新的 _work，拒绝覆盖已有 _work。结果进入 out/replay-UTC时间-PID，沿用同一台主机的工具与环境。脚本顺序重放各次 VM，首次无串口的手动停止改用约 26 秒上限。try9 的额外客户端检查在重放时安排在第三次采样。实际每次 argv、PID、动态端口、时间及退出状态以各目录的 argv.txt 和 run.json 为准。
- 只下载构建依赖到 _work，未全局安装。Debian 归档的 kernel.deb 经软件包索引 SHA-256 核对。QEMU 源码和 Ubuntu 开发包的下载地址与复现摘要在 source.sh 和 dependencies.sha256 中。`configure1.log` 和 `configure2.log` 分别是首轮参数与源码裁剪问题，已修复，成功构建保存在 build.log 和 tls-register.log。guest.sha256 在对应目录标识各次镜像。脚本已做语法检查，现场各阶段分别执行，未从头再执行整份重放脚本。
- 每轮结束检查转发释放，最终进程复核和原件摘要见 cleanup.txt。检查以本目录参数及已记录 PID 为范围。共享服务器上已有其他任务的 QEMU，未干预。原始记录可能含设备自身打印的临时标识，文件保留为仅当前用户可读。
