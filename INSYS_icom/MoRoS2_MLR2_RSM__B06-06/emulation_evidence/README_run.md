# B06-06 固件启动记录

**结论**　MoRoS 2.12.22 可以在 QEMU 全系统虚拟机中启动原厂用户态，运行到 Web 的 HTTP Basic 认证。使用替代内核和模拟闪存。板级 I/O 仍然异常，没有完成整机或升级验证。

## 本次能复现的结果

所有命令经 `ssh -o BatchMode=yes Tsinghua` 在远端 Linux 上执行。工作目录为 `~/lab_runs/B06-06/`。时间以服务器的 `start.txt`、`end.txt` 为准，时区为 UTC+08。固件会自行调整来宾时间，串口中的秒数是内核启动后的相对时间。下表为这次运行时的端口，关机后已释放。

| 运行 | 服务器回环端口 → 来宾 | 实测结果 |
| --- | --- | --- |
| `flash2/`，不注入证书 | 127.0.0.1:56783 → 192.168.1.1:80 | 三次 `GET /` 均返回 `HTTP/1.1 401 Unauthorized`，每次 550 字节。443 未监听。 |
| `tls/`，临时测试证书 | 127.0.0.1:44155 → 192.168.1.1:80，127.0.0.1:37263 → 192.168.1.1:443 | HTTP、HTTPS 各三次，均返回相同的 401 认证提示，每次 550 字节。HTTPS 用 `curl --cacert` 校验本次生成的证书。 |

- 原厂 `/init -> bin/busybox` 作为 PID 1 执行 `/etc/rc`、`/usr/bin/startup_moros` 和 `/usr/bin/check`。由固件自身启动 `thttpd`、`dnsmasq`、`syslogd`、`crond` 等，进程列表中另见 `mcip` 和 `morosdog`。外加的静态 BusyBox 只用于准备来宾环境和采集记录。
- `eth0` 加入 `br0`，桥地址 `192.168.1.1/24`。另有 `lo`、`eth1`，采样时 `eth1` 未见 IPv4 地址。未把配置文件内的备用地址计作实测地址。
- 来宾 `netstat -lntu`、`/proc/net` 与进程 socket 记录吻合。原厂 `thttpd` 监听 TCP 80，根目录是 `/var/web`。响应头包括 `Server: thttpd` 和 `WWW-Authenticate: Basic realm="."`。原厂 `dnsmasq` 监听 TCP/UDP 53 和 UDP 67，只观察到套接字，未测试 DNS 解析或 DHCP 发租约。
- `/etc/stunnel.conf` 指定证书文件 `/usr/bin/https`，启动脚本从 `/dev/part_data` 读取它。原镜像包没有独立的设备证书分区内容，模拟的 mtd6 初始为空。此时日志报告 `SSL_CTX_use_certificate_chain_file` 和 `Service [https]: Failed to initialize TLS context`。在补充试验中，向虚拟 mtd6 写入新生成的一日自签测试证书和对应密钥后，固件自己的 `stunnel` 监听 TCP 443，转至 80。证书与私钥随工作目录删除。
- 所有 HTTP 请求均为未带凭据的 `GET /`，Host 为 `192.168.1.1`。没有登录、提交升级或验证认证后的页面。401 证明服务可达并提出认证要求。

## 解包和架构

1. `sample.fw` 是 7,515,787 字节的 ZIP，SHA-256 为 `7d721b432540c80ade798d8dab44343391f96d73aaf6d521c8053a1a8b503e08`。7z 解开后有两个 PDF 及 system、data、Monitoring 三个 uImage。以下偏移相对于剥除 64 字节 uImage 头后的对应内容，内核内偏移相对于解压后的 vmlinux。
2. `system_MoRoS_2.12.22` 经 gzip 解到 4,984,864 字节，内含 Linux 3.4.108。内置配置见 `kernel-original.config`。有效的 XZ 流从 `0x336668` 开始，解出 4,680,192 字节 newc 格式 initramfs，列出 993 项。另一处特征 `0x2e188c` 解压报 `Corrupt input data`。部分链接目标带结尾 NUL，初次主机提取报错见 `extract-first.log`，主机提取时去掉结尾 NUL，来宾打包仍沿用原始 CPIO 字节。
3. `data_MoRoS_2.12.22` 头内名称是 Data-CRAMFS，载荷实测为小端 SquashFS 4.0、XZ，解出 47 个文件。Monitoring 是独立扩展包，载荷有 `Salted__` 标记，未作解密或安装。系统启动使用 system 和 data。
4. `layout.txt` 含 ZIP、CPIO、数据文件及设备节点归档的清单，列出 BusyBox、thttpd、libmoros、动态加载器、dnsmasq、stunnel 的 `file`、`readelf -h` 和依赖。ELF32，小端 ARM，动态加载器 `/lib/ld-linux.so.2`。原厂内核 `CONFIG_ARCH_KS8695=y`、`CONFIG_CPU_ARM922T=y`、`CONFIG_CPU_32v4T=y`、`# CONFIG_AEABI is not set`。结合下面的对照，按旧 ARM ABI 运行。工具输出的 `armhf` 是自动判定值。

## 启动和排错过程

