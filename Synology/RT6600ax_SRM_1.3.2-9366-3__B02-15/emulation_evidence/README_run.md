
### 两核虚拟机上的原厂 Web 服务

`console.extended.log` 第 195 行出现 `SynologyRouter login:`。205 秒左右的采样显示 `rootfs_ready=32.82`、`runlevel1=84.03`、`cgi_key_ready=104.41`、`volume_ready=121.59`、`network_start=152.56`。尚未出现整体启动完成时间。该时刻 `httpd-sys stop/waiting`，`rngd` 已正常运行。

随后由观察脚本在来宾内执行 `/sbin/initctl start httpd-sys`。第 426 行显示 `httpd-sys start/running, process 3945`，退出码 0。Apache 自己记录了 `/usr/bin/httpd -D SSL -f /etc/httpd/conf/httpd.conf-sys`。未使用替代 Web 服务器，也没有进入直接调用 httpd 的备选分支。

| 宿主环回 TCP 端口 | 来宾 TCP 端口 | GET / 的实际结果 |
| ---: | ---: | --- |
| 38485 | 80 | 302，Location 为 `http://192.168.76.10:8000` |
| 38061 | 8000 | 6.002 秒未收到字节，curl 退出 28 |
| 35883 | 443 | 302，Location 为 `https://192.168.76.10:8001` |
| 40609 | 8001 | 6.002 秒未收到字节，curl 退出 28 |

同一轮另从 8000 GET `/webman/modules/nsm-AdminCenter/NSMAdminCenter.js`，HTTP 200，852,509 字节。响应体和样本文件逐字节一致，SHA-256 为 `12f37c677216e6a63eed211b0f44a3624af34bb13d057de857799cf7b1fe9f43`。基础包同路径文件为 853,093 字节、哈希以 `43134dd8` 开头。见 `asset-check.txt`、`asset.headers`、`asset.http-body.raw`。这验证了更新包的前端资源已由原厂服务送出。

该轮另有来宾 `dnsmasq` 的 TCP/UDP 5450 和 `cnssdaemon` 的 127.0.0.1 UDP 8080，均未向宿主转发。首次管理首页请求期间，串口记录了 index.cgi 连接 /dev/log 时的 AppArmor 拒绝，无法仅凭该条日志断定超时原因。后续长时复测保留了原厂的访问控制配置。

## 样本与基础系统

