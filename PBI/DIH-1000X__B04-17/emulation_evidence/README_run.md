# B04-17 · 6000V 1.1.1.5-b1 仿真记录

**主验证在清华服务器的 x86-64 QEMU 虚拟机上成功启动了 6000V Web 应用。** 首页和语言入口均重定向到登录页。登录页返回 3,845 字节 HTML，包含登录表单。CSS 返回 263 字节，与样本内文件逐字节相同。主验证从 2026-12-28 16:01:33 到 16:02:18 UTC，约 21.22 秒时拿到第一份监听快照。主验证已关机，端口只在对应运行期间有效。

**还原范围**　样本提供应用升级所需的文件，不含厂商引导程序、内核、完整发行版根目录或原机数据。使用替代 Linux 内核、临时 initramfs 和空白数据库，运行样本中的 Java、Tomcat、6000V、SRS 和 RTSP。没有执行升级脚本、登录、提交配置、刷写、验证升级后持久化或实际推流。页面可达只能验证匿名入口和资源加载。没有验证浏览器脚本的完整交互。

## 关键观测

主验证的唯一宿主转发为 `127.0.0.1:51299 → 10.0.2.15:80/tcp`。curl 在远端 Linux 宿主运行，逐次独立 GET，无自动跳转，不传登录信息。收到的会话标识仅保留在原始响应中。以下字节数仅计响应正文，`vm.json` 中的 bytes 还包括 HTTP 首部。

| GET 路径 | 结果 | 正文 | 原始输出 |
| --- | --- | ---: | --- |
| `/` | 302，Location 指向 `jsp/user/login.jsp` | 0 | `root.http` |
| `/languageChange.do` | 302，同一登录页 | 0 | `welcome.http` |
| `/jsp/user/login.jsp` | 200，已渲染的 HTML，含 `loginForm` | 3,845 | `login.http` |
| `/css/base.css` | 200，text/css | 263 | `css.http` |
| `/` 复测 | 302，距首次响应约 19.5 秒 | 0 | `root-later.http` |

`probes.txt` 按顺序汇总命令和原始输出，各 `*.http` 保留 curl 标准输出字节，`*.stderr` 为相应错误流。`verify.log` 记录长度、页面内容、样式表哈希和监听进程核对结果。厂商 Tomcat 日志目录里没有访问日志，`access.log` 为空。HTTP 结果以 curl 实测为准。

| 来宾 TCP 监听 | 进程和用途 | 依据 |
| --- | --- | --- |
| `0.0.0.0:80` | Java 213，Tomcat HTTP | 监听、配置和 curl |
| `127.0.0.1:8005` | Java 213，Tomcat 本机控制端口 | 监听和 server.xml |
| `127.0.0.1:3306` | mysqld 148，临时 MySQL 5.7 | 监听和初始化日志 |
| `0.0.0.0:1935/9000/65530` | SRS 345，分别为 RTMP、HTTP 服务、HTTP API | 监听和 mserver.conf |
| `[::]:9100/9101` | rtsp 319，EasyDarwin RTSP 和 HTTP | 监听和 EasyDarwin 启动日志 |

`netstat.txt` 与 `netstat-after.txt` 分别摘自探测前后的来宾 `netstat -lntup`，八个监听地址和进程号一致。两个快照均未见 UDP 绑定。`ss-host.txt` 只查询指定的宿主回环端口。其他端口没有转发，也未做协议请求。`processes.txt` 为来宾进程表。

## 样本与启动方式

- 通过 `ssh -o BatchMode=yes Tsinghua` 进入 `~/lab_runs/B04-17/`。所有解包、构建、运行和探测都在远端进行。软件包仅用 `dpkg-deb -x` 解到工作树，不在宿主安装。临时文件和缓存指向工作树，Python 禁用字节码缓存。
- 样本 112,825,303 字节。SHA-256 为 `b1b77d00622db1bd311f6c52835570f19f9ad78cfda39af352cd3083d2db93ed`。7z 从偏移 4,381 识别了首个 XZ 流并报告尾随数据。按包头读取小端版本串长度、版本串及条目数，各条目依次读取 4 字节类型、1 字节标志、4 字节名称长度、名称、8 字节数据长度和数据，14 项恰好覆盖到 EOF。六个 tar.xz 分别为 jdk、tomcat、6000V、sdk、mserver、mserver-rtsp。详见 `7z-list.log`、`binwalk.log` 和 `payload.log`。
- 依照升级脚本的目标路径组装 `_work/rootfs`，在加入外部系统文件前记录 `layout.txt`。其中列出安装树的 3,312 个常规文件、460 个目录和 1 个符号链接，以及容器内容和主要 ELF 的 file、readelf -h、动态依赖。Java、SRS、rtsp、SDK 均为小端 ELF64 x86-64。路径、端口及 welcome-file 配置见 `runtime-config.txt`。
- 首先从 `~/IotAgentQemu` 执行指定命令，完整形式见 `probe.sh`。工具返回码 1，`arch=unknown`、`outcome=UnsupportedArch`，未分配 host_port，未发送 HTTP。其源码在写 JSON 前就返回，故 `boot.json` 是把 `boot.log` 的 JSON 标准输出逐字节复制而来，见 `boot.note`。下文全系统仿真的结果单独保存在 `vm.json`。
- 自建环境采用 QEMU 10.2.1、KVM、2 vCPU、3 GiB RAM、Linux 5.15.0-1004-kvm、virtio-net、只驻留在内存中的 newc/initramfs。内核来自 Ubuntu jammy，BusyBox、Bash、glibc、MySQL 5.7.21 等用户空间来自 bionic。通过清华 Ubuntu 镜像取包，验证 InRelease 签名、Packages.xz 与每个 deb 的 SHA-256。来源和版本见 `packages.log`、`packages-extra.log`、`environment.txt` 和 `build.log`。
- `init` 挂载伪文件系统，`guest.sh` 配置来宾网卡、数据库和服务。使用 QEMU 用户网络 `restrict=on`，来宾仅有直连路由，没有宿主目录挂载。MySQL 只绑定来宾回环，首次初始化后导入样本的 `6000V.sql`，得到 13 张表。生成临时数据库账号口令并在内存中的 JDBC 配置替换账号和密码，仅授权该应用库。没有使用设备原有数据库或口令。
- 以原包 `pbi_app_daemon.sh` 拉起 Tomcat 7.0.107 和 Java 1.7.0_71，JVM 堆设为 96–512 MiB，优先 IPv4。来宾没有完整 systemd，`lab-time` 仅提供基于实际系统时钟及 Asia/Shanghai 时区数据的只读查询，不处理设置时间。补充来宾 eth0 的 sysconfig 配置。应用启动后未发现 SRS 或 rtsp 进程，因而另外启动包内 `mserver start` 和前台 `./rtsp`，见 `console.log` 第 1021 行起。未改动厂商 Java 类、JSP、媒体二进制或样本本体。

