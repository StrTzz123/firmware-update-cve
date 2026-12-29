# B16-23 固件 QEMU 启动记录

**结果为部分启动。** QEMU Malta 上的替代内核成功运行了固件的 Buildroot 用户空间，串口显示 `Welcome to SMBStaX` 和 `vcoreiii login:`。原厂加载器找不到第二阶段固件，直接引导合并后的根文件系统可到登录提示符，但交换机管理程序 `switch_app` 退出，动态 Web 后台未就绪。手动启动原包中的 Hiawatha 后，登录页、首页和升级相关的静态脚本可以通过 HTTP 下载。

本次验证覆盖静态资源传输和文件一致性。没有登录、执行浏览器脚本、上传固件、写闪存或执行升级。没有验证动态管理接口、升级状态返回、升级持久化或重启切换。

## 环境与样本

- 通过 `ssh -o BatchMode=yes Tsinghua` 在远程主机 `manakaao` 操作。工作目录为 `~/lab_runs/B16-23/`。服务器记录时间为 2026-12-28 21:29–21:35（UTC+8），来宾服务日志使用 UTC。
- `sample.fw` 为 12,797,691 字节 ZIP，内有 `1.00.21.mfi`、版本说明和升级说明 PDF。版本说明列出 TRENDnet TEG-30102WS / TPE-30102WS v1.0R，MFI 头为 TPE-30102WS、jaguar2。程序自报 1.00.21，构建于 2021-05-07。
- 样本 SHA-256 为 `34668b843c5dccc90f3f8b4901616583ca648ad034b15d6577945045ef06a598`。运行前后校验一致。
- `binwalk.txt` 为 MFI 扫描结果，`unpack.log` 为解包原始输出。`layout.txt` 包含 ZIP 目录、MFI 头、各层文件及链接、合并目录、主程序的 `file` 和 `readelf -h`、动态库依赖、原始权限、内核与板卡信息。偏移以 MFI 起点为 0。

| 十进制偏移 | 内容 | 处理 |
| ---: | --- | --- |
| 132 | XZ，原厂 4.9.48-mscc 内核 | 解压识别内核版本，未用作 Malta 内核 |
| 1703228 | SquashFS，静态链接的 `/usr/bin/stage2-loader` | 第一轮独立 initramfs |
| 1891848、1935361 | XZ，软件许可证 JSON | 解压确认 |
| 2037325 | SquashFS，Buildroot 2017.02、BusyBox、glibc、Hiawatha | 第二轮根目录基础层 |
| 6989535 | SquashFS，`switch_app`、板级库、服务定义、`mscc_bsp.ko` | 叠加到基础层 |
| 11384652 | SquashFS，`/var/www/webstax` | 合并保留 |
| 11921348 | SquashFS，`/var/www/custom` | 合并保留，手动静态测试的站点目录 |

`switch_app` 和 `hiawatha` 都是小端 ELF32 MIPS32r2、o32，解释器为 `/lib/ld.so.1`。详见 `layout.txt` 第 1862、1901 行起。宿主普通用户解包前两层系统目录时，`unsquashfs` 均报告 `could not create character device` 并返回 2，涉及 `/dev/console`。宿主解包文件权限还受 umask 077 影响。制包脚本按 `unsquashfs -lln` 的原始模式和 UID/GID 写入 newc，并在归档里恢复字符设备 5,1。没有在宿主创建设备节点。归档时间戳置零，响应中 Last-Modified 为 1970 年，不用于判断实机缓存行为。

## 启动经过与失败证据

### 指定探针

在 `~/IotAgentQemu` 中使用 iotverify Python 对合并的 `_work/rootfs` 运行 `emu_boot_probe.py --probe "GET /"`。结果为 `mipsel`、`glibc`、`bus_mode=none`、`supported_by_substrate=true`、`web_daemon=""`、`outcome=NoWebDaemon`，返回码 1。探针的候选服务表未包含 Hiawatha，此分支尚未创建 VM、分配 host_port 或发出 GET，直接返回。工具在此分支未写入 --json，已将校验过的 `boot.log` 原样复制为 `boot.json`，返回码保存在 `boot.exit`。

### 第一轮使用原厂加载器

服务器的 `qemu-system-mipsel` 10.2.1 提供 Malta 和 none 机型，未列出 Jaguar2。两轮均采用 TCG、Malta、24Kf、256 MiB 和 `~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta`。未连接宿主磁盘。第一轮禁用网卡，按原包启动参数中的程序名设置 `rdinit=/usr/bin/stage2-loader`。串口 `console-loader.log` 第 138–149 行中的关键原文如下。

```text
13:31:47 Stage 1 booted
13:31:47 Unable to find active flash image
Failed to open /proc/mtd: No such file or directory
!!!! MSG: No root file system could be found!
13:31:48 No active flash image, trying ramload from 'vcfw_uio'
/sys/class/uio: No such file or directory
[    3.633601] Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000100
```

该环境没有对应的 MTD 分区或 UIO 固件缓冲设备。加载器作为 PID 1 退出，来宾 panic 后触发重启，QEMU 因 `-no-reboot` 结束。`loader.exit` 的 0 表示 QEMU 进程正常结束。

### 第二轮直接启动合并后的根目录

`mkinit.py` 把四层文件、两个 Malta 网卡模块、`init.sh` 和 `observe.sh` 制成内存根文件系统。`/init` 挂载 devtmpfs、加载 mii 和 pcnet32、设置 eth0 后执行固件自带的 `/sbin/init`。只在归档内的 inittab 原有 rcS 后插入一次 `/observe`，保留原有 getty。原始程序没有打补丁。

