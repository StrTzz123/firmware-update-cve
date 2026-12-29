# B16-29 固件启动记录

**结论**　用替代的 ARM 根文件系统和设备树启动了原版应用，首页返回 302，登录页返回 200。板级网络初始化仍失败，应用发出软件重启请求。此结果只能确认 Web 前端可达，原厂系统和升级流程尚未完整验证。

## 输入与范围

2026-12-28 在 Tsinghua 的 manakaao 上完成。下文时间使用 UTC。目录为 ~/lab_runs/B16-29，原始样本 SHA-256 见 sample.sha256。只做启动、GET / 和跳转到的登录页读取，没有执行固件升级或外部网络探测。

sample.fw 是应用更新包。外层 gzip 解压后为 tar，包含 XML 清单 package 和 snrpkgark.ldf。清单给出 product 83、版本 79831123、构建时间 2024-05-31 16:16:47。LDF 偏移 0x30 开始为 gzip，解出含 42 项的平铺 tar。其 firmware 和 web 也各有 48 字节头，后接 gzip。前者展开得到 8,206,696 字节的 ARM ELF，后者得到 559 个归档项，其中 483 个普通文件。upgrade 可以直接按 gzip 解成脚本，仅用于核对文件安装位置。包中缺少基础系统、内核、init 和配套板级文件。

- 主程序为小端 ELF32，ARM EABI5 hard-float，CPU 属性 Cortex-A35、ARMv8，解释器为 /lib/ld-linux-armhf.so.3。layout.txt 保存分层文件清单、file、readelf -h、属性、依赖和模块版本。environment.txt 保存工具、内核哈希、包信息和启动脚本关键行。
- 在 ~/IotAgentQemu 调用指定工具。首次以展开的平铺目录 _work/rootfs 为输入，boot.log 记录 UnsupportedArch。程序只在常规目录识别架构。补齐目录和 ARM 运行库后再传 _work/guest，staged.log 显示 armhf、glibc、NoWebDaemon。两次均在起 VM 前退出，退出码为 1，均无 host_port 和 HTTP 结果。工具提前返回时不会写 --json，因此把 stdout 中的 JSON 逐字复制到同名 .json，原日志保留。
- 用 qemu-system-arm 10.2.1、TCG、virt、CPU max、2 核、512 MiB、服务器已有的 6.1.0-50-armmp 内核和自制 initramfs 启动。未挂接宿主磁盘或目录。来宾的 lo 和 virtio eth0 由 /init 配置，eth0 使用 10.0.2.15/24。网络为 QEMU user,restrict=on，只有宿主 127.0.0.1 临时 TCP 端口转至来宾 80。config_default 有 web_port=80。宿主 ss 结果只证明转发端口存在。
- 运行环境额外使用 Debian armhf 的 BusyBox、glibc、libgcc、OpenSSL 1.0.2 和 strace。包下载至任务目录并解包，未安装到宿主。版本、下载地址和 SHA-256 见 armhf-packages.txt 与 packages.log。旧版 libssl 来自 Debian archive，哈希取自本次 HTTPS 下载。其余 armhf 包和内核包按 bookworm 软件包索引比对。内核包中提取的 vmlinuz 与服务器镜像逐字节一致，取配套 softdog.ko 供后续轮次使用。
- 按 upgrade 中的文件去向组装 /flash、/backup 等目录。原始 rc.start 调用 startapp，再由该脚本解压网页、启动 /tmp/app。缺失的 unzipapp 由仅处理本样本 firmware、web 的读取脚本代替，只剥离 48 字节头。没有改动主程序和这两个启动脚本。串口内 /tmp/app 与单独解包的 /opt/app.reference SHA-256 均为 894b4ac7e5bbc6979ea3cb7a9bcfe74c5555b217cf8260f9c2392faf97950f2e。

## 逐轮观察

