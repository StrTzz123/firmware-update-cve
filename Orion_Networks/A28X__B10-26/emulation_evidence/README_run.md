# B10-26 固件 QEMU 仿真记录

**结论**　替换内核后，原厂用户空间可进入 SysV 运行级别 3。原始启动链会复位。在来宾内跳过两个依赖硬件的启动项后，观察到多个常驻进程和网络服务。最完整的一轮为 webmac。尚未取得可用的 Web 页面或升级接口。

**关键区分**　自动工具的 NoWebDaemon 是识别结果。手工仿真可以启动 httpd.elf，但现有记录中来宾没有监听 TCP 80/443，curl 未收到 HTTP 状态行。8 轮来宾共 47 个网络快照，28 次 HTTP 请求和 28 次 HTTPS 连接尝试均未得到 HTTP 响应。未执行升级。

## 对照实验

宿主端口均为服务器 127.0.0.1 上由 QEMU 临时分配的 TCP 端口。下表按启动顺序列出两条映射的宿主端口，进程退出后即失效。这里的时长为宿主墙钟时间。来宾采样时间、各轮 PID 和准确的启停时间见 `runs.json` 及各目录的 `vm.log`。

| 目录 | 启动参数或来宾内调整 | 80 / 443 对应宿主端口 | 时长 | 结果 |
|---|---|---|---:|---|
| sysv | 原始 rcS 和 rc3 列表 | 60805 / 36119 | 20 秒 | dm_app 获取设备类型失败，进入 init [6]，16.86 秒时内核复位 |
| noham | 仅跳过 S21ham | 53709 / 33089 | 102 秒 | 到达 S88httpd。初期 httpd.elf 睡眠，89.34 秒快照出现事件循环和 SNMP，未见 TCP 监听 |
| nodm | 恢复 S21ham，仅跳过 S20dm_app | 58091 / 35097 | 20 秒 | TCP 23 短暂监听，rtcore.ko 加载失败，ssa_process 自检后复位 |
| malta | 保留 ham，跳过 S20dm_app 和 S51ssa_proc | 52843 / 51959 | 172 秒 | 到达运行级 3，最后一次快照在来宾 153.14 秒，出现 TCP 23、UDP 161 和升级进程，未见 Web 端口 |
| web | 同 malta，使用随固件提供的 shell_cli 查询并请求启用 Web | 55959 / 51825 | 104 秒 | 返回码 0，状态内容为空，GET / 失败 |
| webcli | 同 malta，使用 web_cli 和显式模式，记录 CLI 调试输出 | 50851 / 46573 | 107 秒 | 已观察到 CLI 输入、.http_running 和本地 CLI 事件套接字，未监听 80/443 |
| webfs | 同 webcli，使用解包的 /boot 文件树和 24 MiB tmpfs /data | 41335 / 53981 | 110 秒 | /data 挂载成功，Web 日志持续报告读取系统 MAC 文件失败 |
| webmac | 同 webfs，增加一个启动项以填写来宾 eth0 的 MAC | 53315 / 51085 | 106 秒 | 系统 MAC 读取报错消失，仍未监听 Web 端口 |

跳过启动项的方法是在来宾内存的 rc 目录把相应的 S 开头条目临时改名。没有修改厂商二进制、认证设置或宿主上的固件样本。各轮独立重新打包，上一轮的来宾文件变化不会延续。

## 证据和判断

