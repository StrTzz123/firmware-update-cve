# B15-24 固件 QEMU 启动实录

**部分启动成功，Web 尚不可用。** 替代内核已运行原厂根文件系统和 BusyBox init，后六轮均记录到 rcS 返回。网络栈和部分电话服务已启动。GoAhead 多次启动，未观察到在 TCP 80 或 443 上监听，`GET /` 未收到 HTTP 状态行。暂不具备 Web 界面或升级流程的端到端兼容性测试条件。

## 最后一轮的运行证据

| 客体地址 | 进程或用途 | 实测 |
| --- | --- | --- |
| 10.0.2.15/24，eth0 | PCnet32 | 客体手动配置，链路上线 |
| 127.0.0.1，TCP 5680 | ipphone | LISTEN，仅客体回环 |
| 0.0.0.0，UDP 5689、55635、59090 | ipphone | 已绑定，后两项随轮次变化 |
| 0.0.0.0，UDP 5690 | Upload_File | 已绑定，未验证应用协议 |
| /var/run/ubus/ubus.sock | ubusd | 补齐系统身份记录后 ubus list 成功 |
| 10.0.2.15，TCP 80 | GoAhead，GET / | 宿主 127.0.0.1 的 41297 端口转发到此处，curl 报连接重置 |

还观察到 networkd、crond、watchdog 和 looptask。端口和进程只描述采样时刻，所有本次虚拟机已关闭。未向客体其他端口发送探测。仅有 `GET /` 的实际测试记录，未将固件内静态页面路径当作可用接口。

七轮共发出 67 次 GET 请求，首轮 5 次超时，其余 62 次连接被重置。最后一轮采样至客体启动后 134.71 秒，12 次请求均未收到 HTTP 数据。原厂脚本在该轮启动的 GoAhead PID 1669 与提前观测的 PID 808 不同，之后又出现新 PID。样本 SHA-256 复核通过，已删除 `_work/`，最终 `pgrep -a qemu-system` 中没有本任务实例。

## 样本与环境

- 2026-12-28 在 Tsinghua 上通过 `ssh -o BatchMode=yes Tsinghua` 执行。所有结果位于 `~/lab_runs/B15-24/out/`。主机时间以 `run.json` 的 UTC 时间为准，客体启动时间见 `guest.log` 的 `/proc/uptime`。固件脚本会调整客体日期。
- `sample.fw` 是 20,939,832 字节的 ZIP，SHA-256 为 `af63a8763885ac29b56ff78cbb04071e857541a203b14e0906162a2fa7e0d50d`。包内为 `FVUIADV_7628_V0.13.9.2_202604281549_RC.bin`。7z 解出单个镜像，binwalk 给出镜像内的偏移。0x10000 是 MIPS OpenWrt Linux 5.4.179 uImage，0x1F2CB1（2043057）是小端 SquashFS 4.0，XZ 压缩。
- `unsquashfs` 返回 2，唯一报错是普通用户不能创建 `/dev/console`。已解出 4140 个常规文件、222 个目录、203 个符号链接。构建 newc initramfs 时按原清单写入字符设备 5,1，并加入串口及基础设备节点。全程未在宿主执行样本的二进制文件。
- BusyBox、GoAhead、ipphone 等为 ELF32 小端 MIPS32r2、o32 ABI、musl 软浮点，解释器 `/lib/ld-musl-mipsel-sf.so.1`。原文件清单、解包清单、file、readelf、动态依赖和替代内核摘要见 `layout.txt`。版本和启动脚本摘录见 `context.txt`。

## 启动经过

指定的 `emu_boot_probe.py` 识别了 `mipsel / musl / nvram`，返回 `NoWebDaemon`，退出码 1，未分配 host_port、未发出 HTTP 请求。检测代码列出 `bin/goahead`，没有覆盖样本的 `usr/sbin/goahead`。这个分支在写出 --json 前就返回，因此将标准输出 `boot.log` 逐字节复制为 `boot.json`。手工启动结果另存于 `summary.json`。

手工启动使用服务器已有的 qemu-system-mipsel 10.2.1、Malta、24Kf、TCG、256 MiB 和 Debian `vmlinux-4.19.0-21-4kc-malta`。原内核针对样本板卡，未在 Malta 上运行。未挂载主机目录或宿主磁盘。串口 0 保存内核和用户态输出，串口 1 保存观测脚本输出。保留原 `/init` → switch_root → `/sbin/init` → `/etc_ro/rcS`，在内存镜像的 inittab 中增加前置监测和后置完成标记。`sysinit returned` 表示 rcS 返回，无法据此确认各服务都成功。

