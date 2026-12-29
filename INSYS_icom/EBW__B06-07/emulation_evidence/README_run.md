# INSYS EBW 2.12.22 全系统仿真记录

在清华服务器 `manakaao` 的 `~/lab_runs/B06-07/` 完成，时间以宿主机 UTC+8 为准。原始样本的 SHA-256 为 `f4c9a060d7a5dbf3aa28876812b467eb9a6d7d764cab9103ef28133b8e4c75c5`。实验前后校验一致。

## 结论

**两份原厂用户空间均启动到 Web 认证。** 使用 QEMU 10.2.1 的 ARM 全系统模式和自编译 Linux 6.1.100 兼容内核。未复现原厂 AT91 板级启动。未提供账号，测试止于免凭据 GET /。没有尝试登录、提交升级、写回样本或测试持久化。每轮最终观察约 44 秒，仅验证这段时间内的可用性。

| 系统文件与归档目录 | 宿主机时间 2026-12-29 | HTTP 转发端口 | HTTPS 转发端口 | GET / |
|---|---|---:|---:|---|
| system_EBW_2.12.22 · ebw/ | 01:44:26–01:45:10 | 52249 | 42581 | 两者均 401 |
| system_EBW_L_2.12.22 · lte/ | 01:45:11–01:45:55 | 38877 | 58349 | 两者均 401 |

每个端口仅绑定清华宿主机的 127.0.0.1，随 VM 关闭而释放。客户机中 eth0 接入 br0，地址 192.168.1.1/24，eth1 连接隔离的虚拟集线器。QEMU 用户网络开启 restrict=on。只有 80、443 配置了转发。

- 客户机 `netstat -ln` 实测 TCP 80、443、53 和 UDP 53、67。进程表包含原厂 thttpd、stunnel、dnsmasq。DNS 和 DHCP 仅验证监听状态。另见 /var/run/mcip.socket、mcip、morosdog、/usr/bin/check、syslogd 和 crond。raw 行中的 58 是 IPv6 协议号。
- 两轮均有两次 HTTP 和一次 HTTPS 请求，响应各 550 字节，含 `HTTP/1.1 401 Unauthorized`、`Server: thttpd` 和 `WWW-Authenticate: Basic realm="."`。HTTPS 握手为 TLS 1.3，使用临时实验自签名证书，curl 对这轮测试跳过证书验证。原厂证书与信任链未验证。
- 串口仍有 OEM 分区挂载失败、板载串口节点缺失、部分 ip 路由及 getsockopt 报错，个别 shell 命令出现乱码。未验证交换芯片、物理 I/O、蜂窝模块、看门狗、电源循环和升级后的行为。空白闪存对照组曾输出 `Segmentation fault`，最终两轮未再观察到同一报错。具体触发进程未确定。

## 样本与启动路径

1. 用 7z 打开 ZIP。按内附英文 PDF 区分 E100/H100/W100/WH100 共用系统与 L100 专用系统。两者共用 data_EBW_2.12.22。Monitoring_2.6.3 是可选的加密应用，本次未安装。
2. 去掉两个系统文件的 64 字节 uImage 头并解 gzip，在解压后的 Image 中按 XZ 数据实际解压结果寻找 newc。普通版偏移 0x3409bc，CPIO 长 5,080,576 字节，L100 偏移 0x1e6f8，长 4,531,200 字节。数据镜像从文件偏移 64 起为 SquashFS 4.0，压缩使用 XZ 和 ARM 过滤器。两次解包的 CPIO 分别逐字节一致。
3. 原厂内核分别为 Linux 3.4.108 / AT91SAM9G20 / RSMALL 和 2.6.39.4 / AT91SAM9X5 / RLTE。BusyBox、thttpd 和 libmoros.so 为 ARM 32 位小端 ELF。动态解释器 /lib/ld-linux.so.2。原内核未选 CONFIG_AEABI，动态加载器含 svc #0x90xxxx。以这些证据判断旧 ABI，工具的 armhf 自动分类不足以选用内核。
4. 用 Clang/LLD 21 在 _work 内编译 Linux 6.1.100，启用 OABI_COMPAT、NWFPE、virtio-net、MTD RAM、JFFS2、SquashFS 和 XZ_DEC_ARM。板型选择 virt、cortex-a15、单核、256 MiB、TCG。保留了最终 zImage、配置、构建日志和输入哈希。内核源自清华镜像，SHA-256 与 kernel.org 校验表一致。最早的 CDN 慢速下载手动终止，记录在 fetch.log。Flex 从 Debian 包提取到工作目录，未进行系统安装。
5. 在原厂 CPIO 后追加实验 initramfs。/lab/init 初始化 16 MiB 易失 MTD，分区尺寸为仿真选值。mtd13 放对应的系统 uImage，mtd14 放去头的 data，mtd15 用 JFFS2 装入固件自带 /etc 默认文件。mtd1、mtd11 放模拟的板型、NAND=0 和虚拟 MAC 参数，mtd17 放一次性测试证书和私钥。未使用真实设备密钥。/lab/init 启动只读观测脚本后 exec 原厂 /init，保留 BusyBox 为 PID 1。原厂 /etc/inittab 启动 /etc/rc、startup_rsmall 或 startup_rlte 和 /usr/bin/check，原服务自行启动。未修改厂商程序或 Web 文件。