- `console.log` 第 150–180 行记录了 rcS、网络和模块。第 222–255 行记录进程与监听情况。第 786–787 行显示串口登录提示。串口原文包含内核启动、进程表、HTTP 服务日志和退出记录，单独的 `dmesg.log` 从串口按标记截取。
- 试载固件模块报 `insmod: can't insert '/lib/modules/board/mscc_bsp.ko': invalid module format`，返回 8。第 263–266 行显示它要求原厂 4.9.48-mscc，来宾为 4.19.0-21-4kc-malta。未强制加载。
- rcS 结束后按 `/etc/mscc/service/switch_app.service` 定义的命令和两个环境变量单独启动管理程序。没有执行服务管理器的失败重启策略，保留现场以采集状态。第 284–331 行的关键原文如下。

```text
E basics 13:33:23 123/vtss_appl/util/vtss_os_wrapper_linux.cxx#1463: Mtd open(conf) fails
E conf 13:33:23 123/conf_flash_get_section_info#121: Error: Unable to locate 'conf' section in flash
/sys/class/uio: No such file or directory
E critd 13:33:23 123/critd_delete#483: Error: Critd (0x1219fd0) was not found in the monitor list!
switch_app rc=1
ls: /tmp/switch_app.ready: No such file or directory
ls: /tmp/hiawatha/hiawatha.conf: No such file or directory
```

这些证据把失败定位在板级资源与配置初始化阶段。当前 Malta 环境缺少 Jaguar2 的闪存配置、UIO 设备和匹配的板级驱动。日志不能单独判定哪一条报错直接导致退出。未观察到管理程序生成运行时 Web 配置或开启 HTTP 监听。

## 接口、端口与 HTTP

来宾 `lo` 为 127.0.0.1/8，`eth0` 为实验指定的 192.168.0.1/24。使用受限用户网络 `restrict=on`，只转发服务器回环地址 `127.0.0.1:55549` 到来宾 `192.168.0.1:80`。端口由脚本动态选取，已释放。QEMU 在宿主监听时，来宾内的 HTTP 服务仍可能未启动。

| 观测阶段 | 来宾监听 | HTTP 实测 |
| --- | --- | --- |
| rcS 完成 | Dropbear TCP 22、ntpd UDP 123，均含 IPv4 和 IPv6 | 无 TCP 80，记录监听快照 |
| switch_app 退出后 | 仍为 TCP 22、UDP 123 | GET / 返回 0 字节，`curl: (56) Recv failure: Connection reset by peer` |
| 手动启动 Hiawatha v10.5，使用随包默认配置 | 新增 0.0.0.0:80 | GET / 得到 200，正文 1768 字节，为 Hiawatha 安装成功页 |
| 手动重启 Hiawatha，临时配置指向 custom | 新增 0.0.0.0:80 | 8 个 GET 均为 200，正文与原文件一致 |

临时配置仅在来宾 `/tmp/web-lab` 中将 WebsiteRoot 改为 `/var/www/custom`，StartFile 改为 `login.htm`。未配置替代动态后台。以下是该阶段实际读取的静态资源。

| GET 路径 | 正文字节 |
| --- | ---: |
| `/`、`/login.htm` | 各 2912 |
| `/index.htm` | 2166 |
| `/gc_index.gzip.css` | 26941 |
| `/gj_login.gzip.js` | 105598 |
| `/const_default.js` | 248 |
| `/fw_upgrade_http_view.js` | 4750 |
| `/fw_upgrade_status_view.js` | 3920 |

- `netstat.txt` 保留四次来宾快照。BusyBox 不支持 -p，故保留报错并回退执行 `netstat -lntu`，进程对应关系结合串口的 ps 与启动记录判读。`host-ss.txt` 仅记录本次转发。未转发 SSH 或 NTP，未看到 TCP 443 或 UDP 161。
- `run.json` 记录第二轮实际 QEMU 参数、时间、PID、端口、每条 curl 命令、状态码、长度及正文与源文件的 SHA-256。`complete` 指观测脚本完成。`run-summary.txt` 为简表。
- `probes.txt` 合并命令、curl 诊断和响应。`http/*.trace` 是逐次 curl 标准错误，`http/*.http` 是含响应头的标准输出。首个 `switch-root.http` 为空，连接重置见同名 trace。访问日志见 `console.log` 第 584–593 行。

## 复核与重放

在服务器的 `~/lab_runs/B16-23/` 下，执行 `~/.conda/envs/iotverify/bin/python -B out/verify.py` 可离线复核现有记录。清理前还逐字节比对了原文件和响应。`verification.txt` 记录 22 项检查，清理后依靠保存的哈希和原始响应再次核验通过。

`out/commands.sh` 汇总解包、探针、两次顺序启动、验证与清理步骤，依赖同目录的 `mkinit.py`、`init.sh`、`observe.sh`、`runvm.py` 和 `verify.py`。如需重放，在原服务器运行以下命令。重放会更新同名运行日志，端口和时间会变化，本报告描述首次实测。已有 `_work/` 时脚本会停止。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B16-23 && bash out/commands.sh'
```

两轮顺序执行，第一轮退出后再启动第二轮。第二轮 PID 1126991 在串口返回登录提示后由运行脚本发送 SIGTERM 并回收。`cleanup.txt` 记录了样本复核、`pgrep -a qemu-system` 和端口复查。无本任务 QEMU 留存，其他任务的进程仅记录 PID 与程序名，未做操作。`_work/` 已移除。