网络使用受限的 QEMU user 网络（restrict=on），每轮只绑定服务器回环地址的一个动态 TCP 端口，转发至客体 10.0.2.15 的 80 端口。只请求 `GET /`，不跟随重定向。宿主的 ss 记录仅证明 QEMU 已绑定转发端口，客体监听以 netstat 和 /proc/net 为准。

| 轮次 | 当时的服务器回环端口 | 观察 |
| --- | ---: | --- |
| native | 53549 | 依次运行原厂脚本，固件 kmodloader 找不到 4.19 模块目录，只有 lo。最后采样时在 S15fv_net，5 次 curl 超时。 |
| net | 51253 | 在镜像加入匹配的 mii 和 pcnet32 模块目录，禁用客体反复自动查找不存在的模块，启用 eth0。除厂商脚本外也提前试启 GoAhead。rcS 返回，ipphone、Upload_File 绑定端口，ubus 心跳失败，8 次 curl 连接被重置。 |
| compat | 39239 | ubusd 已运行且套接字存在。缺少 /etc/passwd 和 /etc/group 时 ubus list 返回 255。在客体临时文件系统补入锁定、不可登录的 UID/GID 0 记录后返回 0，心跳成功。GoAhead 仍退出，9 次 curl 连接被重置。 |
| board | 41887 | 在 compat 的基础上给 GoAhead 提供固件 P2X 指定的容量、eth0 和客体 LAN 参数，仍无 HTTP 响应，9 次连接被重置。 |
| web | 44099 | 又补入出厂的网络模式、HTTP/SSL 配置和部分板级属性，记录 bind、listen 调用。未观察到 GoAhead 的 IPv4/IPv6 监听，12 次连接被重置。 |
| diag | 35971 | 分离早期 GoAhead 输出，确认 S35 也会启动它。未看到服务绑定，12 次连接被重置。 |
| ram | 41297 | 增加进程内只读配置源。GoAhead 打印了正确的地址、端口和容量，提前拉起的实例仍返回 1，原厂启动后也未观测到 Web 监听。 |

### 兼容性改动的范围

`board.c`、`web.c`、`diag.c` 和 `ram.c` 为逐轮使用的客体兼容库源码，编译细节及出厂参数取值依据见 `build-*.txt`。首次编译 diag 时的头文件警告保存在 `build-diag-first.txt`，按无目标系统头文件的环境使用 -ffreestanding 重新构建后再入镜像。各轮的二进制只存于临时目录。

- 仅在相应轮次的临时镜像内，启动 GoAhead 时用 LD_PRELOAD 装载兼容库，覆盖范围限于这个进程及继承环境的子进程。未修改固件 ELF、原始样本或服务器的仿真框架。另有一次早于原厂 S35 的显式拉起，进程状态与原厂脚本启动的实例可通过 PID 和时间区分。
- P2X 系列配置仅作测试假设，未确认具体物理机型。采用脚本中的通话记录容量 200、上限 1000、电话簿容量 2000，映射有线接口 eth0 和实验 IP 10.0.2.15，掩码 255.255.255.0。样本静态默认 LAN IP 为 192.168.1.1，出厂 HTTP 端口为 80。
- web 轮开始，按样本默认值提供 OperationMode、HTTP/SSL 开关和部分板级状态，记录套接字操作。diag 轮另记服务进程的资源读取、套接字和日志事件，提前拉起的输出从串口 1 单独摘录到 `diag/goahead.log`。
- ram 轮从 `system_default`、`ipphone/ipphone_default`、`FLYINGVOICE_default`、`p2x_flyingvoice_default` 中选择七个非敏感网络和初始化参数读入进程内存，用作只读配置源。所有写操作仍交给固件原库，未仿真 NVRAM 持久化、Flash 擦写和升级。没有发送登录、上传或升级请求。

## 失败证据和解释

以下为本次日志中的原文节选，所有逐轮原始文件均保留。原始串口包含固件自行打印的默认配置，文件权限为仅当前用户可读写，请按敏感实验数据保管。

```text
no module folders for kernel version 4.19.0-21-4kc-malta found
Failed to find the folder holding the modules
nvram_fv: version magic '5.4.179 mod_unload MIPS32_R2 32BIT ' should be '4.19.0-21-4kc-malta SMP mod_unload modversions MIPS32_R2 32BIT '
failed to insert /lib/modules/nvram_fv.ko
failed to insert /lib/modules/devmanage_test.ko
cat: can't open '/proc/mtd': No such file or directory
fv_devmanage_init: No such device or address
fv_nvram_init: No such device or address
[HB_INFO heartbeatInfoCreate]: Failed to connect to ubus
[HB_INFO main]: Failed to create heartbeat timer
The number of call logs exceeds the maximum limit
curl: (28) Operation timed out after 4002 milliseconds with 0 bytes received
curl: (56) Recv failure: Connection reset by peer
```

