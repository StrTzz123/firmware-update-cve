# WAP-8131 固件 QEMU 全系统仿真记录

2026-12-28，远端 Tsinghua（manakaao），工作目录 `~/lab_runs/B02-03/`。下文以服务器时间 UTC+8 记录，来宾内核行首的数字是启动后秒数。来宾初始化中时区会变化，跨日志比对应以 `result.json` 和 uptime 为准。

## 结论

第三轮使用通用 ARM64 内核启动了固件的 OpenWrt 15.05.1 用户空间。由固件自己的启动链拉起 Lighttpd 1.4.55，服务器通过回环转发执行一次 `GET /`，收到 `HTTP/1.1 200 OK`。正文为 3288 字节，与解包后 `/www/index.html` 逐字节相同。第三轮没有手工启动 Web 服务，也没有改写 Web 程序或配置。本任务启动的 QEMU 均已退出，以下地址和端口只在各轮运行期间有效。

已验证首页交付。没有执行浏览器脚本、登录、调用 CGI、上传升级包或刷写。仿真缺少原板的 MTD、无线电与交换硬件，不能由此确认整机、所有 Web 功能或升级流程兼容。

## 样本与运行环境

- `sample.fw` 共 28,582,561 字节，SHA-256 为 `5c2353c62c076dd88e841ab1a4a49fe38875ef69b4c9215086e861f3301debe8`。运行前后相同。
- ZIP 里是 `WAP-8131-V1-S-Build20221116092728-EN (2).ubin`。外层为 FIT/FDT，距 .ubin 起始 3,184,372 字节（0x3096F4）处有 UBI，共 226 个 131,072 字节的物理擦除块。用 7z、binwalk、dd、UBI Reader 和 unsquashfs 分层处理。未执行包内刷写脚本。
- `kernel` 卷含 Linux 4.4.60、Qualcomm IPQ6018 设备树。另有 `wifi_fw`、`ubi_rootfs` 两个 XZ SquashFS 卷和空的 `rootfs_data`。镜像工具输出后缀为 .ubifs，实际内容按 file 和文件系统头判定。主卷解出 2251 个常规文件、174 个目录、332 个软链接。非特权解包无法创建 `/dev/console`，错误保存在 `unsquash-ubi_rootfs.log`。打包时用 newc 设备节点记录补齐 console 和 null，无需在宿主上创建设备节点。
- `layout.txt` 包含卷和文件列表、FIT 说明、主程序 file 与 readelf 输出。init、procd、BusyBox、配置服务、Lighttpd、parentcgi 均为 ELF64 小端 AArch64，解释器为 `/lib/ld-musl-aarch64.so.1`。工具识别的 libc 列表仅作参考。
- QEMU 10.2.1 采用 `virt,gic-version=3`、Cortex-A57、TCG、2 vCPU、768 MiB RAM。服务器预置 armmp 内核为 32 位，QEMU 未提供 IPQ6018 板型。改用清华镜像的 Debian Bookworm arm64 安装器内核 `6.1.0-50-arm64` 和匹配的 virtio、网桥及 VLAN 模块。下载的 linux、initrd.gz 按同目录 SHA256SUMS 校验通过。下载地址、校验和及版本见 `commands.sh`、`debian.sha256` 和 `environment.txt`。安装器只提供内核和模块。首次查找文本 modules.dep 失败，镜像提供 modules.dep.bin，后续从 .ko 的 depends 字段确认依赖，见 `module-dependencies.txt`。
- `pack.py` 从解出的固件生成内存根文件系统，加入 `/lab` 启动与记录脚本。启动脚本派生观察进程，然后 exec 固件 `/init`，进入 `/sbin/init`、preinit、procd 和原厂服务脚本。网络使用 QEMU user 模式，`restrict=on`，仅将来宾 TCP/80 转发到服务器 127.0.0.1 的临时端口。没有挂载宿主目录或传入物理磁盘。

## 启动过程与原始证据

| 阶段 | 服务器回环端口 | 结果 |
| --- | ---: | --- |
| 自带工具 | 无 | 在 ~/IotAgentQemu 执行指定命令，识别出 /usr/sbin/lighttpd，但返回 UnsupportedArch，退出码 1。无虚拟机、host_port 或 HTTP 结果。该提前返回分支只打印 JSON，验证后将 boot.log 原样复制为 boot.json。 |
| run-01 | 60003 | 使用原始配置，procd 已运行。28–65 秒连续观察到 S75mcsd，未见 TCP/80。curl 退出码 56，原文为 `Recv failure: Connection reset by peer`。 |
| run-02 | 53641 | 增加虚拟 LAN 配置后，进入 S98configinit，出现 checkmac_agent，未自动创建 /var/www。约 60 秒后在来宾中创建 /var/www → /www，手工使用原始配置运行固件 Lighttpd，收到 200。 |
| run-03 | 58579 | 保留 LAN 配置，加入两份仅存在于来宾内存的板载数据。配置服务及 Web 服务自动启动，GET / 返回 200。该轮是本报告依据。 |