- 测试均在 Tsinghua 的 Linux x86_64 服务器上，通过 `ssh -o BatchMode=yes Tsinghua` 操作。工作目录为 `~/lab_runs/B02-15/`，记录采用服务器时间（UTC+8）。虚拟机中的时间以各次串口为准。
- `sample.fw` 共 9,632,380 字节，SHA-256 为 `61f2939e91d47f744a74a397dfba5f3ff73b42266aadec4fbf5fe041e013d08e`。gzip tar 内有 `DSM-Security.json` 和 23 个 Debian 包。清单写明 `synology_cypress_rt6600ax`、构建号 9366 和 2026-09-11，含第 1、2、3 阶段。可对照[厂商 Update 3 目录](https://archive.synology.com/download/Os/SRM/1.3.2-9366-3)。
- 依清单顺序提取实际存在的包，后阶段同名文件覆盖前阶段。清单中 `smallupdate` 的 s1、s2 独立包没有随样本提供，只找到 s3，未额外补下前两版。没有运行 dpkg 安装脚本。合并得到 103 个普通文件及 2 个符号链接，其中 37 个 ELF 均为 AArch64。文件名中的 `all` 不能说明二进制架构。`smallupd@ter` 和 `configupdate` 是 64 位小端静态程序。CGI、Mesh 和 Wi-Fi 服务等需要动态加载器。每个文件的路径、大小、权限、file、ELF 头、解释器与直接依赖可查 `layout.txt`、`package_order.txt` 和 `overlay.sha256`。
- 为补齐系统，单独从[群晖官方 1.3.2-9366 目录](https://archive.synology.com/download/Os/SRM/1.3.2-9366)取得 `SRM_RT6600ax_9366.pat`。核对 VERSION 里的平台、版本和构建号。下载的基础包共 221,081,600 字节，实测 SHA-256 为 `b33c8dbaab6f15d533c9ae82a36dbd69a83e1f7f5dea18be805f89c55943a703`。来源、外层内容和原厂 ELF 信息见 `base-fetch.log`、`base-contents.txt`、`prepare-base.log`。
- 从 [Ubuntu Ports 清华镜像](https://mirrors.tuna.tsinghua.edu.cn/ubuntu-ports/)取 noble/main ARM64 预编译内核、配套模块、BusyBox 和 libc6。用宿主 Ubuntu 归档密钥环核验 InRelease，再核对索引及各包的 SHA-256。仅解包到本次临时目录，未安装到宿主。见 `kernel.log`、`ubuntu-files.txt`。

## 分阶段验证

1. **原工具。** 通过 `--help` 和源码核对参数，在 `~/IotAgentQemu` 按要求执行 `--rootfs .../_work/rootfs --probe "GET /" --json .../out/boot.json`。工具报告 `aarch64`、`libc=["unknown"]`、`web_daemon=""`、`supported_by_substrate=false` 和 `UnsupportedArch`。退出码 1，未分配 host_port，未启动虚拟机或发送 HTTP。早退代码只打印 JSON。核验 stdout 是有效 JSON 后将 `boot.log` 逐字节复制到 `boot.json`，来源见 `boot.origin`。
2. **纯样本。** 以样本内容制作 newc initramfs，配外部 ARM64 内核、1 GiB RAM、无网卡。指定 `rdinit=/sbin/init`，但样本没有这个文件，也没有可挂载的块设备根分区。见 `console.raw.log` 第 264 行的 `Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)`。QEMU 退出码 0 只表明模拟器已退出。
3. **最小诊断环境。** 在额外的 /lab 中放置静态 BusyBox、诊断 init 和用于列依赖的 Ubuntu 动态加载器。来宾确认缺少 `/init`、`/sbin/init`、`/bin/sh` 和 `/lib/ld-linux-aarch64.so.1`。现有 `synomeshd` 直接执行退出 127；另用加载器的 `--list` 检查时，报告缺少 `libsodium.so.23`、`libjson.so`、`libsynocore.so.5` 等。首次 BusyBox 不接受 netstat 的 -p 参数，原文保留在 `diag-first/`。更正为 `-lntu` 后来宾无 TCP/UDP 监听，宿主 127.0.0.1:43437 转至 80 的 GET 收到 `curl: (56) Recv failure: Connection reset by peer`。见带 `.diag` 的日志。
4. **原厂用户空间。** 把基础包 `hda1.tgz`、`hda1_us.tgz`、`hda1_db.tgz` 的内容转成内存文件系统。由 us 包生成 /etc、/usr/syno/etc、/var 及对应 .defaults 副本。在其上依下载清单顺序叠加样本中 23 个包的 data 内容，保留包内文件属主、组、权限和链接。用 /lab/init 挂载 proc、sysfs、devtmpfs、devpts，配置虚拟网卡，校验样本文件并 exec 原厂 /sbin/init。辅助观察脚本写串口。未加载厂商的板级启动器或刷写固件，未部署可选套件、帮助索引和附加图片包。系统 VERSION 仍显示基础版 `smallfixnumber="0"`，不能据此宣称安装器已完整执行 Update 3。
5. **首轮完整用户空间观察。** `console.native.log` 记录原厂 init、rc、udevd、syslog-ng、D-Bus、synonetd 等。来宾约 88 秒到达运行级别 1。约 100 秒时仍无 Web 监听，HTTP 两个连接被重置，HTTPS 两个连接握手前中断。日志出现 `eMMC device failed.`、`insmod: can't insert '/lib/modules/qdf.ko': invalid module format` 和 `No entropy sources working, exiting rngd`。该轮未设置来宾墙钟。最终一轮补上 virtio-rng、匹配的 Ubuntu 驱动和启动时的宿主时间。

## 复现与输出

在客户端执行以下命令。脚本自动切换到远端实验目录，在单独的 `out/replay-时间-PID/` 下保存新结果。需能下载上述公开依赖。若已有 `_work/`，会保留现有目录并退出。各次 VM 串行运行，宿主端口由 QEMU 动态分配，复跑时会变化。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-15/out/commands.sh'
```

- `commands.sh` 和相邻脚本记录复现流程。启动命令、PID、QMP 端口表和进程回收分别保存在 `raw.log`、`diag.log`、`native.log`、`extended.log`。串口见同名的 `console.*.log`。归档保留诊断命令首次失败的记录，重跑使用修正后的命令。
- `host-ss.*.txt` 只保留本次 QEMU 的宿主监听，不能单独证明来宾端口开放。`netstat.*.txt` 由串口标记之间的原字节提取，按时序保留多次采样。串口可能夹有异步内核日志。`probes.*.txt` 包含 curl 命令、详细输出、响应和退出码，`http.<轮次>.<端口>.raw` 为 curl -i 的标准输出，空文件表示没有收到 HTTP 响应字节。仅请求本机转发端口，不跟随外部跳转。HTTPS 用 -k 接受实验来宾证书，未验证证书信任链。
- `cleanup.txt` 保存样本校验及本实验的 QEMU 进程检查。服务器还有其它独立作业，未对其进程做任何操作。
