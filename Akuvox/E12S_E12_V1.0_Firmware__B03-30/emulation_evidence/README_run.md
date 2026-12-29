# B03-30 · E12 V1.0 / 12.30.2.102 全系统仿真

清华服务器 Tsinghua，2026-12-28。下文使用 UTC。工作目录为 `~/lab_runs/B03-30`，文中相对文件名从 `out/` 计算。

**已启动固件用户态，能访问原厂登录页。** 在 QEMU Malta 上运行 Linux 4.19，PID 1 为样本内的 BusyBox init。原厂脚本和 pmonitor 拉起了 lighttpd 及三个 FastCGI 后端。原厂 3.10.14 内核没有产生可确认启动的串口输出。Flash、驱动及设备外设未完整仿真，不能据此判断升级写入或重启后持久化是否正常。

## Web 验证

首次成功运行时间为 15:16:05.945 至 15:16:47.910。约 24.3 秒后开始 curl。服务端返回的 Server 字段为 `EasyHttpServer`，来宾进程和监听表确认 Web 服务由 `/app/bin/lighttpd` 提供。下列端口仅在该轮隔离网络命名空间内有效，运行结束即关闭。

| 主机回环端口 → 来宾 | 请求 | 结果 | 原始响应 |
|---|---|---|---|
| 39693 → 80 | HTTP GET `/` | 200，467 字节正文 | [http-root.http](http-root.http) |
| 44949 → 443 | HTTPS GET `/` | 200，467 字节正文 | [https-root.http](https-root.http) |
| 39693 → 80 | HTTP GET `/fcgi/do?id=1` | 200，15,563 字节正文，标题 Door Phone，包含 LoginTable | [http-landing.http](http-landing.http) |

两个首页正文均与样本的 `/app/resources/www/htdocs/index.html` 逐字节相同，SHA-256 为 `982b813eec0cd8c996d1260423bc2d72e244902e56e7d918dacd06bd9a8bfe78`。第三次请求沿用首页 JavaScript 中的跳转目标。HTTPS 使用 curl `--insecure`，未验证证书信任链。没有提交登录信息、调用升级接口、上传文件或执行刷写。

[probes.txt](probes.txt) 保留命令、原始响应及退出码。各 `.http` 和 `.stderr` 文件分别保存 curl 标准输出与错误输出。见 [result.json](result.json)、[timing.txt](timing.txt)、[verification.txt](verification.txt)。[boot.json](boot.json) 专门保留第一次自动探测的失败结果。

## 来宾网络与进程

`eth0` 经 DHCP 取得 `10.0.2.15/24`，`lo` 为 `127.0.0.1`。成功轮由原厂网络程序配置地址。来宾启动后约 16.34、20.77 和 38.98 秒分别记录一次进程和端口。三次均可见 lighttpd PID 242 和下列三个本地 FastCGI 进程。

| 绑定范围 | 协议和端口 | 程序与观察范围 |
|---|---|---|
| 来宾所有 IPv4 地址 | TCP 80、443 | lighttpd，已验证首页 |
| 来宾回环 | TCP 9000 | fcgiserver.fcgi，配置映射 `/fcgi`，已验证登录页 |
| 来宾回环 | TCP 9001、9002 | onvif.fcgi 和 api.fcgi，配置分别映射 `/onvif`、`/api`，只确认监听 |
| 来宾所有 IPv4 地址 | TCP 8081 | phone，只确认监听 |
| 来宾所有 IPv4 地址 | UDP 5060、3702 | sip 和 onvif.fcgi，仅记录绑定 |
| 来宾所有 IPv4 地址 | UDP 5555、60555 | selftestd，仅记录绑定 |

netconfig 在前两次快照里还绑定过临时 UDP 端口 47532、55473，最后一次已消失。[netstat.txt](netstat.txt) 为最后一次来宾 `netstat -lntup` 原始输出。[diagnostics.log](diagnostics.log) 包含三次网络、进程、挂载、Unix 套接字和内核快照。[host-ss.txt](host-ss.txt) 是该轮服务器隔离环境内的 `ss -lntp`，只有两个 QEMU 转发端口。来宾监听与主机转发分开统计。

## 解包和启动经过