## 失败记录与修正

| 证据 | 现象与处理 |
|---|---|
| boot.log、boot.rc、boot.json | 按要求先在 ~/IotAgentQemu 使用提供的工具，返回 NoWebDaemon，退出码 1，没有 host_port。工具在此分支仅把 JSON 打印到标准输出，boot.json 为 boot.log 的原样副本。解包后存在 /usr/bin/thttpd 和 /var/web，故转为手工引导。 |
| qemu-env.txt、trials.txt、board*.log | QEMU 没有对应 AT91 板。使用同为 ARM926 的 versatilepb 尝试原厂 uImage。前两次因音频后端失败，改用 -audio none 后 5 秒内无串口输出，超时退出。原内核入口 0x20008000 与测试板内存映射不匹配。 |
| stock.console.log、oabi.console.log | 服务器已有 6.1.0-50-armmp 未启用 OABI_COMPAT，12 秒内最后输出为 BusyBox executable stack 提示。切到第一版兼容内核后原厂 /etc/rc 可以运行，缺少分区导致 write_default 请求重启。 |
| flash/ | 加入内存闪存及预置默认配置后 HTTP 返回 401。SquashFS 报 xz decompression failed，安装脚本读取失败。原先未启用 XZ_DEC_ARM 过滤器。 |
| factory/ | 补齐 ARM 过滤器后 data 正常，dnsmasq 运行。未填充板型与证书的对照组中，Web 标识回落为 QLMW，stunnel 加载 /usr/bin/https 失败。HTTP 401，HTTPS curl 退出 35。宿主机有转发并不表示客户机端口已监听。 |
| test-tls/、reversed-nics/ | 添加测试证书和板型后单网卡下双协议均返回 401。再加第二张网卡时，首次创建顺序导致端口转发未到达 br0，curl 退出 28。将隔离网卡先创建后，两种系统均恢复响应。第二张网卡刻意不接宿主机网络，qemu.log 保留对应警告。 |

## 文件与复现

- 顶层 console.log、netstat.txt、probes.txt、https.txt、host-ss.txt、run.json 和 qemu.cmd 复制自 ebw/。lte/ 保留另一型号。console.log 为未过滤串口，含内核、挂载、网卡、进程与四次 netstat。netstat.txt 逐段取原始串口字节。host-ss.txt 为宿主机转发端口。*.txt 中的 HTTP 响应含头和正文，*.verbose 为 curl 标准错误。以 run.json 和宿主时间对齐事件，客户机时钟会受启动脚本影响。
- layout.txt 含 ZIP 与文件系统清单、镜像结构、file、readelf -h、动态依赖和 ABI 证据。layout.initial.txt 的 binwalk 输出曾被 head 提前截断，保留了 BrokenPipeError 原文。主清单使用第二次完整解包结果。check.txt 为自动核对结果。
- 运行结束后脚本向所启动的单台 QEMU 发送 SIGTERM 并等待退出。qemu.log 中的 signal 15 为主动结束。检查 pgrep -a qemu-system 后本任务残留为 0，其他任务未操作。_work 连同全部临时私钥、展开文件和构建树已删除，见 cleanup.log。

从本机执行下列命令可重新解包、运行指定探测工具，再逐台启动两种系统。默认复用已校验的兼容内核并生成新证书及动态端口，结果写入 out/replay-时间-PID/。本次各阶段实际执行并保存日志，整合后的入口用于后续复现。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-07/out/commands.sh'
```

设置 REBUILD=1 可从已固定版本的源文件重编内核。设置 EXTRA_TRIALS=1 会补跑原板替代机型、现成内核、裸 CPIO 和空白设备参数对照。重跑对照使用最终兼容内核，早期构建的差异见 kernel-first.config、flash/kernel.config 和各自日志。各轮虚拟机命令在 qemu.cmd，curl 命令和状态在 run.json。