各轮独立构建 initramfs，串行开机。下列端口均为服务器回环地址上的临时转发，结束后关闭。每轮目录内 console.log 为原始串口输出，qemu.cmd 和 run.json 给出实际命令、时间、PID、端口和退出状态。curl.stderr 含请求与连接诊断，probes.txt 为 curl -i --raw 标准输出。前六轮均为 curl 56、0 字节 HTTP 数据，连接复位原文为 `curl: (56) Recv failure: Connection reset by peer`。

| 轮次 | 宿主端口 | 观察 |
| --- | ---: | --- |
| baseline | 41367 | 动态加载器缺少 libubox.so、libuci.so、libspiarm.so，首先报 `error while loading shared libraries: libubox.so`。本轮 BusyBox 不支持 netstat -p，保留其错误文本，其余轮改用 -lntu。 |
| compat | 58675 | 为缺少的三个库提供不导出符号的同名占位库。主程序输出 `Create start flag file successfully` 和 `open watchdog fail`，之后快照没有应用进程。 |
| watchdog | 58701 | 加载与内核匹配的 Linux softdog。串口出现 `open watchdog succ.`。程序结束后看门狗触发 `softdog: Initiating system reboot`，QEMU 按 -no-reboot 退出，未到末次快照。 |
| trace | 59501 | soft_noboot=1 让超时只写日志。在来宾跟踪打开文件、设备操作和套接字。设置 24 秒看门狗成功，打开 /proc/version 后出现 SIGSEGV。仅凭调用顺序无法确定根因。 |
| legacy | 42299 | 将来宾 /proc/version 绑定为与模块 vermagic 对应的 4.4.143 格式模拟文本，实际内核仍为 6.1。程序输出 CPU 和平台类型 4，访问 /proc/resistance_flag 和 /dev/spiS0 均返回 ENOENT，随后 SIGSEGV。 |
| board | 56397 | 在 virt 的 PL061 GPIO 上挂接 spi-gpio，/dev/spiS0 指向来宾字符设备 /dev/spidev0.0。没有外接芯片，厂商专用 ioctl 返回 ENOTTY。尝试补充板级 proc 条目时 overlay 挂载报 Invalid argument，未生效。程序进入 STARTUP_GO。探测时尚无 80，末次 netstat 已出现 :::80。 |
| ready | 47791 | 去掉 strace 和未生效的 overlay，保留 SPI 与版本文本。来宾先出现 TCP 60600、UDP 30000，再出现 80。等待 80 后另等 4 秒，GET / 返回 302，响应共 563 字节。末次快照进程和端口仍在。 |
| confirm | 52569 | 重新启用看门狗默认超时处理，验证首页和登录页。首次 GET / 返回 302，本轮第二次 curl 在一次调用里又请求了 / 再请求 /Login.htm，故 confirm/login.raw 中依次有 302 和 200。日志报告网络初始化失败，应用请求软件重启。 |
| network | 59071 | 增加模拟的 /flash/scripts/network.cfg 与 /etc/ifcfg.conf，等待 80 就绪。GET / 与 GET /Login.htm 分两次单独记录。55 秒后再次请求 /，仍返回 302。进入关机流程前 /tmp/app 仍为 PID 202。 |

## 最终一轮的证据

