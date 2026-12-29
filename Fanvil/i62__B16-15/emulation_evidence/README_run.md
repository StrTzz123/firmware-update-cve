# B16-15 固件仿真记录

2026-12-28，在 Tsinghua（manakaao，服务器时间 UTC+8）执行。**Linux 启动并进入固件的 BusyBox 控制台，升级页面可用，常规业务未完整启动。** 测试覆盖 Web 页面读取，没有上传、写入闪存或触发重启。下面的端口是当次临时值，关闭虚拟机后不再提供服务。

## 各轮实测

| 顺序和日志前缀 | 服务器 127.0.0.1 端口 → 客机端口 | 客机和 HTTP 结果 |
|---|---|---|
| 1 · boot | 36861 → 80，57753 → 443，52771 → 8080 | 指定工具原样运行。armhf，ReachOK，20.432 秒。GET / 返回 HTTP/1.0 200 OK，含头 273 字节，正文 85 字节。工具自行关闭 VM。 |
| 2 · harness | 52885 → 80，57361 → 443，35181 → 8080 | 同一工具增加记录，ReachOK，15.139 秒。客机 192.168.0.1 只有 0.0.0.0:80 上的 164/httpd。没有 443 或 8080 监听。 |
| 3 · normal | 45151 → 80，33885 → 8080 | 三个分区，原始启动脚本。eth0 为 192.168.1.179，postdetect 为 0。三次采样均未见 TCP 监听。两次 GET / 均报 curl 56。 |
| 4 · post | 56799 → 80，54449 → 8080 | 模拟开机按键后 postdetect 为 1。192.168.1.179 的 183/httpd 两次均监听 0.0.0.0:8080。6 个 GET 均返回 200，80 返回 curl 56。 |
| 5 · nic | 60483 → 80，49631 → 8080 | 常规模式增加 br0 名称并采集退出状态。首次观察到 callManager，随后 I10V 段错误退出，状态码 139。详见下文。 |

工具轮在解出的根文件系统中直接启动 HTTP 服务。可在 `harness-console.log` 第 216–224 行看到进入 /webroot 后执行 /usr/sbin/httpd 和监听结果。该程序是 BusyBox 的符号链接。这解释了工具的 80 端口和升级模式的 8080 端口为何不同。宿主 ss 记录的是 QEMU 开设的转发端口，只有客机 netstat 和实际响应能证明服务已经运行。

## 固件布局与全系统启动

样本共 20,450,332 字节，原始 SHA-256 见 `sample.sha256`。三个 SquashFS 均为小端 4.0、XZ 压缩，分别用 unsquashfs 的字节偏移解出。各次解包的退出与文件数量可结合 `unsquashfs-*.log` 和 `layout.txt` 检查。

| 起始偏移（十进制） | 内容 | 对应组件 |
|---|---|---|
| 372 | ARM uImage，入口 0x20008000，载荷从 436 开始 | XZ 解压得到 Linux 4.9.84 版本串，见 `kernel.txt`。裸内核的 file 识别与 uImage 头不相符，架构依据为 uImage 和用户态 ELF。 |
| 2296860 | /，499 个 inode | /sbin/init、BusyBox、uClibc、/webroot、CGI |
| 9976860 | /customer，80 个 inode | demo.sh、I10V、egs_device_acc、egs_daemon.sh、库及默认数据 |
| 17423388 | /config，281 个 inode | board.ini、4.9.84 内核模块、mmiset 和资源 |

I10V、egs_device_acc、BusyBox 是 32 位小端 ARM EABI5、硬浮点 ABI，动态解释器为 /lib/ld-uClibc.so.0。工具自动识别的 libc 列表完整保留在 `boot.json`。ELF 头、ARM 属性、依赖、所有分区的文件及符号链接、etc.tar.gz 文件名见 `layout.txt`。

QEMU 10.2.1 的 ARM 机型列表未找到该 SigmaStar 板型，见 `arm-machines.txt`。本次没有运行原板 4.9.84 内核。三次手工全系统仿真均使用 QEMU ARM virt、Cortex-A15、TCG、512 MiB 和服务器已有的 Debian 6.1.0-50-armmp 内核。将三个分区放入同一个临时 newc initramfs，预置 /customer、/config 文件和可写的 /userdata 目录，未挂载物理闪存或宿主目录。先装入匹配内核的 virtio 模块并配置网络，再 exec /sbin/init。固件按 /etc/inittab → /etc/init.d/rcS → sigmastar_init.sh → /customer/demo.sh 运行。三次自建 VM 均采用 restrict=on 的用户态网络和回环转发。

## 启动边界和错误

