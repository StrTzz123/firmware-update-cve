# B02-23 固件 QEMU 启动记录

2026-12-28，清华服务器 `manakaao`，工作目录 `~/lab_runs/B02-23/`。时间依据为 SSH 主机时钟（UTC+8）。下列文件名均相对于 `out/`。

## 结论与适用范围

**ARM 全系统仿真已启动到固件自己的 Web 登录页。** 样本 BusyBox 作为 PID 1，原版 `rcS` 执行后，通过补充的 `/usr/run` 启动原版 `ix3000`。应用报告版本 `v3.1.0.0.3.18`，并自行启动 `miniupnpd` 和 `device_service`。主页面返回 302，登录页返回 200。所有 HTTP 响应来自客体内的样本程序。没有替代 Web 服务器。

**原厂整机启动未得到验证。** 使用了 Debian ARM 通用内核和额外运行库，配置保存在内存里。Hi3518 音视频、闪存、RTC 和板级驱动没有完整仿真。仅发出只读 GET，未提交凭据、登录、上传固件或执行升级。当前结果能验证登录页的 HTTP 可达性，不能证明浏览器交互、升级写入或重启持久化正常。

## 运行与响应

主记录为无后缀的文件。QEMU 10.2.1，`virt`，`cortex-a15`，1 vCPU，256 MiB，TCG。主机进程 PID 2704127 在启动后约 34.24 秒进入探测阶段，约 60.39 秒退出，退出码 0。内核串口末行是 `reboot: Power down`。未接入宿主磁盘。用户态网络启用 `restrict=on`，只在清华服务器的 `127.0.0.1` 监听转发。下表为当次映射，退出后已失效。

| 客体端口 | 回环端口 | 进程 | HTTP 实测与证据 |
|---|---:|---|---|
| 192.168.0.99 TCP 80 | 36253 | ix3000，PID 108 | `GET /` 返回 `HTTP/1.0 302 Redirect`，Location 为 `http://192.168.0.99/login.asp`。见 `http-80.raw` |
| 同上 | 36253 | IPCamera-Webs | 仍经回环转发请求 `GET /login.asp`，返回 `HTTP/1.0 200 OK`，标题为 `WEB SERVICE`。含响应头共 14,760 字节，见 `login.raw` |
| TCP 2000 | 45445 | /onvif/device_service，PID 347 | `GET /` 返回 `HTTP/1.1 405 Method Not Allowed`，Server 为 `gSOAP/2.8`。未调用 SOAP 操作。见 `http-2000.raw` |
| TCP 5555 | 48285 | miniupnpd，PID 242 | `GET /` 返回 `HTTP/1.1 404 Not Found`，Server 含 `MiniUPnPd/1.8`。见 `http-5555.raw` |
| TCP6 5000、7654 | 未转发 | ix3000 和 device_service 持有相同 socket inode | 仅确认监听，未判定应用协议 |

`netstat.txt` 保留客体在探测前后输出的 netstat、/proc/net 表和进程文件描述符。用 `ports.py` 按 inode 对应到 `ports.tsv`，同一 inode 可有多个持有者。两次快照均显示上述 5 个 TCP 监听。UDP 绑定包括 1900（miniupnpd）、3702（ix3000，应用另有 ONVIF discovery 日志）、5000、8815、8900–8903、28430、59123、59125，以及 192.168.0.99 上的 43290 和 53521。端口会随运行变化。未做 UDP 功能测试。

`host-ss.txt` 记录宿主转发与 QEMU PID。`probes.txt` 汇总 curl 请求、响应、退出码。`curl-*.log` 是原始 stderr，`*.raw` 是 curl -i 的原始 stdout。探测使用 `--noproxy '*'`，不自动跟随客体绝对地址，登录页仍走同一个回环端口。`run_summary.json` 汇总最终结果，`boot.json` 只代表最初的自动工具。

## 样本与文件布局

