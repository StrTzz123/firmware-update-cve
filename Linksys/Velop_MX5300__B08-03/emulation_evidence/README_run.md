# B08-03 固件全系统仿真记录

**结论**　Linksys bronx 1.1.10.208526 的原厂用户态可启动。用 QEMU ARM virt 和替代内核运行原厂 BusyBox init，固件自行配置 LAN 并拉起 Lighttpd 1.4.39。HTTP 与 HTTPS 首页多次返回 200，标题为 **Linksys Smart Wi-Fi**。升级页要求认证。原板启动链、真实闪存写入、交换芯片、无线与升级流程仍未验证。

本次运行位于清华服务器 manakaao 的 `~/lab_runs/B08-03/`。时间为服务器时间 2026-12-29 02:33 至 02:42（UTC+08:00）。固件启动期间把来宾时钟改到了 2012-10-11，故 HTTP Date 与宿主时间不同。时序以 `full-run.log` 和来宾 `/proc/uptime` 为准。所有转发现已关闭。

## 结果与证据

| 轮次 | 环境及转发 | 观察结果 |
| --- | --- | --- |
| 指定工具 | ARM 小端、uClibc，宿主回环 55239 → 来宾 192.168.0.1:80 | `boot.json` 的 outcome 为 `BootFail`，boot_s 为 57.408，工具退出码为 0。`GET /` 被重置。|
| stock | ARM virt，原厂 init，单网卡 eth0 预设 192.168.1.1，55017 → 80，48291 → 443 | 运行 85.2 秒。进入原厂服务启动阶段，缺少 br0，两个 curl 均收到连接重置。首次诊断脚本未能打开 /dev/null，只有串口证据，未取得 netstat。|
| full | ARM virt，原厂 init，virtio 网卡改名为 br0，固件自行分配 192.168.1.1/24。34537 → 80，56803 → 443 | 运行 181.8 秒，取得 20 组完整快照。来宾首次观测到 Lighttpd 监听时 uptime 为 118.63 秒。宿主启动约 127 秒后收到首个 HTTP 200。关机前复测成功。|

**读结果时请区分**　`boot.json` 与 `boot.log` 保留指定工具的原始结果。`full.json`、`console.log`、`guest.log`、`netstat.txt` 和 `probes.txt` 对应最后一轮。`stock/`、`full/` 内各有当轮的 QEMU 命令、端口、串口和 curl 输出。`*.stderr` 及 `*-run.log` 保留报错和宿主时间。

### 实际 HTTP 响应

请求均发往服务器 127.0.0.1 的转发端口，使用 `Host: 192.168.1.1`。禁用代理，未跟随跳转。HTTPS 使用 `--insecure`，未验证证书信任链。

| 请求 | HTTP 状态 | 证据 |
| --- | --- | --- |
| HTTP GET / | 200 OK | `full/first-http.raw`、`full/root-http.raw` |
| HTTPS GET / | 200 OK | `full/root-https.raw` |
| HTTPS GET /fwupdate.html | 401 Unauthorized，WWW-Authenticate 为 Basic | `full/update-page.raw` |

三份 curl 正常解码的首页正文均为 8,414 字节，SHA-256 均为 `efdee61c65abcf5ed5d62120bda997ee6425df5fb27b722b7810e5869858f85f`。`full/wire-http.raw` 和 `full/wire-https.raw` 另存了 `curl -i --raw` 的原样输出，含 HTTP 分块边界。`probes.txt` 按常规请求与原始传输两组汇总，每次均有时间、命令和退出码。401 对应的 curl 退出码也为 0，应看状态行判定。

只做了只读请求。没有尝试登录，没有提交文件，没有写入升级分区。快照中曾出现 `/usr/sbin/fwupc`。文件列表中的 `/www/JNAP/index.cgi` 指向 `/usr/sbin/jnap`，串口曾提示等待 JNAP 就绪，未对 JNAP 发请求。首页结果不能证明登录、动态接口或升级成功。

### 来宾端口与接口

下表根据末次 `netstat -lntup` 整理。除 80 和 443 外，最后一轮其他端口没有转发到宿主。监听和 UDP 绑定不代表已验证相应应用协议。

| 进程 | TCP | UDP | 绑定范围 |
| --- | --- | --- | --- |
| lighttpd | 80、443、8080、10000、11161、52000 | — | IPv4 和 IPv6 通配 |
| dnsmasq | 53 | 53、67 | 53 双栈，67 IPv4 |
| mdnsd | — | 5353、38042 | IPv4 通配 |
| IGD | 49152 | 1900、55336 | IPv4，55336 仅回环 |
| redirector | 51000 | — | IPv4 通配 |
| nmbd | — | 137、138 | 192.168.1.1 和 IPv4 通配 |
| stunnel | 8081、8082 | — | 仅 127.0.0.1 |
| syseventd | 52367 | — | 仅 ::1 |

`interfaces.txt`、`ps.txt`、`netstat.txt` 来自收尾快照。`timeline.tsv` 汇总每次快照的启动秒数、PID 1、地址、服务和监听情况。`br0` 首次观测到 IPv4 地址在 81.12 秒，89.52 秒见 HTTP 启动脚本，98.01 秒见动态配置文件，118.63 秒见监听，167.78 秒的末次快照仍在监听。采样时间只给出首次观测的上界。