- 常规启动的 `normal-console.log` 第 359–360 行出现 `--------rc init done---------` 和 `fh-linux#`。PID 1 为 init，早期有 `{callManager} ./I10V`，约 23.81 秒和 49.07 秒时已不见该进程。egs_device_acc 和 egs_daemon.sh 仍在。串口的 LLDP 输出与早期采样有交错，原文保留。/proc/net/tcp 内有本地连接及 TIME_WAIT，均不能算作对外监听。
- 闪存与持久化数据缺失。第 201 行起有 `mount: mounting ubi0 on /userdata failed: No such device`、`Can't open /dev/mtd8: No such file or directory` 及 mtdblock16、14 挂载失败。目录预合并后可读到应用和驱动文件，但启动还会报告 CTRL 分区、config.db、用户配置和 egs.db 不可用。
- 驱动不兼容。第 211 行起内核报告模块版本 4.9.84 与当前 6.1.0-50-armmp 不符，多次出现 `invalid module format`。串口也有 GPIO、RFID、NFC、IPC 初始化错误。第 318 行 `brctl: bridge br0: Package not installed`，现有内核启用 CONFIG_BRIDGE=m，所给模块目录中缺 bridge.ko。
- 诊断轮在内存副本中增加两个网卡名称 br0 与 eth0。br0 是改名的 virtio 网卡，不具备网桥功能。另用 shell 等待 I10V 并打印退出码，改动见 `nic.diff`。第 572–573 行依次为 `Segmentation fault (core dumped)` 和 `LAB I10V exit=139`。这证明本轮进程异常退出。仅凭现有记录无法把它归因到某一项硬件或配置错误。
- 升级轮仅将临时副本中 getFirstEvent 的返回值模拟为 lab@108，差异见 `post.diff`。原有 demo.sh 根据末尾按键码选择升级分支，执行 `httpd -h /webroot -p 8080` 和 post。第 356–358 行是按键和初始化完成记录。两次 ps 见 httpd，未观察到持续运行的 post 进程。该模式和常规业务互斥。

在诊断轮的 10.45、23.00、48.23、73.50、108.78 秒共采样五次。首轮和最后一轮能看到不同 PID 的 callManager。守护进程先报 `I10V died`，后续重试计数增至 3（`nic-console.log` 第 1191、1192、1285、1494 行）。没有采到对外监听。虽然启动时给 br0 配置了地址，采样时只看到 lo 有 IPv4。早晚两组 curl 均超时，不能仅凭超时判断应用状态。

## 网页和接口对照

以下路径均只发 GET。两次能打开页面的仿真中，6 组响应正文逐项相同。静态页面的正文还与解包文件逐字节相同。

| 文件编号 | 路径 | 两轮 HTTP 状态 | 正文字节 | 观察 |
|---|---|---|---|---|
| 00 | `/` | 200 | 85 | HTML meta refresh 指向 /html/top.html |
| 01 | `/html/top.html` | 200 | 942 | 框架页引用导航和状态 CGI |
| 02 | `/html/navi_gen.html` | 200 | 578 | 显示升级和重启菜单 |
| 03 | `/cgi-bin/webconfig?page=status` | 200 | 5563 | 返回升级表单，没有独立状态数据 |
| 04 | `/cgi-bin/webconfig?page=upgrade` | 200 | 5563 | 与 03 完整响应相同，页面仍含未替换的版本占位符 |
| 05 | `/html/upgrade.html` | 200 | 5424 | 静态升级页面 |

表单中引用了 `/cgi-bin/ota-upgrade-cgi`。本次未调用该提交接口，未验证固件上传、校验、刷写、重启或升级后状态。适合复查页面加载、导航和表单呈现。常规业务联调和实际刷写仍需要匹配的板级驱动、存储布局及设备数据。

## 文件和复现

- `boot.json`、`boot.log`、`boot.status` 是第一次运行结果。工具退出前自行关闭 VM，额外采集来自另一次运行，见 `harness.json`、`harness.log`、`harness-dmesg.txt` 和 `harness-console.log`。第二次使用 `capture_probe.py` 在内存中记录工具接收的串口流，调用现有客机命令接口并在关闭前运行 curl。
- `console.log` 和 `netstat.txt` 是常规模式对应文件的副本。各轮的 `*-console.log` 为完整采集流。三轮自建 VM 的串口也保留 QEMU 退出信息。对应 `*-netstat.txt`、`*-ifconfig.txt`、`*-ps.txt`、`*-fs.txt` 为分段记录，`*-host-ss.txt` 和 `*-ports.json` 为服务器转发记录。完整 QEMU 命令、开始时间、PID、采样时间和退出状态在 normal.log、post.log、nic.log 中。
- `probes.txt` 按执行顺序保存 19 条 curl 命令和原始输出。每个探测目录下的 NN.http 和 NN.stderr 分别是 stdout 和 stderr，空文件代表对应流无内容。常规模式错误原文为 `curl: (56) Recv failure: Connection reset by peer`，双网卡诊断轮为 curl 28 超时。逐条 URL、状态、字节数和正文哈希见 `http-index.tsv`，交叉核对结果见 `verification.txt`。
- 首次运行按步骤分段执行，合并后的复现入口为 `commands.sh`。它依赖同目录的脚本、服务器现有环境和同一份样本。复跑会刷新同名日志，端口、PID 和时间会变化，本文表格保留本次数据。须确保没有既有 _work 目录，脚本使用 mkdir 防止覆盖它。
- 首轮和复测通过 bwrap 将实验目录之外的宿主文件系统挂成只读，关闭 Python 字节码写入，缓存和临时文件均指向 _work。未修改探测工具及 IotAgentQemu 仓库。自建 VM 逐台运行，采集完毕后由启动它的 Python 进程终止并等待退出。用 `pgrep -a qemu-system` 核对是否还有引用本实验目录的实例。其他任务的进程只记 PID，不作处理。样本校验与清理记录见 `cleanup.txt`。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B16-15 && bash out/commands.sh'
```