- `sample.fw` 共 7,190,714 字节，SHA-256 为 `9d16e71bf42f5dcc29e6cf88e2b2d1d0eace773a50acc4ed66b762adaf0ac715`。原件只读。解包清单、内核识别、ELF 文件头、动态解释器、所需共享库和原始 rcS 见 `layout.txt`。
- ZIP 内含 `B102S_3.1.0.0.3.18_lite_part1.udx` 和 `part2.udx`。7z 解 ZIP，binwalk 定位内容，`unpack.py` 按各包 64 字节头、256 字节条目、连续偏移和 64 字节尾校验提取 8 + 12 项。首次解析未计尾部，断言失败见 `unpack-initial.log`，修正后两包长度完整匹配。解包器没有推断原始属主，按 ELF/脚本类型赋予执行权限。
- `/usr/ix3000.tar`、`/usr/device_service.tgz` 和 `/web/en.tar` 均为 gzip 压缩的 tar。前两项暂展开到 `/myapp` 供检查，Web 资源展开到 `/web/en`。暂存目录共 326 个普通文件，含 304 个 Web 文件。可见 `login.asp` 和 `sysupgrade.asp`，后者仅为静态清单中的文件。
- `ix3000`、`device_service`、BusyBox 等为 32 位小端 ARM EABI5，CPU 属性 v5TE，解释器为 `/lib/ld-uClibc.so.0`。主要文件哈希见 `firmware-files.sha256`。
- 两个 UDX 是升级文件集合。缺少基础根文件系统中的动态加载器、共享库、/bin/sh 链接、/etc/fstab、/usr/run、/komod/load3518 等。原厂 uImage 头和载荷 CRC32 均通过，载荷为 Linux 3.0.8 ARM zImage。解压内核中识别到的内嵌 cpio 仅有 dev、dev/console、root 和尾标记，不能补齐这些文件。

## 各轮启动与失败原因

1. 在 `~/IotAgentQemu` 下按指定命令先运行 `emu_boot_probe.py`。识别为 `armel`，`supported_by_substrate=true`，`web_daemon=""`，`outcome=NoWebDaemon`，退出码 1，没有 host_port 或响应。工具在启动虚拟机和写 JSON 之前返回。保留 `boot.log`、`boot.exit`，将已验证的 stdout 原样复制到 `boot.json`。后续观察确认 HTTP 由 ix3000 内置提供。
2. 原厂内核尝试使用 `vexpress-a15`。首次出现 `qemu-system-arm: no default audio driver available`。加 `-audio none` 重试，16 秒超时，返回 124，串口为 0 字节。QEMU 机型列表没有 Hi3518，板级差异可能导致早期停顿或串口不可见，日志无法进一步定位。见 `qemu.vendor.log`、`qemu.hisi.log` 和对应空串口文件。
3. 用 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 加载仅补 BusyBox init 链接的样本目录。`console.native.log` 第 187、192 行记录 `Failed to execute /init (error -2)` 与 `No working init found`。文件本体存在，缺少 ELF 解释器。即使该次 QEMU 进程返回 0，客体仍已 panic。
4. `first` 轮在 initramfs 中加入运行库和静态辅助程序。原版 shell 能运行，rcS 报 `/usr/run: not found`、`./load3518: not found`、`mounting /dev/mtdblock2 on /config failed: No such device`。分别启动原程序后又有 `SS_PUB_GetRTCFd err` 和 `remount /config err ret = -1, error(22)`。80 连接重置，手动启动的 5555 返回 404。辅助 BusyBox 的 netstat 不支持 -p，原始报错保留在 `console.first.log`，后续改用 -lntue 与 inode 对照。
5. `compat` 轮改由原版 BusyBox 作为 init。提供内存配置目录和 RTC 路径后，应用加载默认参数，启动 Web 并把 eth0 从 192.168.0.1 改为 192.168.0.99。原映射仍指向旧地址，curl 超时，退出码 28。重复启动配套服务还出现 `Address already in use`。见 `console.compat.log`、`probes.compat.txt`。前两轮零字节响应文件意为 curl 未收到响应。
6. 最终轮把转发指向 192.168.0.99，补充 /usr/run 只启动 ix3000，由它管理配套进程。客体 PID 1、rcS、启动应用、监听快照和关机依次见 `console.log` 第 199、211、224、263、444 行。应用 stdout 和 stderr 经单独的 virtio 串口原样保存到 `application.log`，其中第 4688 行为 `webs: Listening for HTTP requests at address 192.168.0.99`。