1. 原始启动链明确暴露硬件依赖。sysv/console.log 中依次出现 `mount: mounting ubi0:kernel on /boot failed: No such device`、`mount: mounting ubi2:data on /data failed: No such device`、`invalid module format`、`fail to get dev type`、`dm_phase1_init fail.`、`dm_app was killed, restart the system!` 与 `sysrq: Resetting`。nodm/console.log 有 `ssa was killed, restart the system!`。两个复位都由 -no-reboot 结束本轮，QEMU 返回 0 不代表服务启动成功。
2. malta/observe.log 中的 PID 1 为 init [3]，可见 cli-server、ham、三份 redis-server、rg-upgrade 0 7、upgrade_mgmt、httpd.elf。httpd.elf PID 637 的主线程进入 do_epoll_wait，另有 http-keepalive 线程，能看到本地 `/tmp/vsd/0/mng/cli/.cli_event_http-cli-admin`。部分硬件相关服务反复自检，见 malta/console.log。未验证升级是否可用。
3. 来宾 eth0 为 192.168.0.1/24，lo 为 127.0.0.1。malta/netstat.txt 显示 rg-telnetd 在 IPv4 与 IPv6 上监听 TCP 23，rg-snmpd 绑定 UDP 161、IPv4 UDP 49312 和 IPv6 UDP 46749。后两项在各轮变化，未认定为固定接口。Redis 使用 /tmp/redis/redis_host.sock、redis_de_global.sock、redis_ce_global.sock。未连接 Telnet、SNMP 或 Redis。
4. webfs/console.log 的挂载表显示 /data 为 24 MiB tmpfs，/var/upgrade_mount 也由原厂脚本挂载。/boot 是解出的三个原厂文件，未模拟闪存持久化。来自 /tmp/vsd/0/oam/httpd/.http_dump.txt 的 `read DM_SYSMAC_FILE_FULLPATH failed` 约每 10 秒出现一次。webmac 在 S19lab_net 中读取来宾 eth0 的 MAC，在 /tmp/dm/.sysmac 为空时写入 5254.0012.3456。该报错随之消失。原始试验的板级设备初始化仍无法完成。
5. webmac 的启动日志和进程快照显示 httpd.elf、rg-upgrade 和 upgrade_mgmt 分别为 PID 666、573、574。netstat 记录了 rg-telnetd 的 TCP 23、rg-snmpd 的 UDP 161、35685 和 56740，并在来宾 56.53 秒观察到 dhcp6.elf 绑定 IPv6 UDP 547。这些端口均未向宿主转发。来宾内置 CLI 对 `show http web-server` 和 Web 启用命令给出空 content。即使调试日志回显正确的命令且退出码为 0，也无法据此断定设置生效。仍缺少真实硬件支持与完整初始化状态，未能确认导致 Web 不监听的唯一原因。
6. 宿主 ss 中 53315 和 51085 对应 qemu-system-mips。对前者用 HTTP 发送 `GET /`，典型错误为 `curl: (56) Recv failure: Connection reset by peer`。后者 TLS 握手失败，典型错误为 `curl: (35) Send failure: Broken pipe`。HTTPS 握手在 HTTP 请求发出前中断。未观察到登录页、重定向或可验证的升级 HTTP 接口。

## 样本与仿真边界

- 服务器为 Tsinghua（manakaao），目录为 `~/lab_runs/B10-26/`。运行记录使用服务器时区 UTC+08:00，日期为 2026-12-29。内核串口使用自开机起的秒数。
- 样本为 30,074,477 字节的 MIPS RPM，SHA-256 见 `sample.sha256`。所有仿真和解包都在这台服务器上执行。远端以普通用户操作，使用 `TMPDIR=_work` 的绝对路径并禁用 Python 字节码缓存。
- 7-Zip 16.02 的 `7z x -so sample.fw` 已逐层展开 gzip 并输出 cpio。首次多接一层 `gzip -dc` 报 `gzip: stdin: not in gzip format`，去掉这一步后得到 SVR4 newc。外层含两份引导程序、kernel.ubi、rootfs.ubi、内核镜像及配置等。kernel.ubi 的三个文件和外层对应文件逐字节相同，未发现独立 data 卷镜像。
- `rootfs.ubi` 的镜像序号为 1480733013，卷名 rootfs，PEB 131072 字节、LEB 126976 字节。提取目录为 `_work/ubi/1480733013/rootfs`。产品标识 nbs5700，rootfs v1.0，构建时间 2025-04-24 15:32:54。BusyBox、SysV init 和 httpd.elf 为 ELF32 MSB MIPS32r2，o32，动态解释器为 `/lib/ld-uClibc.so.0`。
- 普通用户解包出现 1543 次 `extract_dents Warn: DEV Fail: [Errno 1] Operation not permitted`，原文见 `extract.log`。打包器从 UBIFS 读取每个文件的模式、属主和设备号，直接写入 newc，保留 3798 个卷内条目，其中 1543 个为设备节点。宿主没有创建这些设备节点。初次解包列表的 0600/0700 是宿主模式，原始模式见 `ubifs_manifest.txt`。文件末尾标有实验用 /lab 内容。
- 指定程序在 `~/IotAgentQemu` 执行，识别出 mipseb 和 uClibc，返回 `NoWebDaemon`，退出码 1，无 host_port、readiness 或响应。脚本在这个分支直接打印 JSON 后返回，未执行 --json 的写文件语句。已将 `boot.log` 中完整 JSON 原样复制为 `boot.json`。固件实际由 S88httpd 调用 /sbin/httpd.elf。
- 原厂 uImage 对应 Realtek 平台，配置含 `CONFIG_RTK_MIPS=y` 和 `# CONFIG_MIPS_MALTA is not set`。服务器的 qemu-system-mips 仅提供 malta 和 none。使用服务器上的大端 Debian 4.19.0-21-4kc-malta 与配套 mii、pcnet32 模块，未运行原厂 U-Boot 或原厂内核。外层内核文件名含 3.10.18，内核配置头和实际厂商模块 vermagic 均为 3.18.24，详见 layout.txt 和串口。
- QEMU 10.2.1，Malta / 24Kf / TCG，单核 256 MiB。由 /lab/boot 配置 lo 和 eth0，再将 PID 1 交给固件原有 `/sbin/init 3`，经 inittab、rc S 和 rc 3 启动。每轮仅有一个本任务 VM，使用内存 rootfs，未接宿主磁盘。网络为 restrict=on 的用户态网络，宿主只监听 127.0.0.1，来宾 IPv4 为实验指定的 192.168.0.1/24，未转发其他服务。