## 各轮与故障定位

所有本任务虚拟机依次运行，各自独立创建内存文件系统。在每轮退出后才开始下一轮。

| 证据目录 | 宿主临时端口 | 结果和处理 |
| --- | ---: | --- |
| `attempt-01/` | 49227 | Linux、Java 已运行。来宾目录权限导致 MySQL 无法进入数据目录，ps 缺 libsystemd.so.0，守护脚本重复拉起 Java 造成端口占用。核实本次 PID 1525387 后提前发 SIGTERM，无 HTTP 结果。错误位于该轮 console.log 第 353、371、384 行。补齐库和父目录遍历权限。 |
| `attempt-02/` | 38813 | MySQL、Tomcat、媒体进程已监听，但所有请求均 404。Spring 初始化缺 timedatectl 而失败，另有路由文件目录缺失。见该轮 catalina.log 第 315、405、477 行。补充只读查询和网卡配置。 |
| `attempt-03/` | 46285 | 首页和语言入口 302，CSS 200。正常关机。 |
| `out/` 主验证 | 51299 | 增加独立 JSP 请求、延时复测和进程核对。应用初始化、HTML、CSS、正常关机均通过检查。 |

主验证的串口原文在 `console.log`，第 336 行起进入自建 init，第 398 行起显示建库结果，第 721、987 行确认 Spring 上下文及 Servlet 已初始化，第 1019 行报告 Tomcat 启动用时 6,350 毫秒。第 1118 和 1132 行起为两次监听快照，末尾有 MySQL 关闭和内核 Power down。`catalina.log` 来自最终串口分段，`application.log` 为应用日志末尾至多 80 行。`actual-commands.log` 包含带 UTC 时间的 QEMU、ss、curl、pgrep 命令。`qemu.stderr` 是独立的 QEMU 错误流。

剩余差异包括定时温度采集报 `Cannot run program "sensors"`，所用内核也未启用 HWMON，见 `kernel-options.txt`。未模拟设备传感器或伪造读数。Logback 报 STDOUT appender 未定义，Tomcat 提示 appBase 为空。上述现象未阻止本次页面响应。设备硬件、时间设置、媒体传输和整机升级行为仍未验证。

## 复现与收尾

使用服务器原有 SSH 别名即可从本机发起一次复现。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-17/out/commands.sh'
```

脚本先检查样本哈希，要求工作目录中还没有 `_work/`。每次创建单独的 `out/replay-时间戳-随机后缀/`，在工作树内重做解包、指定工具探测、下载与签名校验、组装、启动、GET 请求和结果自检，自动关机并删除临时文件。需要服务器可使用 KVM、原有 iotverify 环境、QEMU 和清华 Ubuntu 镜像。脚本复现成功配置，不重复早期的失败配置。主记录中的命令和各轮原始日志不随复现覆盖。复现可能分配不同端口，见相应 `vm.json`。不要在宿主直接执行 `guest.sh`、`init` 或样本的升级和守护脚本。

从清空的工作目录实际执行了一次上述脚本。复现结果保存在 `replay-20261228T160331Z-rZOR/`，宿主转发端口为 32829。两次完整验证均通过 22 项检查，包含 13 张表、Spring 初始化、两次端口快照、登录页表单、CSS 内容和关机。见 `replay.log` 和两份 `verify.log`。

最终于服务器时间 2026-12-29 00:05:23 +08:00 核对。样本 SHA-256 未变，`_work/` 已删除，五次虚拟机运行区间互不重叠，`pgrep -a qemu-system` 无输出。详见 `cleanup.txt` 和 `qemu.after.txt`。运行前及中间快照中有不属于本任务的 QEMU 进程，均未干预。原始日志含临时 HTTP 响应头，按本地测试资料保存。
