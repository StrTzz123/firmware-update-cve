# B10-16 固件全系统仿真记录

2026-12-28 UTC · Tsinghua 远程 Linux · `~/lab_runs/B10-16/`

**可以启动到固件自己的串口 shell，部分 Web 功能可达。** 用 ARM virt 内核后，固件的 BusyBox init 跑完了最后一个启动脚本 `S099local`。默认分支的 XGUI 随后退出。模拟按键检测结果进入固件自带的另一分支后，HTTP 服务在来宾 TCP 8080 监听，首页可读。原装内核未见启动输出。电话功能、登录后的 Web 界面及实际刷写流程未测试。

## 各轮结果

下表端口为采集当时的值，均已关闭。宿主指 Tsinghua，所有宿主转发只绑定 `127.0.0.1`。QEMU 预留的转发端口不代表来宾服务已经启动。

| 证据 | 启动方式 | 实测来宾监听及 HTTP 结果 |
|---|---|---|
| `boot.json`、`boot.log` | 按要求首先运行原样的 `emu_boot_probe.py` | `ReachOK`，27.163 秒，宿主 39407 → 192.168.0.1:80，`GET /` 返回 200，正文 85 B |
| `original-*.log`、`original.exit` | 样本 zImage，单独测试 virt 早期串口，无外接 rootfs | 10 秒未收到任何串口字节，timeout 退出码 124 |
| `base/` | 通用内核，固件原始 inittab 和 rc 脚本 | 到达 shell，只有 portmap TCP/UDP 111。eth0 未保留 IPv4，宿主 57403 → 80 的 curl 7 秒超时 |
| `ram/` | 两个数据分区用 tmpfs，记录 XGUI 返回码 | XGUI 退出码 1。手动恢复 eth0 为 192.168.1.179/24 后仍只有 portmap TCP/UDP 111，33033 → 80 连接被重置 |
| `post/` | tmpfs，加上模拟按键结果 `postdetect=1` | 固件自行配置 192.168.1.179。portmap TCP/UDP 111，BusyBox httpd TCP 8080，宿主 44963 → 8080，首页 200 |
| `harness/` | 复测小工具，在关闭前额外记录串口、netstat 和 curl | `ReachOK`，24.038 秒，51857 → 192.168.0.1:80，`166/httpd`，curl 和工具均返回 200 |

首次工具另有 34191 → 443 和 54421 → 8080 两条转发。在首轮外部并发执行的一次 curl 收到 `curl: (56) Recv failure: Connection reset by peer`，见 `harness-curl.txt`。初次工具自身的响应完整，独立 curl 失败的具体时点和原因无法确定。复测在 VM 存活期采集成功，`harness/console.log` 可见它在 `/webroot` 直接运行 `/usr/sbin/httpd`。此结果只能说明该服务可以独立运行。各次来宾快照均未见 TCP 443 监听。

## Web 兼容性基线

顶层 `console.log`、`netstat.txt`、`probes.txt` 为 `post/` 同名文件的逐字节副本。这里的 post 指固件分支，本实验发出的 HTTP 请求均为 GET。未使用凭据，未上传固件、提交表单或触发升级。

| GET 路径 | 返回值 | 原始 curl 输出 |
|---|---|---|
| `/` | HTTP/1.0 200 OK，HTML meta refresh 指向 `/html/top.html` | `post/get-8080-0.http` |
| `/html/top.html` | 401 Unauthorized | `post/get-8080-1.http` |
| `/html/upgrade.html` | 401 Unauthorized | `post/get-8080-2.http` |
| `/html/ota.html` | 401 Unauthorized | `post/get-8080-3.http` |

三次 401 均包含 `WWW-Authenticate: Basic realm="Web Server Authentication"`。工具与 8080 服务返回的 85 字节正文都与解包出的 `webroot/index.html` 完全相同，见 `verification.txt`。升级页面的表单在静态 HTML 中指向 `/cgi-bin/ota-upgrade-cgi`，仅记录了引用，未验证该 CGI 的动态行为。当前可复现首页及认证提示，无法据此判断真实闪存写入、重启或升级后持久化。

## 镜像和启动差异