另用原始 uImage 做了一次无网络的加载检查。Malta 的 -kernel 加载器报告 `The image is not ELF`，退出码 1，串口为空。原厂配置同时明确 `# CONFIG_BLK_DEV_INITRD is not set`。直接加载原始包无法使用本次的 initramfs 路径。原始命令和报错见 stock/loader.log 与 stock/qemu.stderr.log。

## 如何复查

- `out/console.log`、`out/observe.log`、`out/netstat.txt`、`out/ss-host.txt` 和 `out/probes.txt` 是 webmac 这一轮的原样副本。每个子目录的同名文件只属于该轮，避免不同时间和环境混在一起。原始控制台使用 CRLF，部分原厂程序带 ANSI 控制字符。
- ttyS0 保存内核、启动脚本及 CLI 的 stdout/stderr。ttyS1 记录来宾 uptime、ifconfig、netstat -lntup、/proc/net/{tcp,tcp6,udp,udp6}、进程和部分等待状态。netstat.txt 是 ttyS1 中带时间的完整网络块。noham 中旧版 netstat 对 UNIX 套接字有 `bogus data` 提示，更晚各轮直接保存了 /proc/net/unix。
- ss-host.txt 仅检查这次映射的两个宿主端口。probes.txt 包含 curl 命令、时间、详细诊断和退出码。从 web 开始，各轮的 `*s-http.raw` 和 `*s-https.raw` 保留 curl -i 的原始标准输出。零字节对应未收到响应头或正文，错误保存在 probes.txt。HTTPS 使用 -k，未跟随重定向。只向本轮回环转发端口请求根路径。
- `vm.log` 记录实际的 QEMU 命令、端口、PID 与退出原因。`qemu.stderr.log` 中的 signal 15 如与同轮 vm.log 的 stopping own guest 对应，表示采集到时主动停止。相关脚本、进程摘要和校验记录见 `commands.sh`、`runs.json`、`verification.txt`、`cleanup.txt`。
- 复跑需保留整个 out 目录，包括 mkram.py、runvm.py、index.py、layout-extra.sh、try-stock.sh 和各轮 guest-*.sh。以下命令从本机发起，所有提取和仿真均在 Tsinghua。结果写入独立的 out/replay-*，不会覆盖这次记录。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B10-26 && bash out/commands.sh webmac'
```

把 webmac 换成 malta 可不启用 CLI 调整，换成 sysv 可复核原始启动链，换成 all 则顺序复跑所有模式。工具会先核对 sample.fw 指纹，在 _work 已存在时退出，结束后只清理本轮创建的 _work。所用内核、模块与工具信息见 environment.txt。

## 完成检查

已对照各轮端口、curl 退出码、串口和进程记录，复跑了 commands.sh extract，确认主文件指纹、工具输出和 3798 个 UBIFS 原始条目一致，见 replay_check.txt。已用 pgrep -a qemu-system 核对本任务名称和 PID，其他任务的 QEMU 未干预。_work 已删除。原始日志包含来宾调试信息，保留为仅当前用户可读。

