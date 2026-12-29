# B11-22 固件 QEMU 启动记录

2026-12-28 在 Tsinghua 服务器 manakaao 的 `~/lab_runs/B11-22/` 完成。时间采用 UTC，串口中方括号内为内核启动后的秒数。

**部分启动成功。** QEMU 全系统模式下用 Malta 4.19 内核运行固件原有的 BusyBox init、启动脚本、Web 服务器及 CGI。手动启动固件的 `/bin/boa -c /etc` 后，首页和动态登录页都返回 HTTP 200。原装内核启动、交换芯片驱动、持久化分区和整机初始化仍有缺口。仅做未登录页面的 GET 请求，未提交表单、上传、刷写或验证升级流程。

## 快速复现

从 SSH 客户端执行下列命令。每次在 `out/replay-*/` 留存新的结果，脚本会关闭本轮虚拟机并清理本轮新建的 `_work/`。端口由系统临时分配，历史端口已关闭。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-22/out/commands.sh web'
```

将 `web` 换为 `all` 可按顺序重跑指定工具、原启动脚本基线、两种 Boa 启动参数、两种原装内核加载方式及带日志的复测。各次只运行一个本任务的虚拟机。依赖服务器已有的 `iotverify` 环境、Go、C 编译器、liblzma、zlib、QEMU 和 `~/datasets/kernels/mipseb/`。工具版本见 `versions.txt`。脚本拒绝覆盖已有的工作目录。复现脚本的入口是 `commands.sh`，各轮实际 QEMU 与 curl 参数保存在对应的 `*.cmd`。

## 关键证据

顶层 `console.log`、`netstat.txt`、`host-ss.txt`、`qemu.cmd`、`vm.json`、`probes.txt`、`entry.txt` 和对应 curl 标准错误均复制自 `boa2/`。这一轮原有的 `/etc/rc` 未改。仅增加网卡驱动加载和观测脚本，后者在系统启动后运行 Boa。串口第 147 行起记录原 init，第 250 行是 Hydra 启动信息，第 299 行起是客机监听与套接字信息。虚拟机标记 `RC READY` 表示观测完成，服务可用性另由 HTTP 验证。

| 客机地址或端口 | 观测结果 | 证据 |
| --- | --- | --- |
| eth0 192.168.1.254/24 | PCnet，原 rc 设置地址，lo 为 127.0.0.1 | `console.log` 中的 ifconfig |
| TCP 80 | `/bin/boa -c /etc`，Hydra/0.1.8，PID 199 | 客机 socket 7300，宿主回环 127.0.0.1:50333 转发到客机 80，IPv4 实测成功 |
| TCP 22、23 | inetd PID 175 在 `::` 监听，配置对应 SSH 和 Telnet | socket 7202、7203 与 `inetd.conf.txt`，未转发或连接 |
| UDP 62630 | swctrl PID 179 绑定到 0.0.0.0 | socket 7204，未转发或发送数据 |

客机中还能看到 PID 1 的 init、polld 和串口 shell。未见 TCP 443 或 8080 监听。宿主的 `ss` 仅检查本次回环转发端口。客机端口通过 `netstat -lntu`、`/proc/net/{tcp,tcp6,udp,udp6}` 和各进程套接字号交叉核对。QEMU 用户网络启用 `restrict=on`。

| GET 路径 | 实测 | 原始输出 |
| --- | --- | --- |
| `/` | HTTP/1.1 200 OK，含头 447 字节，正文 218 字节，Managed Switch 页通过 JavaScript 进入登录页 | `probes.txt` |
| `/cgi-bin/dispatcher.cgi?cmd=0` | HTTP/1.1 200 OK，含头 1522 字节，返回 Login 表单 | `entry.txt` |
| `/login-box.css` | 复测 200，正文 3283 字节，与固件文件一致 | `check/style.txt` |
| `/login-btn.png` | 复测 200，正文 4183 字节，与固件文件一致 | `check/button.txt`，含二进制 |
| `/` | 复测间隔 12 秒后再取，仍为 200 | `check/repeat.txt` |

使用 `curl -q --noproxy '*' --http1.1 --raw --include`，Host 设为客机地址，关闭连接，标准输出按字节落盘。每个探测的 `.stderr` 包含请求头及连接日志。`check/vm.json` 保存正文比较结果和摘要。未提供替代 Web 服务或合成响应。

## 解包和架构

1. `sample.fw` 为 ZIP，内含 `IGS-4215-16T2S_v1.305b241008.bix`。BIX 镜像名 3.0.5.48161，64 字节头，数据 CRC32 为 58b30371，已验证。解压偏移 0x40 处的 gzip 得 8253865 字节内核映像，偏移 0x285000 处的内层 gzip 解出 6206464 字节的 newc CPIO。文件校验信息见 `sample.sha256`、`inputs.sha256`。
2. `layout.txt` 包含原始 CPIO 文件列表、两个嵌套文件树、主程序 file、readelf -h、动态依赖与启动脚本。固件自报 Realtek/RTL8380，Linux 2.6.19。BusyBox、initd、Boa 和 CGI 均为 ELF32 大端 MIPS32 o32，动态加载器为 `/lib/ld-uClibc.so.0`。宿主普通用户初次解包无法 mknod，报错见 `cpio.log`。复现时在宿主跳过设备节点，客机仍使用包含原节点的原始 CPIO。
3. `sqfs.img` 和 `modsqfs.img` 为大端 qshs 3.1。直接识别失败，工作副本替换为 sqsh 标记后可识别。LZMA 单一解码尝试在 swctrl 处失败，见 `qshs_initial.log`。最终仅给宿主 unsquashfs 进程加载 `qshs_lzma.c` 编译的块解码器，分别支持 LZMA-alone 与 zlib。解得应用 289 个普通文件、2 个链接、8 个目录，模块 21 个文件、33 个目录。完整计数见 `unpack_sq.log`。展开目录追加到初始 CPIO 之后，客机直接解析原绝对符号链接，未修改固件程序。
4. 替代内核为 `vmlinux-4.19.0-21-4kc-malta`，QEMU 使用大端 MIPS 24Kf、单 CPU、256 MiB RAM。附加 `/lab/first.sh` 通过静态 Go 小工具加载匹配该内核的 mii 和 pcnet32，再执行原 `/init`。小工具还承担定时和读取套接字归属。原 init 由 inittab 执行 `/etc/rc`，其后在 ttyS0 上启动 shell。未使用宿主挂载点或物理设备。

## 失败记录与边界

| 阶段 | 运行结果 | 日志位置 |
| --- | --- | --- |
| 指定 `emu_boot_probe.py` | 退出码 1，未产生工具 JSON，未执行 GET。出现三次 `sleep: not found`，随后 `Kernel panic -`，日志截于此处，无法单凭它断定 panic 原因 | `boot.log`、`boot.exit`、`probe-help.txt`、`harness-qemu.cmd` |
| 原 rc 基线 | 端口 22、23 和 UDP 62630 存在，未见 80。回环 44001 的 GET 返回 curl 56，`Connection reset by peer` | `rc/` |
| 尝试 `boa -c /etc -d` | 固件版本提示 `option requires an argument -- d`，未监听 80，回环 36085 的 curl 56 | `boa/` |
| 去掉 `-d` | 原 Boa 读取配置后派生服务进程，回环 50333 返回首页与登录页 | `boa2/` |
| 原装内核 ELF 封装 | 根据 BIX 加载地址 0x80000000 和入口 0x8026b000 封装未修改的原内核。Malta 的 prom 区间 0x2000–0x3040 与内核物理地址区间重叠，QEMU 退出 1 | `native/qemu.stderr`、`native/elf-wrapper.txt` |
| 原装内核直接加载 | 不用 Malta 的内核加载器，按物理地址 0 和原入口启动。约 14 秒内 QEMU 两次显示 running，三个串口均为 0 字节，未能确认到达用户态。监控器主动退出 | `raw/monitor.log`、`raw/run.log` |
| 诊断复测 | 仅在 rc 副本增加三行 echo。initd 前后标记间出现 `SIGSEGV`，旧 shell 打印 `initd exit=4294967295`，后续仍启动 swctrl。另一次 SIGSEGV 未归因。手动启动 Boa 后回环 55831 的五个 GET 全部成功 | `check/rc.diff`、`check/console.log`、`check/vm.json` |

`boot.json` 是 `summarize.py` 根据失败日志补记的诊断，已标明来源。工具未返回 outcome、host_port 或 readiness，故保留 null。工具命令中的转发规则只表示已配置，不能证明服务成功。成功轮次的实际端口和响应见 `vm.json`。调用工具时以 `IOT_QEMU_MIPSEB` 指向本目录包装脚本，记录实参并限制客机外联。

板级限制在 `console.log` 的 148–198 行有原始记录。原 loop 挂载失败，已展开的应用目录仍可用。`/dev/mtdblock3` 与 `/dev/mtdblock4` 挂载返回 `No such device`。交换机模块如 rtcore、rtk、rtdrv 要求 2.6.19 MIPS32_R1，替代内核为 4.19 MIPS32_R2，内核拒绝加载。这台服务器的 qemu-system-mips 仅列出 malta 与 none 机型，没有 RTL8380。板级设备缺失和模块不匹配是完整初始化的障碍，尚无证据将 initd 的异常唯一归因于具体设备。Web 页面可用不能证明交换功能、持久化、登录后操作或升级可用。

## 复现与清理

清除首次工作树后实际执行了 `bash out/commands.sh web`。`replay-sg4aJsPd/` 记录从 ZIP 重建到回环 48347 重测的完整结果，两个 GET 均为 200，首页正文与解包文件逐字节一致。各阶段曾按表中顺序分别执行，整合脚本的 `all` 模式未再从头重跑。启动失败时 curl 的标准输出可能为空，错误保存在同名 `.stderr`。QEMU 标准错误里的 signal 15 对应采集结束后主动停机。

`cleanup.txt` 保存最终校验。已用 `pgrep -a qemu-system` 按工作目录核对，任务无残留进程。服务器上其他任务的 QEMU 未作操作。`qemu.before` 和 `qemu.after` 仅记服务器上的 PID 与可执行文件名。样本 SHA-256 前后一致，工作目录已删除。