1. 在远端读取 `emu_boot_probe.py`。样本为 RAR5，7z 提取出 `E12 V1.0/12.30.2.102.rom` 和更新说明。binwalk 识别出下列结构，偏移均相对 ROM。用 unsquashfs 分别解出两套文件后，依据 `/etc/init.d/rcS` 将第二套复制到临时根目录的 `/app`。BusyBox、lighttpd、FastCGI 及升级程序均为 ELF32 MIPS32r2 小端，用户态使用 uClibc。完整文件清单和 ELF 头见 [layout.txt](layout.txt)，启动脚本和配置行见 [startup-evidence.txt](startup-evidence.txt)。
2. 在 `~/IotAgentQemu` 调用指定的探测工具。工具进程退出码为 0，但 JSON 中 `outcome=BootFail`，`ok=false`。它选择的 `/usr/sbin/httpd` 指向 BusyBox，实际命令尝试在 `/www` 下运行，首页却位于 `/app/resources/www/htdocs`。回环端口 57099 上的 GET / 收到 `HTTP/1.0 404 Not Found`，共 231 字节。见 [boot.log](boot.log)、[harness-console.log](harness-console.log) 第 196 行起。工具另外转发的 443 和 8080 不代表来宾有对应服务。
3. 尝试原始内核。校验 uImage 头和载荷 CRC，LZMA 解压后按头中载入地址 0x80010000、入口 0x80432ee0 封装 ELF，保留内核载荷。当前 qemu-system-mipsel 仅列出 malta 和 none，没有样本对应的 T30 板级机型。Malta 下等待 15 秒，两路串口均为 0 字节，timeout 返回 124。板级差异是可能原因，无法从空日志定位内核停点。见 [build.txt](build.txt)、[vendor-qemu.log](vendor-qemu.log)、`vendor-*.log` 和 `vendor.exit`。
4. 改用服务器已有的 Debian `4.19.0-21-4kc-malta`，QEMU 10.2.1，24Kf，256 MiB，PCnet。临时 newc initramfs 含原始两套文件、控制台设备节点和匹配内核的 mii、pcnet32 模块。引导脚本执行 `exec /sbin/init`，由原厂 inittab、rcS、init.sh、app.sh、tools.sh 和 pmonitor 接管。另一串口仅供记录。首次可写根目录对照见 [stock/](stock/)，采集首次快照后曾用 ifconfig 重设同一来宾地址。此轮 Web 未就绪，curl 分别返回 56 和 35。
5. 对照轮的 [stock/console.log](stock/console.log) 第 587、1569 行报 `server.c.1353) can't find groupname root`。tools.sh 第 19 行在可写环境中把 `/app/config/web/group` 复制到 `/etc`，组名从 `root` 变为 `Root`，与 lighttpd.conf 所需的小写名称不符。成功轮在 RAM 中将 `/etc` 和 `/app` 绑定并只读重挂，模拟源分区的只读语义。覆盖操作失败，保留原有 `root` 组。未改固件程序、配置或启动脚本，也未手工启动 Web 进程。顶层主日志与 [ro/](ro/) 下对应记录一致。

| ROM 偏移 | 类型 | 用途 |
|---|---|---|
| 604428 / 0x9390C | uImage，Linux 3.10.14__isvp_monkey_1.0__ | 原厂内核 |
| 2506868 / 0x264074 | SquashFS 4.0，XZ | 根文件系统 |
| 4444276 / 0x43D074 | SquashFS 4.0，XZ | 应用文件系统，挂载目标 /app |

## 仿真边界与原始错误

[console.log](console.log) 是串口原文，[dmesg.log](dmesg.log) 是末次内核环形缓冲区。下列现象在成功轮仍存在。

- `mount: mounting /dev/mtdblock5 on /app/ failed: No such device`，`/dev/mtdblock6` 同样缺失。应用文件已放在 /app，/data、/config 和 /backup 依赖易失 RAM。原脚本对缺失的 /dev/mtd6 执行初始化时失败，没有映射主机块设备。另见 `Err: can not open file /dev/mtd1`。
- `insmod: can't insert '/app/drivers/misc.ko': invalid module format`。sinfo.ko 同样失败。串口第 167、171 行记录模块 3.10.14 与内核 4.19 的版本及 ABI 差异。还出现 `open /dev/gd32 error`、`i2c_open failed!` 和 /proc/misc0、看门狗、传感器等依赖缺失。
- VM 用独立网络命名空间和 QEMU 用户网络 `restrict=on`，只通过本机回环访问。固件内置外部服务无法解析或连接。观察窗口约 42 秒，不能推出长期稳定性、音视频硬件、真实 SIP 通话或 OTA 升级可用。

## 复现与清理

在客户端执行以下任一条命令。所有解包、QEMU、curl 和日志写入均在远端完成。默认按顺序重做工具探测、原厂内核尝试、可写根目录对照和只读挂载验证。`--web` 只运行已验证的只读方案。脚本使用现有环境，要求 `_work` 尚不存在，每次结果保存到新的 `out/replay-XXXXXXXX/`。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-30/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-30/out/commands.sh --web'
```

- [commands.sh](commands.sh) 设置 PATH、临时目录与缓存，调用 [build.py](build.py)、[guest-start-ro.sh](guest-start-ro.sh)、[guest-observe-ro.sh](guest-observe-ro.sh)、[run.py](run.py) 和 [check.py](check.py)。对照轮使用 build-stock.py 和无 -ro 后缀的来宾脚本。QEMU 实参见 [qemu-argv.txt](qemu-argv.txt)。初次工具调用使用 [qemu-system-mipsel](qemu-system-mipsel) 保留原有串口套接字并镜像日志，另加网络限制。最初尝试额外隔离 PID 命名空间时，bwrap 在启动 Python 前挂载 proc 失败，原文在 [bwrap-pid-error.log](bwrap-pid-error.log)。之后保留只读宿主挂载、工作目录写入和网络隔离。
- 从清空的工作区实际复跑了 `--web`。复跑时间为 15:17:53.693 至 15:18:33.890，回环端口 58557 和 43989。三次 GET 均返回 200，与首次成功运行的对应正文完全一致。见 [复跑结果](replay-8XlCFSDH/result.json) 和 [复跑校验](replay-8XlCFSDH/verification.txt)。
- 各轮按顺序启动，采集结束后只终止并回收本任务的 VM。成功轮 `qemu.stderr` 中的 signal 15 来自记录程序主动收尾。用 `pgrep -a qemu-system` 按本目录路径筛选，不记录其他任务的完整参数。两次清理均确认匹配数为 0，删除了 `_work/`，复核样本 SHA-256 与 [original.sha256](original.sha256) 一致。见 [首次清理](cleanup.txt)、[复跑清理](replay-8XlCFSDH/cleanup.txt) 与 [最终检查](final-check.txt)。

