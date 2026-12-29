# B09-12 · TrippLite B093 4.12.3 仿真记录

**已进入原厂用户空间，管理登录页可访问。** 在 Tsinghua 的 QEMU ARM 全系统虚拟机中，固件的 `/bin/init` 是 PID 1。原厂启动脚本拉起 Cherokee 1.2.101。HTTP 首页、CGI 和 CSS 均返回 200。HTTPS 用 curl 默认套件握手失败，指定兼容的 AES-GCM 套件后也取到了登录页。仿真用了通用内核和内存文件系统，不能据此判断实体设备的刷写、持久化或重启升级结果。

## 第一次启动 · 保留固件原有启动脚本

本目录顶层的日志、`run.json` 和端口映射均属于第一轮。服务器时间为 2026-12-29 03:27:21 至 03:32:03（UTC+8），QEMU PID 1383445。来宾运行时间约 199 秒时首次采到 Web 监听，约 225 秒时看到 DHCP 地址，约 259 秒时看到第二个地址。采样间隔约 8 秒，这些是观测时刻。无需手工分配 IP。

| 来宾端口 | 进程 | 服务器回环转发 | 观察 |
|---|---|---|---|
| TCP 80 | cherokee-worker | 127.0.0.1:37205 | GET / 与 GET /cgi-bin/index.cgi 返回管理登录页 |
| TCP 443 | cherokee-worker | 127.0.0.1:33621 | 兼容套件协商为 TLS 1.2 / AES128-GCM-SHA256 |
| TCP 22 | sshd | 无 | 仅观察监听 |
| TCP 23 | inetd | 无 | 仅观察监听，未连接确认应用层协议 |
| TCP、UDP 111 | portmap | 无 | 仅观察监听 |
| UDP 546 | odhcp6c | 无 | DHCPv6 客户端绑定 |

- 网卡为 `eth0`，动态地址 `192.168.76.10/24`，别名 `eth0:0` 为 `192.168.0.1/24`。另有 `lo` 和接隔离 hub 的 `eth1`。服务进程还有 infod、crond、flatfsd、rsyslogd、portmanager、perifrouted 和 conman。端口号只在 VM 运行期间有效。
- `GET /`、`GET /cgi-bin/index.cgi` 与成功的 HTTPS 首页均为 3609 字节（含响应头），三份 3373 字节正文的 SHA-256 一致。标题是 **TrippLite Management Console**，正文含 Login 表单。页面引用的 `GET /css/management.css` 返回 200，6583 字节正文与固件内文件的 SHA-256 校验结果一致。
- 服务器的 curl 8.18.0 / OpenSSL 3.5.5 在使用默认密码套件和 `-k` 时仍报 `curl: (35) TLS connect error: error:0A00018A:SSL routines::dh key too small`。仅提供测试的两种 ECDHE-RSA-GCM 套件时收到握手失败告警。给同一次 GET 增加 RSA AES-GCM 套件选项后返回 200，详见 `https-gcm.cmd`、`https-gcm.log`、`https-gcm.raw`。未调整服务器的全局 TLS 设置。这是兼容性观测，不代表默认浏览器可直接通过 HTTPS 访问。
- 初次运行的 `/lab/init` 预挂载了 devtmpfs，原厂 `/etc/rc` 再次挂载时报告 `Device or resource busy`。诊断设备实际为 `/dev/vport3p1`，所以第一轮采样自动回退到串口。顶层 `guest.log` 为空，原始采样在 `console.log`。最后一段串口采样没有完整结束，`guest-last.txt` 取上一个完整片段。
- `/etc/rc` 第 618 行以 sh 调用迁移脚本。串口第 2494–2495 行显示 `/etc/scripts/migrate` 在第 2313 行退出，提示 `syntax error near unexpected token`，涉及 Bash 进程替换 `done < <(config -g config)`。固件仍继续启动了服务，但后段配置没有全部执行。最终迁移目录中有 130 个条目，这个数字不是成功迁移数。

## 第二次启动 · 完成首次配置迁移

保留第一轮全部证据后关机并清理，重新从 `sample.fw` 提取到新的工作目录。第二轮独立记录在 [bash-migrate-20261229-033256-329744](bash-migrate-20261229-033256-329744/)。对应 QEMU PID 360620，HTTP 和 HTTPS 的回环转发分别是 60109 和 35649。