| 阶段 | 观察与处理 |
| --- | --- |
| 指定工具 | 从 `~/IotAgentQemu` 调用原版 `emu_boot_probe.py --probe "GET /"`。退出 1，`web_daemon` 为空，`outcome=NoWebDaemon`。没有启动 VM 或分配端口。该分支在写 JSON 前返回，因此把标准输出原样复制为 `boot.json`，同时保留 `boot.log` 和 `boot.exit`。实际存在 `/usr/bin/thttpd`。 |
| 已有内核 | QEMU 10.2.1 机型列表 `machines.txt` 无 KS8695。使用 ARM virt、Cortex-A15、TCG、单核、256 MiB，服务器已有 Linux 6.1.0-50-armmp 不带 OABI_COMPAT。`console-stock.log` 最后见 BusyBox，22 秒超时。第一次外部诊断也超时，见 `console-abi.log`。仅在诊断镜像中以静态工具提供 modprobe 后，`console-abi2.log` 有 `shell exit=137`，固件 shell 未在 4 秒内返回，由超时程序终止。 |
| 兼容内核 | 在任务目录编译 Linux 6.1.149，启用 OABI_COMPAT、FPE_NWFPE、KUSER_HELPERS 和 virtio。相同 shell 测试打印 `MoRoS-shell-OK` 和 `shell exit=0`，见 `console-oabi-check.log`。诊断脚本的固定标题写着 stock kernel，实际版本以紧随的 uname 为准。无分区时原始 init 已执行，但因未能挂载配置分区，调用 `write_default` 并约在 6.8 秒请求重启，见 `console-oabi-init.log`。 |
| 内存闪存 | 第二版内核启用 32 MiB mtdram、命令行分区、SquashFS/XZ 和 JFFS2。按脚本设备编号分为 mtd0–16，容量是实验分配。mtd1 放两块虚拟网卡的 MAC 环境，mtd2 放 system uImage，mtd3 放 SquashFS，mtd4 使用 JFFS2 并预置样本自带的 /etc。其余未提供的内容为空。来宾准备脚本随后 exec 原始 /init。可见 /cramfs 只读挂载、/etc_flash 可写挂载。 |
| `flash1/` | 首次两张 virtio 网卡的枚举顺序相反。thttpd 已运行，转发到 59983 的三次 curl 均超时，退出 28。诊断 BusyBox 报 `netstat: invalid option -- 'p'`，此轮 netstat 文件保留该错误。 |
| `flash2/` | 交换网卡参数顺序，LAN 接入 eth0，改用 `netstat -lntu` 并记录进程与 socket 对应关系。来宾启动约 11.8、28.3、46.8 秒时采样。三次 HTTP 均收到认证响应，随后正常关机。 |
| `tls/` | 第三版内核补充热插拔、TCP syncookies、串口和用户态故障日志，并使用上文临时证书。三次采样均有 443，约 57 秒正常关机。 |

**未解决项**　第三版内核明确记录 `io_handler: unhandled page fault (11) at 0x00000000`，约 2.18 秒与 35.37 秒各一次。同时有 `/proc/tty/driver/serial_ks8695` 不存在、`setserial` 参数无效、OEM 分区挂载失败、SWIRO 未定义和 `getsockopt failed strangely: Invalid argument` 等记录。通用虚拟板缺少原厂外设和设备专属数据，尚不能确认各条错误的具体因果。它们未阻止这段观察期内的 Web 响应。未验证真实串口、I/O、长期稳定性、断电持久化或升级后重启。

## 查阅与复跑

- `boot.json` 只对应指定工具。手工启动结果汇总在 `summary.json`。每轮的 `qemu.cmd`、`qemu.stderr`、`run.json` 记录实际命令、进程 PID、端口、请求命令、字节数、退出码和时间。端口由系统动态分配。
- `console.log`、`netstat.txt`、`probes.txt` 和 `ss-host.txt` 分别为 `flash2/` 完整串口、最后一次来宾监听、HTTP 原始输出及宿主监听。另存 `console-tls.log`、`netstat-tls.txt`、`probes-https.txt`。各轮目录保留每次 curl 的标准输出与标准错误，未改写 HTTP 行尾。来宾进程、接口、路由、挂载和 socket 原始输出均在串口的 OBS 段。服务器 ss 只查询本次转发端口。
- 原版工具、镜像和其他项目未修改。构建依赖按需下载到任务内的工作目录，未安装到系统。内核来自清华镜像站 Linux 6.1.149，SHA-256 对照 kernel.org 发布的摘要。flex 和 armel 静态 BusyBox 来自清华 Debian 镜像，复跑脚本锁定本次文件哈希。早期外站下载过慢已中止，见 `fetch.log`。改用镜像后的记录在 `fetch-tuna.log`。首次配置因略过 Documentation/Kconfig 失败，见 `configure-first.log`，按归档路径补齐后正常编译。配置和日志见 `kernel-*.config`、`build*.log`。
- 仅转发到服务器 127.0.0.1。两张用户态网卡都设置 `restrict=on`。本任务的虚拟机按顺序运行，采样结束后由来宾关机，启动器设有超时并等待子进程退出。最终 `pgrep -a qemu-system` 检查见 `qemu-after.txt`，其他任务只保留 PID 与程序名。未停止其他任务的 VM。
- 快速复跑使用保留的 `zImage-lab` 和原始样本，从清华镜像下载并校验诊断 BusyBox，生成新测试证书，自动执行约一分钟的采样与关机。结果进入新的 `out/replay-时间戳/`。已实测 `replay.sh`，记录为 `replay-20261229-013856/`，端口 48601 和 42267，六次 GET 均收到 401，`replay-check.log` 末尾为 OK 和结束时间。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-06/out/commands.sh --quick'
```

完整命令记录为 `commands.sh`。省略 `--quick` 会按顺序重新解包、调用指定工具、运行对照、下载源码、编译内核并重放各次试验，覆盖同名实验输出。远端已有的 `~/datasets/kernels/arm_virt/` 和 `~/IotAgentQemu/` 仅用于读取。复跑需要 `_work` 尚未存在，结束后脚本删除自己创建的临时目录。