## 补充环境及局限

| 组件 | 本次处理 |
|---|---|
| 内核、设备 | 服务器现有 Linux 6.1.0-50-armmp 和配套 virtio_mmio、failover、net_failover、virtio_net、virtio_console 模块。未加载 Hi3518 的 3.0.8 模块到 6.1 内核 |
| 动态链接环境 | 从 OpenWrt 15.05.1 kirkwood 的公开 ARM 软件包取 uClibc 0.9.33.2、libgcc、libpthread、librt、libopenssl 1.0.2g 与 zlib。额外使用 Debian armel 静态 BusyBox 1.35.0 做挂载、网络、记录等辅助工作。仅在临时客体文件系统中使用，未安装到服务器系统 |
| 初始化 | 样本 BusyBox 1.23.1 通过 /init 和 /bin/sh 链接使用。补充的 /etc/inittab 先运行 /lab/boot（`guest-final.sh`），再调用未修改的 /etc/init.d/rcS。原包缺少的 /usr/run 由 `guest-run.sh` 提供，把 /myapp 的 tmpfs 调至 16 MiB，解开两个应用包，执行 /myapp/ix3000。没有修改原程序 |
| 配置与时间 | 用 16 MiB tmpfs 替代缺失的 /config 存储。应用报告 `SS_FLASH_Init(read config err)` 后使用默认参数。将两个专用 RTC 路径指向客体 PL031 的 /dev/rtc0。应用读取时间异常，主记录 HTTP Date 跳至 2015 年。顺序和耗时以串口启动秒数、宿主单调时钟为准 |
| 尚未满足的条件 | /dev/mtdblock2、load3518、udevtrigger、/usr/wpa_supplicant.tar、/usr/openssl.tar 等仍缺失。可见 `HI_MPI_VO_SetPubAttr failed` 和 `HI_MPI_AENC_CreateChn chn 0 err` 等硬件错误。miniupnpd 报加入多播组失败，单播 HTTP 返回不能证明发现功能正常 |

`runtime.log` 列出 URL、软件包校验与解出的库，`packages.sha256` 固定了此次下载的 7 个包的散列。首次单独下载时临时脚本的工作目录变量未导出，报错见 `download.log`，包实际写到本任务根目录，随后移入 `_work/pkgs`，复跑脚本已修正。运行库仅用于兼容性实验。客体内的配置及变更随关机丢弃。

## 复跑与核验

从有 SSH 配置的机器执行以下命令，固件解包、仿真和探测都在远端运行。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B02-23 && bash out/commands.sh --final-only'
```

`--final-only` 会从样本重新解包、先运行指定探测器，再启动成功配置。省略此选项会按顺序重放各次 QEMU 尝试，包括失败的诊断轮。每次都需要服务器现有的 iotverify 环境、IotAgentQemu、上述内核及公共软件包的 HTTPS 下载。脚本在新建的 `out/replay-*/` 中写入日志，动态分配回环端口，自行探测并关机。启动参数以对应的 `qemu*.log` 为准。若已有 `_work`，脚本会停止以保留现场。

首次成功后删除临时目录，再执行上述 `--final-only` 命令复核，记录在 `replay-855t5fLB/`。两次均得到 302、200、405 和 404。两份 `login.raw` 去除响应头后的正文均为 14,582 字节，SHA-256 同为 `965423f9b9438ae7aa18cb73ae92ed967d0cd58056e32110e23c79ce7e6778c9`。HTTP 日期、临时端口和进程号可变化。

`cleanup.log` 与 `replay-855t5fLB/cleanup.log` 记录两轮清理。各虚拟机在前一台退出后才启动，最后均确认 `_work/` 不存在，原始样本 SHA-256 未变。`pgrep -a qemu-system` 结果按本任务绝对路径筛选，B02-23 匹配数为 0。服务器上其他任务的 QEMU 未操作。`checks.log` 保存结果交叉检查，`SHA256SUMS` 用于核对本次输出。