- network/run.json 记录起止时间 13:59:42 至 14:01:19 UTC。宿主 127.0.0.1:59071 转至 10.0.2.15:80。请求头 Host 与指定工具一致，取 192.168.0.1。302 的绝对地址仅用来确定路径，后续请求仍发往同一回环端口。没有访问真实设备或向来宾其他端口发请求。
- 14:00:09，GET / 返回 `HTTP/1.0 302 Redirect`，Location 为 `http://192.168.0.1/Login.htm`。GET /Login.htm 返回 `HTTP/1.0 200 OK`，原始响应含头共 7,460 字节。14:01:04，GET / 再次返回 302。Server 字段为 `Web Server/4.3.0 MatrixSSL/4.3.0-OPEN`。只确认 HTTP，未测试 HTTPS、登录或升级提交。
- console.log 第 473–536 行可见 STARTUP_GO、端口就绪、初始化成功提示和网络失败。第 637 行开始为探测前的 netstat。第 720 行应用报告软件重启，第 770 行复查，第 847 行仍有相同 PID，第 849 行开始记录 socket 归属。最后一行 Power down 来自自制 /init 主动关机。当前观察期内没有发生内核重启，无法据此推断长期稳定性。
- 原始串口输出及按标记原样摘出的 netstat.txt、netstat-last.txt、socket-owners.txt 均见本目录，host-ss.txt 为宿主过滤后的转发套接字。probes.txt、login.raw、recheck.raw 依次为三次 curl 标准输出，curl.stderr、login.stderr、recheck.stderr 保留请求头和诊断信息。均从 network/ 复制，http-summary.txt 提供状态摘要，全轮次索引见 runs.json。
- 末次 /proc/net 与 /proc/202/fd 的 socket inode 对应关系见 ports.tsv。共 76 个监听或绑定项，均关联 app。下表列出本轮地址。其他轮次绑定有差别，例如 ready 轮有 UDP 2030，confirm 轮为 UDP 2031。除 HTTP 外，未对端口协议作主动验证。

| 来宾绑定地址 | TCP | UDP |
| --- | --- | --- |
| 0.0.0.0 | 23、80、7547 | 161、2029、2999 |
| 10.0.2.15 | — | 5060、8000–8063 |
| 127.0.0.1 | 60600 | 5060、30000 |
| :: | — | 161 |
| ::1 | — | 5060 |

## 未闭合的依赖及适用范围

1. 旧模块的版本标识是 4.4.143。6.1 内核拒绝 configdev、spi-rockchip-ag、rk_mux、rk_leds_ag 等模块并报 `invalid module format`。模拟 /proc/version 只改变应用读到的版本文本。SPI 使用 QEMU 虚拟 GPIO 产生的通用 spidev，不提供厂商芯片行为。/dev/configdata 对应驱动缺失，跟踪可见 ENXIO。缺少 /proc/board_version、/proc/port_num、DSP 包、厂商交换芯片和闪存布局。
2. link-check.txt 记录主程序及 libcodecarm 的强引用名称能在现有库中找到。compat-build.txt 证明占位库未导出实现，这项检查无法覆盖动态查找、库初始化或硬件行为。启动脚本中的 `start web ret:0` 只代表资源解包成功，`start app ret:0` 也不能证明后台进程持续可用。
3. 虚拟网卡参数取自测试环境，out/network.cfg 是临时构造的配置，未获得原厂网络文件。最终轮仍有 `ERROR:switch is unknow!!!`、`/userfs/network.cfg parse failed!`、`create mux inet netlink socket fail.` 和 `Init inet fail, will reset device`。脚本所需的交换机接口和专用模块未就绪，实际 HTTP 依靠 /init 预设的 eth0。应用有自身配置格式迁移日志，发生在易失的来宾内存中，不能作为固件升级成功的证据。
4. 若要验证完整升级与重启，需要该型号基础系统、与模块相容的内核及相应板级设备和持久化分区。此次可用于检查启动到登录页的 HTTP 行为。没有验证升级数据写入、回滚、断电恢复或电话功能。

## 复现与清理

在客户端可执行以下命令，仅启动最终 Web 验证轮。去掉 --web 会依次重放全部轮次。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-29/out/commands.sh --web'
```

commands.sh 调用同目录的脚本，使用原样本链接并把复现结果放进 out/replay-随机值/out，结束清理该次 _work。运行依赖现有服务器工具和镜像、软件包下载地址及校验值。重放时端口、时间、进程号及早期探测时机可能变化。使用缓存的软件包做过离线重建比对，来宾文件和设备树均与末轮一致，见 rebuild-check.txt。未再次完整重放九轮。

本次启动均逐一等待前一进程退出，九个 QEMU 进程退出状态均为 0，应用运行结果以日志和 HTTP 为准。cleanup.txt 记录最终进程和样本复核。其他任务的虚拟机不在清理范围内。