- 先比较来宾内两个入口执行的语法检查。固件的 `/bin/sh` 和 `/bin/bash` 虽是同一个文件的硬链接，以 sh 名称进入时却拒绝上述进程替换。第二轮 `guest.log` 第 1–6 行保存了复现实验，`sh -n` 返回 2，`bash -n` 返回 0。此处语法错误来自主动检查，第二轮真正执行迁移的串口日志另存于 `console.log`。
- 固件脚本改动仅为临时副本的 `/etc/rc` 第 618 行，将迁移解释器从 sh 改成 `/bin/bash`，见 `rc.diff`。未改动 `/etc/scripts/migrate`。仿真引导脚本同时动态选择 virtio 串口、在交给原厂 init 前卸载预挂载的 /dev，采样脚本为进程替换补建了来宾的 `/dev/fd -> /proc/self/fd`。
- 来宾约 209 秒时观察到迁移脚本最后一个标记 `/etc/config/migrate/https.005`、`openssl.cnf` 符号链接和 `config.version 0.9`。随后迁移目录有 194 个条目。表明已走到迁移脚本末段，仍有部分配置命令或硬件初始化报错。
- 日志时间为 2026-12-29 03:32:59 至 03:38:03（UTC+8）。首次采到 Cherokee 监听为 235.05 秒，DHCP 地址为 252.63 秒，别名地址为 278.86 秒。最终 eth0 同时有 192.168.76.10 和 192.168.0.1，eth1 为 DOWN。两轮的来宾端口、服务和页面结果一致。默认 TLS 握手仍报 `dh key too small`，兼容套件复测为 HTTP 200。
- 两轮的离线检查均通过，见顶层 `verification.txt`。需要验证未经改动的启动行为时看第一轮，需要包含完整迁移末段的用户空间时看第二轮。

## 共同限制

- 固件明确输出 `No flash config support - mounting tmpfs as /etc/config`。没有板载 Flash、原厂工厂区或持久分区。固件从 `/etc/default` 重新生成配置，虚拟机关机后丢失。
- 启动时 `ioc -l` 段错误，psmon 报 `No sensors found`，GPIO 252、243 及 MDIO 节点缺失。可见原板外围设备依赖，未单独定位 ioc 崩溃根因。启动过程中还有缺失的串口列表、旧版 lighttpd 配置等提示。
- 通用内核将 IP_NF_FILTER 等编译为模块，服务器现有的 ARM virt 模块集合中没有这些模块。iptables、ip6tables 和 restore 报表初始化失败，不能将本次监听范围视为真实硬件的防火墙行为。隔离由宿主端 QEMU 网络配置提供。
- 所有请求均为未登录 GET。没有调用需鉴权的升级接口、提交固件或变更用户配置。

## 样本与解包

- 服务器工作目录为 `~/lab_runs/B09-12/`。所有时间以日志中的时区为准，串口方括号中是来宾内核启动后的秒数。只读取 `sample.fw`。原始 SHA-256 见 `sample.sha256`。
- ZIP 成员为 `FW-2A45_B093_Series_FW_REV_D/b093-4.12.3.flash` 和发行说明。固件自报 `TrippLite/B093 Version 4.12.3 a5834656`，DTB 标识 Marvell Armada 370。binwalk 在 flash 的偏移 8、17195008、19361360 分别发现 SquashFS 4.0 XZ、ARM zImage 和 DTB。
- 直接执行 `unsquashfs -o 8` 和从 8 字节处截取后解包均以 1 退出。原文见 `unsquashfs.log`、`unsquashfs-slice.log`。实际 ID 表指针位于 flash 绝对位置 `0x1065f72`，内容指向 `0x1065f6c`。按起始位置 8 再加一次偏移会读到零。仅对临时镜像把 96 字节超级块从偏移 8 移到 0，补 8 字节零，保留从 104 开始的所有文件系统数据原位，按 bytes_used 截断。`unsquashfs-abs.log` 记录成功提取 1233 个普通文件、116 个目录、202 个软链接及 7 个硬链接。
- `layout.txt` 含容器、文件列表及 init、BusyBox、Cherokee、index.cgi、config、netflash 等的 ELF 头和 ARM 属性。自动工具将架构归为 armel，实际是 ELF32 小端 ARMv7 EABI5，使用 VFP 参数传递，解释器 `/lib/ld-linux-armhf.so.3` 指到 uClibc 0.9.33.2。wsapi.cgi 是 Lua 脚本。