- `native/guest.log` 与 `native/qemu.stderr.log` 记录网卡无法使用时的状态。后续轮次中 `pcnet32` 识别 eth0 并报告 link up，说明这个问题已经解决。
- `net/console.log` 第 155–159 行附近确认了板级驱动与内核版本不匹配。设备节点即使存在也不能提供驱动功能，真实的 NVRAM、硬件状态、Flash 分区、无线及音频外设均未完整仿真。ipphone 还输出了 `Cann't decide hardware device !`，并反复重启 DSP。端口存在不能证明电话功能正常。
- `compat/guest.log` 中可对照 `[LAB] before rc=255` 和 `[LAB] after rc=0`。原厂 S05 依赖 NVRAM 的用户配置来生成系统用户与组，ubusd 进程存在时客户端仍可能无法连接。补入临时身份记录后，控制台出现 `Heartbeat Networking info created successfully`。
- `ram/console.log` 第 140–159 行可核对 /init、BusyBox、rcS、eth0、两项驱动版本冲突及缺失的 /proc/mtd。临时配置源由读取函数按需加载。提前拉起的 GoAhead 读取到 `DBID_WEB_PORT=80` 和 `lan_ipaddr=10.0.2.15`，见 `ram/goahead.log`。启动后段在读取设备属性和 NVRAM 时仍报错。未记录到 GoAhead 调用 IPv4/IPv6 bind、listen 成功，客体内也没有观察到 80 或 443 监听。
- 配置读写和板级初始化失败有直接证据。串口中各进程日志交错，单独采集的早期实例在退出前也有多个读取错误，不能据此断言某一项就是退出的唯一原因。没有验证 UI 可用性、登录、上传、刷写或重启后的状态。要逼近实机，仍需匹配该设备的内核、板级外设和持久化分区，或设备厂家提供的仿真环境。

## 文件和复现方法

- `commands.sh` 可从工作目录以外运行。使用 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-24/out/commands.sh'` 会按本次顺序重跑并刷新同名日志，须先保留希望长期保存的原始结果。脚本只接受本次样本摘要，遇到已有 _work 会停止。端口、PID、内核时间和临时 UDP 端口会随运行变化。本记录描述本次运行，重跑后以 `summary.json` 和各轮日志为准。
- `sample.sha256`、`integrity.txt`、`extract.log`、`binwalk.txt` 和 `layout.txt` 保存完整性、解包和架构证据。`boot.log`、`boot.exit`、`boot.json` 只对应用户指定工具。各轮 QEMU 结果及 HTTP 状态汇总在 `summary.json`。
- `mkinitrd.py` 打包临时镜像，`begin.sh` 启动监测。各轮目录的 `monitor.sh` 为该轮实际运行的客体脚本。匹配的模块来自 `~/datasets/kernels/malta_419_modules/`。每轮 `qemu.cmd` 记录实际启动命令，镜像随 _work 删除，需要重跑脚本重建。
- `run_vm.py` 设置最长时间并在 finally 中只停止、等待本轮创建的子进程。每轮 `run.json` 标明开始和结束 UTC、PID、转发端口、探测结果及退出状态。`stop=finished` 表示采样结束，QEMU 随后由宿主发送 SIGTERM 回收。相应的 `terminating on signal 15` 为预定收尾。
- 每轮的 `console.log` 为串口 0 原文，`guest.log` 为串口 1 的 ifconfig、ps、netstat 和 /proc/net 快照，`netstat.txt` 单独摘取 netstat 输出。`host-ss.txt` 为服务器的 ss 记录。`probes.txt` 按时间记录命令和输出，`curl-N.txt` 保存第 N 次未经注释的 curl 输出。顶层同名日志复制自最后一轮。
- `qemu.before.txt`、每轮的 `after.txt`、`qemu.after.txt` 来自 `pgrep -a qemu-system`。服务器有其他任务的虚拟机，未操作其他任务。各轮串行运行，未同时启动多台本任务 VM。
- `verification.txt` 是 `verify.py` 对各轮时间顺序、进程退出、探测原文及日志副本的一致性校验。各步骤均在服务器上分段执行，汇总的 commands.sh 另经 bash -n 检查。