1. 第一轮中 mcsd 根据 UCI 里的桥和 device 字段枚举成员，列表为空时每秒重试。原始根目录没有预制的 /etc/config/network。只给 eth0 加 IP 无法满足这一条件。第二、三轮通过 `start-02` 在来宾补入 `network`，把 eth0 配为 LAN 桥成员。串口确认 `BridgeName=br-lan`、`ManagedInterfacesList=eth0:ETHER`。
2. 第二轮的 /proc/mtd 和 /dev/mtd* 缺失。S98configinit 读取 MAC 后进入设备地址初始化分支，br-lan 变为 192.168.0.1，观察到 UDP/9000 的 checkmac_agent，未见正常的 configserver。手动启动只用于确认 Web 文件和程序可运行。
3. 第三轮通过 `watch-03` 在来宾 /dev 下放置两个普通文件。mtdblock15 使用与虚拟网卡一致的本地管理 MAC 及三个连续测试地址，以 0xff 补齐 128 KiB。mtdblock12 取自固件自带的 64 KiB 6018_bootevn.bin。macmanage 读回 `MAC0=52:54:00:02:03:01`。两项一起引入，未单独验证各自的必要性。没有真实的闪存设备或持久化写入。
4. 第三轮串口第 237–254 行显示进入 procd 并读回 MAC。约 36 秒出现 configserver、systemconf init，约 54 秒网桥转发，71.01 秒的 native 快照已见 Lighttpd PID 1930 及 TCP/80（第 359–410 行）。此时固件自行配置 br-lan 为 192.168.188.253/24。为匹配 QEMU 转发，随后单独追加 192.168.76.10/24。约 89 秒的末次快照仍见相同 Web 进程。串口结尾 signal 15 是记录完成后由脚本主动停止，QEMU 退出码 0。

## 最终网络及 HTTP

| 观察项目 | 证据与含义 |
| --- | --- |
| eth0、br-lan、lo | eth0 加入 br-lan。来宾的两个 IPv4 地址见 interfaces.txt。 |
| TCP/80 | 0.0.0.0:80，由 lighttpd 监听。仅此端口做了回环转发。 |
| TCP/23 | :::23，telnetd，仅观察到来宾监听，未转发或连接。 |
| UDP/8090、UDP/12225 | 分别由 pctools、WTP 绑定，未转发或探测。 |
| 其他 | ntpclient 短时占用 UDP/123 和临时端口。第二轮的 UDP/9000 未在第三轮末次快照中出现。 |

服务器 `127.0.0.1:58579` 转发至来宾 `192.168.76.10:80`。curl 退出码 0，耗时 0.076577 秒，Content-Type 为 text/html，正文 SHA-256 为 `4f6c9d07ca2c84f67fe923ba1cebda85c715282c32b69b618406388d96c750b3`。首页源码引用 `POST /cgi-bin/sys_dev`，根据返回值选择登录页。这仅是静态线索，实际发出的 HTTP 请求只有各轮的一次 `GET /`。

启动局限可从串口直接核实。板名为 unknown，设备模型为 linux,dummy-virt，日志有 `cat: can't open '/proc/mtd': No such file or directory` 和 `mac_traffic_bridge: module PLT section(s) missing`。原厂 4.4.60 模块无法直接匹配当前 6.1 内核。未出现无线接口。Lighttpd 对若干配置键给出 `unknown config-key` 警告，日志已保留，未改动配置。未验证登录行为。

## 文件和复现

- 顶层 `console.log`、`netstat.txt`、`interfaces.txt`、`ps.txt`、`probes.txt`、`headers.raw`、`body.raw`、`http.raw`、`result.json`、`qemu.cmd`、`curl.cmd` 是 run-03 的副本。console.log 保留完整串口及 QEMU 输出。各快照按原始行摘录，ps 排除了方括号内的内核线程。probes.txt 保存 curl 详细输出，http.raw 由原始响应头及未改动的正文顺序拼接。
- `run-01/` 至 `run-03/` 独立保留各次原始文件。自带工具的结论见 `boot.log`、`boot.json`、`boot.exit`，与手工构造的全系统仿真结果分开。静态依据见 `boot-context.txt`。
- `verification.txt` 核对各次运行无重叠和 HTTP 字节一致性。`integrity.txt` 记录清理后的样本校验、进程和监听检查。pgrep 快照对无关作业仅保留 PID 与程序名。只终止本次启动的三个进程，均已回收，未改动其他作业。已删除 `_work/`，三个回环端口均无监听。
- 复现命令为 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-03/out/commands.sh'`。保留 out 下配套文件。脚本按本次操作整理，使用独立的 `out/replay-日期时间-PID/`，串行运行并清理临时文件。已检查脚本语法，分步执行并核验了本次结果。镜像 current 可能更新，重跑时需比较 debian.sha256 和内核版本，端口及 PID 也会变化。