- `sample.fw` 为 41,370,384 字节。头部包含 `ota_BCM911188SV_x6_v6_5_.bin`，`/etc/product` 为 6924。样本校验值见 `sample.sha256`。工具、内核、模块版本与哈希见 `environment.txt`。
- `0x100` 起为小端 ARM zImage，内核字符串为 Linux 3.4.74。`0x294310` 起为 UBI，共 295 个 128 KiB 物理擦除块，卷 1 为 rootfs。详见 `binwalk.txt`、`kernel-info.txt`、`ubi.txt`。7z 无法直接打开该卷，改用 ubi-reader 0.8.16 解包。
- 常规解包四次报 `DEV Fail: [Errno 1] Operation not permitted`。第二次在普通用户权限下用 `restore.py` 恢复执行位，记录设备元数据，由 `pack.py` 在 newc 归档内创建 console、null 和两路 ttyAMA 设备项。未在宿主创建设备节点。宿主提取目录保留所有者读写权限，归档按 root 属主打包。共 686 个常规文件、197 个符号链接、129 个目录（含根）。`layout.txt` 列出文件、设备、两个内置 tar 包目录和主程序 ELF 头。
- BusyBox、XGUI、post、升级程序及两个 CGI 为 ARM 32 位小端 EABI5，解释器为 `/lib/ld-linux.so.3`，工具识别为 armel/glibc。init 和 httpd 均链接到 BusyBox。
- 样本内核带 BCMRING 平台字符串，QEMU 10.2.1 机型列表中没有相应板型。原装内核静默可能与物理地址、串口或板级初始化有关，空日志无法定位具体停点。`kernel-info.txt` 中的内核字符串为静态提取结果。
- 自建 VM 使用 `qemu-system-arm`、TCG、virt、Cortex-A15、1 核、512 MiB、Linux 6.1.0-50-armmp。内存根文件系统不挂载宿主磁盘。用户网络设置 `restrict=on`。引导脚本 `lab-init` 挂载 devtmpfs，加载 virtio 网络相关模块，再 exec 固件 `/sbin/init`。见各轮 `qemu.cmd`、`serial.in`、`dmesg.log`、`state*.txt`、`host-ss.txt` 和 `run.log`。基线中原始启动脚本对不存在的 MTD 设备进行了挂载及恢复尝试，来宾没有可写的真实闪存。
- `base/console.log` 第 454、683 行显示两分区挂载各重试十次后失败。第 704 行为 `ifconfig: invalid hw-addr ota_GetCtrlBlock`。第 839–841 行已到串口提示。原厂 3.4.74 模块不适配当前内核，/proc/mtd 仅有表头。
- `ram/console.log` 第 236、239 行确认内存挂载成功。仍有 /dev/mmdma、/dev/fwdog、GPIO 和 OTA 控制块错误。第 538–540 行中 `Cannot open the halaudio driver, errno = 2` 紧接着 `[LAB] XGUI exit=1`。这是退出前最后一条硬件错误，现有证据不能证明它是唯一原因。
- `startup.txt` 摘录按键判断和启动路径。默认 `postdetect=0` 时运行 XGUI。仅在 `post` 轮的内存镜像中把该值设为 1，触发 `S095onephone_apps` 已有的 `httpd -h /webroot -p 8080`。详见 `post/console.log` 第 352–379 行。该分支没有在同一时间启动正常的 XGUI。HTTP 探测后等待约 8 秒再取第二次监听快照，仅说明短时可用。各轮脚本差异保存在 `base.diff`、`ram.diff`、`post.diff` 中，空的基线 diff 表示未改厂商脚本。

## 复跑和清理

从本机通过 SSH 执行以下命令。默认 `all` 按表中顺序串行执行，`post` 单独复现 8080 路径，`layout` 仅重新解包检查。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-16/out/commands.sh post'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-16/out/commands.sh all'
```

脚本要求原始样本校验通过，使用新建的 `_work/`，每轮完成后将结果移到独立的 `out/replay-*`。动态端口请查对应的 `ports.json` 或 `boot.json`。本次每次只运行一台属于本任务的 VM，未操作共享服务器上的其他 VM。

已执行 `bash out/commands.sh post` 验证单独复跑，证据在 `replay-20261228T204908Z-1412440/`。第二次 60815 → 8080 仍得到 200、401、401、401，两个时点均有 111 和 8080。首次采集按各步骤执行，未再重复整套 `all`。原始样本校验及本任务 QEMU 退出检查见 `cleanup.txt`。为避免记录其他实验的参数，`qemu.before` 和 `qemu.after` 仅保留进程号及名称。