## 启动方法

1. 在 `~/IotAgentQemu` 中运行指定 Python 脚本和 `--probe "GET /"`。结果见 `boot.log`，退出码见 `boot.exit`。脚本判为 `NoWebDaemon` 时提前返回，没有创建 VM、分配端口或执行 GET。这个分支不会写入 `--json`，因此将通过 JSON 解析的 stdout 原样复制为 `boot.json`。其候选检测未匹配 `/etc/inittab` 中的 `/sbin/cherokee`。
2. 服务器的 QEMU ARM 机型列表没有该 Armada 370 板型。使用 `qemu-system-arm` 的 virt、Cortex-A15、双核 TCG、768 MiB RAM 和服务器现有 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。使用 virt 自动生成的设备树。原固件内含的 zImage、DTB 和 3.10.0-uc0 模块未加载。见 `platform.txt`、`build.txt` 和 `qemu-command.txt`。
3. 将解包的根文件系统和 `/lab` 中的引导、采样脚本及匹配内核的 virtio 模块打包成临时 newc initramfs。引导脚本装载模块后用 exec 将 PID 1 交给原厂 `/bin/init`。由它执行 `/etc/rc` 及 inittab 服务。两个模式都保留原厂二进制和 Web 服务。第一轮保留全部原厂脚本，第二轮的临时差异见上文。
4. 第二张网卡接隔离的空 hub，QEMU 的 hub 警告符合预期。第一张网卡使用 `restrict=on,ipv6=off` 的 user 网络，仅将来宾 80 和 443 转发到服务器 127.0.0.1 的两个临时端口。来宾内其他监听均未转发。HTTP 客户端禁用代理、指定 `Host: 192.168.0.1`、关闭连接且不自动跟随跳转。HTTPS 的 `-k` 只用于读取此次仿真中自签名证书对应的页面，未验证证书信任链。

## 复现与查阅

从发起端任选一条，等前一次退出后再运行另一条。两种模式都先调用指定探测脚本，再用自建 QEMU 启动，等待来宾实际监听和 DHCP 地址，采样后自动停止。每次输出到 `out/<模式>-<时间>-<进程号>/`，不覆盖本次结果。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-12/out/commands.sh stock'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-12/out/commands.sh bash-migrate'
```

- 在服务器的 `~/lab_runs/B09-12/` 目录执行 `~/.conda/envs/iotverify/bin/python out/verify.py out out/bash-migrate-20261229-033256-329744` 可离线复核这两轮的启动、接口、迁移、页面和清理证据。
- 每轮的 `boot.json` 保留自动工具结果，`run.json` 汇总手工构建的全系统运行结果。`timeline.tsv` 来自完整采样，时间为来宾 uptime，末列标记只在第二轮检查。`events.txt` 汇集关键报错和所在原始行号。
- `console.log` 为原始内核和串口输出，`guest.log` 为独立采样通道。`netstat.txt`、`interfaces.txt`、`processes.txt` 提取自 `guest-last.txt`。`host-ss.txt` 按本轮 QEMU PID 过滤服务器 ss 输出。`ports.json` 的键为来宾端口，值为宿主回环端口。
- `http-results.json` 仅含第一组 HTTP/HTTPS 请求，全部尝试见 `probes.txt` 和 `run.json`。单次请求的 `*.raw` 是 curl 标准输出原始字节，含响应头和正文。对应的 `*.stderr` 或 `*.log` 保留错误或详细握手日志。握手失败时没有 HTTP 字节，故原始响应文件大小为零。
- `vm.log`、`qemu.log` 记录启动、终止信号和退出状态。两轮均只向自己创建的 QEMU 子进程发终止信号并等待其退出，不涉及其他任务的 VM。各轮 `cleanup.txt` 记录按任务名称和目录过滤的 `pgrep -a qemu-system` 确认、工作目录清理和 SHA-256 复核。临时端口现已关闭，需重跑才会分配新的端口。