## 解包与启动方法

- `sample.fw` 共 59,637,760 字节，SHA-256 为 `a070580173435b5d5af6ba8bd66e18c6489d1e23f5d622d96d3008b1726a85b5`。开头为 ARM OpenWrt FIT，标记 Linux 4.4.60，DTB 标记 Qualcomm IPQ807x/AP-HK09。UBI 起点为 `0x600000`，共 406 个物理擦除块。卷 0 名为 ubifs，映像序号 1702123468。
- `binwalk` 定位后用 `dd` 取出 UBI，先执行 `ubireader_extract_files`。默认解包没有保留执行位，使用 `extract_modes.py` 重新提取至 `_work/fs/1702123468/ubifs`，从 inode 恢复普通权限，不在宿主执行 chown 或设置 set-id。`layout.txt` 含 3,933 个普通文件、391 个目录（含根）和 762 个符号链接，以及主程序 file 和 readelf 输出。BusyBox、Lighttpd、JNAP 等为 ELF32 ARMv7 小端 EABI5 软浮点 ABI，动态加载器为 `/lib/ld-uClibc.so.0`。
- 指定工具在 `~/IotAgentQemu` 下执行，原脚本未改。`harness-qemu.sh` 通过 `IOT_QEMU_ARM` 为用户网络添加 `restrict=on` 并记录 QEMU 参数。两个手工启动也都使用隔离的用户网络，仅监听宿主回环，未挂载宿主文件系统。
- QEMU 10.2.1 的机器列表未找到对应 IPQ807x 板型。两个手工启动均用 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和配套 virtio 模块、Cortex-A15 双核、768 MiB、TCG。rootfs 以 newc initramfs 装入内存，归档属主统一为 0:0。追加的 `/lab/entry.sh` 加载驱动，启动只读采样脚本，然后 exec 原厂 `/sbin/init`。原厂 `/etc/inittab` 的 sysinit、wait、once 及服务脚本全部保留。未单独代启 Web 进程或替换网页。
- full 轮预挂 devtmpfs，解决早期 /dev/null 缺失，通过独立 virtio 串口采集来宾快照。连接宿主转发的网卡从 eth5 改名为 br0，另五个接口 eth0 至 eth4 分别连到无宿主连接的独立虚拟集线器。`qemu.stderr` 中对应的 hub 警告符合该布置。`br0` 是单网卡，无法转发二层桥流量。

## 失败原文与边界

| 来源 | 原文节选 | 影响 |
| --- | --- | --- |
| `boot.log` | `no TCP listener on guest port 80`、`ConnectionResetError: [Errno 104] Connection reset by peer` | 工具能识别 lighttpd，但未等到 HTTP。原始根目录的 /etc/lighttpd.conf 指向尚未生成的 /tmp/lighttpd.conf。完整启动中该文件由 Rainier Lua 脚本生成。配置时机和等待时间是可能因素，首轮日志不足以单独确认根因。|
| `stock/console.log` | `can't open '/dev/null'`、`bridge br0 does not exist!` | 首轮采样启动过早，单网卡与固件预期不符。该轮也比成功轮首次 HTTP 响应时间短。|
| `console.log` 246、271 行 | `Cannot find syscfg partition, assuming /dev/`、`Starting syscfg with default settings using file store (/tmp/syscfg.db)` | 无对应 MTD/UBI 分区，固件自行回退至易失配置。格式化失败信息来自来宾，未挂载物理闪存。|
| `console.log` 337、402、409 行等 | `SSDK Init Fail! RV[-26]`、`BTLE interface failed`、`add bridge failed: Package not installed` | 缺少原板交换机、蓝牙、Wi-Fi 等外设。6.1 内核的 bridge、UBI 和 UBIFS 配置为模块，本次可用模块目录没有这些模块。|
| `console.log` | `can't add eth0 to bridge br0: Operation not supported`、`iptables-restore: unable to initialize table 'raw'` | 物理 LAN 交换及防火墙语义不完整，不能据此评估实机网络策略。|
| `console.log` 550、594 行等 | `Not ready for JNAP. Sleeping for 15 seconds...`、`linkstate: cannot connect to devicedb server` | 仍有服务等待或连接失败。未确认所有后台功能就绪。|

## 复现与清理

在本机执行以下命令即可在同一服务器顺序重放。首次运行由分步命令完成，`commands.sh` 把这些命令和采集脚本串联起来。额外的页面采集在此次实测中于启动后约 145 秒单独执行，重放时由 `launch.py` 定时调用。端口每次动态分配，结果另存到 `out/replay-时间-PID/`。需要保留 `out/` 下的脚本、原样本和原工具。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-03/out/commands.sh'
```

本次三轮顺序执行。工具自行关闭虚拟机，后两轮在采集结束后由启动器向各自子进程发送 SIGTERM 并等待退出。`qemu.before` 和 `qemu.after` 仅列共享服务器的 PID 和程序名。按本项目路径过滤 `pgrep -a qemu-system` 的结果为空，其他任务未操作。已删除 `_work/`，样本复核通过，见 `cleanup.txt`、`sample.check` 和 `inputs.check`。

