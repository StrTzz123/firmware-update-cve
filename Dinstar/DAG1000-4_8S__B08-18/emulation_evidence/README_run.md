# B08-18 远程 QEMU 启动记录

**启动到固件 Web 服务。** 在 Tsinghua 上使用替代 ARM 内核和补建的 initramfs，样本自带的 `rc.start`、`startapp` 和 `/tmp/app` 已执行。串口见 `STARTUP_GO` 和 `webs: Listening for HTTPS requests at port 443.`。从宿主机经本地转发发出的 HTTPS `GET /` 返回 `HTTP/1.0 302 Redirect`，响应头为 `Location: /Login.htm`。未跟随跳转，未登录，也没有提交升级请求。

**仍有硬件缺口。** 这是从应用升级包重建的运行环境。原厂内核、基础系统、板级驱动、MTD 布局和 DSP 未完整复现。串口保留了 `invalid module format`、`/userfs/network.cfg parse failed!`、`open /dev/spiS0 failed!`、`Dev init failed!!!`、DSP 缺件及 `si_drv.c` 等断言。启动脚本缺少部分 DMS 版本输入，`Current DMS:...` 和 `unknown operand` 也有记录。观察到配置数据的版本迁移，不能据此认定整机升级、回滚或硬件功能可用。

## 末轮网络实测

| 请求来源和目标 | 观察结果 | 证据 |
| --- | --- | --- |
| Tsinghua 上的 127.0.0.1:55105 → 192.168.0.1:443 | HTTPS GET /，curl 退出 0，724 字节，302 至 /Login.htm | `https.raw`、`https-probes.txt` |
| Tsinghua 上的 127.0.0.1:49147 → 192.168.0.1:80 | HTTP GET /，curl 退出 56，连接被重置，0 响应字节。来宾 80 仅绑定回环 | `probes.txt`、`http.raw` |
| 客户机内 127.0.0.1:80 | HTTP GET /，BusyBox nc 退出 0，699 字节，302 至 /Frame.htm | `loopback-http.raw`，从串口 Base64 段解出并核对客户机 SHA-256 |

HTTPS 使用 curl 的 `--insecure` 选项，仅检查隔离实例的 HTTP 响应，未验证设备证书的可信性。所有请求都使用 `Host: 192.168.0.1` 和 `Connection: close`。两条 Location 仅代表重定向结果，未请求目标页面。原始响应保留完整头和正文。第 6 轮实际运行目录是 `replay.ev3bSPwR/`，其关键日志和原始响应已逐字节复制到当前目录。首轮自动工具结果单独保留。

| 客户机本地绑定 | TCP | UDP |
| --- | --- | --- |
| 通配地址 | [::] 上的 443、55583、55584 | 0.0.0.0 上的 2999 |
| 回环地址 | 127.0.0.1 上的 23、60600，以及 IPv4 映射地址 [::ffff:127.0.0.1] 上的 80 | 127.0.0.1 上的 30000 |

只测试 Web 根路径。其他端口仅来自客体的 netstat 快照，未推断协议或对其发起连接。宿主 `ss-host.txt` 中的端口归 QEMU 进程持有。客户机末次快照在启动约 65 秒时采集，`/tmp/app` 仍以 PID 361 存活，不能据此判断长期稳定性。

## 分轮记录

每轮的串口、控制器日志、来宾 init 和 curl 输出分别保存在表中目录。所有端口都只在对应轮次有效。第 1 到 5 轮仅转发 HTTP 80，第 6 轮增加 HTTPS 443。

| 目录 | 宿主回环端口 | 启动结果和证据 |
| --- | --- | --- |
| `01-baseline/` | 56481 | 原脚本输出 `start web ret:0` 和 `start app ret:0`，PID 241 短暂出现，随后 `open watchdog fail`。本轮 BusyBox 不支持 netstat 的 -p 参数，原始报错已保留，不能用这轮的 netstat 判断监听。 |
| `02-softdog/` | 59549 | 加入 softdog，改用 `netstat -lntu`。看门狗打开成功，跟踪显示主程序打开 `/proc/version` 后因 SIGSEGV 结束。 |
| `03-version/` | 34523 | 仅在客户机中用与包内模块和编译器匹配的示例文本模拟旧版 `/proc/version`，真实内核仍为 6.1。应用继续打开 `/proc/mtd`，读取 `/proc/resistance_flag` 报 ENOENT 后因 SIGSEGV 结束。此轮由看门狗触发重启，QEMU 以 -no-reboot 退出，未到最后一次快照。 |
| `04-board/` | 54843 | 补板级文本，softdog 设 soft_noboot=1，继续记录文件打开等启动信息。应用进入 STARTUP_GO，末次快照出现 UDP 127.0.0.1:30000。HTTP 请求发出时应用仍在初始化。 |
| `05-listeners/` | 56157 | 去掉 strace 后等待监听，出现原厂 `webs: Listening for HTTPS requests at port 443.`。80 只绑定回环。转发到网卡 80 的 curl 仍返回 56。 |
| `./` | 49147、55105 | 删除临时目录后按 `commands.sh` 从样本重新生成环境，分别测网卡 80、443 和客户机本地 80。具体结果见上文。 |

第 4 轮起将原始 procfs 保留在客体 `/run/linux-proc`，`/proc` 以临时目录连接回真实条目并补入少量文本。进程目录在快照前刷新，网络表直接取自运行中的内核。使用 `resistance_flag=0`、`with_dtu=0`、`second_flash_type=spinor`，并根据 `network.sh` 的 32/24 口分支选择 `board_version=6`、`port_num=32` 作为试验值。无法从这个更新包确定实机的具体板号。旧版版本字符串、板型和端口数都只用于兼容性试跑。真实模块的 4.4.143 vermagic 与 6.1.0-50-armmp 不匹配，未强载。

## 样本与目录

- 服务器为 Tsinghua，全部运行文件位于 `~/lab_runs/B08-18/`。时间按服务器时区 UTC+8 记录。串口中 `rc.start` 自行设置日期到 2025-01-01，判断先后请以 guest uptime 和宿主 `vm.log` 为准。
- `sample.fw` 共 5,454,029 字节，原始 SHA-256 见 `sample.sha256`。外层是 gzip 压缩的 tar，内含 XML 清单 `package` 和 `dagpkgark.ldf`。清单中的产品 ID 为 83，包版本为 `02831314`，最低 DMS 为 `22.26.23.21`。
- `dagpkgark.ldf` 在偏移 0x30 处是 gzip 数据，解开后得到含 72 个普通文件的 tar。`firmware` 和 `web` 也分别从 0x30 起解压，得到 8,852,756 字节的 ARM 主程序和含 492 个文件的 Web 资源包。`layout.txt` 包含各层列表、file、readelf、模块版本、路径映射及摘要。前段的非 ELF 报错对应外包装和脚本，解开后的主程序信息从 `app: ELF` 所在行开始。
- 主程序为 ELF32 小端 ARM EABI5 硬浮点，入口 `0xfa179`，属性标记 Cortex-A35 / ARMv8，解释器为 `/lib/ld-linux-armhf.so.3`。它的 SHA-256 为 `c7d1576ca58834677fbbfb2d211f1175a4dcc52b9e1a4261a405c12aeeb33b62`，与客体中重新解压得到的 `/tmp/app` 一致。
- 样本仅含应用更新内容，缺少原厂基础 rootfs、启动内核、动态加载器和完整硬件环境。按 `rc.start`、`startapp` 和安装脚本涉及的路径布置 `_work/rootfs`。保留包内文件并复制运行所需文件，使用原脚本的副本 `/flash/rc.start` 和 `/flash/apps/startapp.sh`，未修改其内容。只在 RAM 中运行启动流程，未执行升级安装或写入真实闪存。

## 首次探测

按要求从 `~/IotAgentQemu` 调用提供的脚本，原始命令如下。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-18/emu_boot_probe.py \
    --rootfs "$HOME/lab_runs/B08-18/_work/rootfs" --probe "GET /" \
    --json ~/lab_runs/B08-18/out/boot.json > ~/lab_runs/B08-18/out/boot.log 2>&1
```

`boot.exit` 为 1，`arch=armhf`，`supported_by_substrate=true`，`web_daemon=""`，`outcome=NoWebDaemon`。脚本未识别独立 Web 服务，未建 VM，无 host_port 或响应。该提前返回分支只打印 JSON，未写入 --json 指定的文件。校验 stdout 是有效 JSON 后逐字节复制 `boot.log` 为 `boot.json`，没有将后续试验混入其中。

## 补充的仿真环境

- 使用服务器上的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 及配套 virtio 模块，QEMU 10.2.1 全系统 ARM virt，TCG、CPU max、2 核、768 MiB、内存 initramfs、串口 ttyAMA0。每次仅启动一个本任务的进程，禁用默认设备、监视器及自动重启，不挂载宿主文件系统或块设备。
- 使用受限用户态网络 `restrict=on`。客户机由测试 init 配置 `lo 127.0.0.1` 和 `eth0 192.168.0.1/24`。转发仅绑定宿主 `127.0.0.1`。最初的客户机目标 80 来自 `config_default` 的 `web_port=80`，末轮增加了服务实际监听的 443。核对 ss 中监听进程为本轮 QEMU 后，在 Tsinghua 上用 curl 发送 `GET /`，Host 为 `192.168.0.1`，不跟随跳转。
- 用 Debian ARMHF 的 BusyBox、glibc 2.31、OpenSSL 1.1.1 和 libgcc 补基本运行环境，后续加入与现场 vmlinuz 逐字节相同的 Debian 包内的 softdog 模块，以及部分轮次使用的 strace。均通过 HTTPS 从 Debian 镜像下载到 `_work` 并用 dpkg-deb 解出，未在宿主安装。软件版本和哈希见 `runtime.txt`、`trace-runtime.txt` 和 `debs.sha256`。
- 初始动态加载器报缺少 `libubox.so`。检查主程序未带符号版本的 50 个非弱导入，全部由样本自带的 `libcodecarm.so` 导出。以不提供任何函数的空共享对象补全 `libubox.so`、`libuci.so`、`libspiarm.so` 三个依赖名，使用 `LD_BIND_NOW=1`。仅验证当前启动路径，无法代表这些库的原厂行为。缺失的 `unzipapp` 仅用两条固定映射解出包内 Web 和主程序的 gzip 流，再由原脚本解压。没有替换主程序或添加独立 HTTP 服务。

## 复现、索引和清理

已在远程服务器上从清空的工作目录验证默认复跑。以下命令在同一服务器生成新的一次性会话。需要现有 QEMU、ARM 内核目录、iotverify 环境、clang/lld 和 Debian 镜像可用。所用包的哈希已固定。复跑时端口由系统分配，实际数值请看新目录中的 `vm.log` 和 `ss-host.txt`。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-18/out/commands.sh'
```

- `commands.sh` 默认重跑首次工具探测和末轮全系统试验。设置 `ALL_ROUNDS=1` 可顺序使用全部六份 guest init。每次写入独立的 `out/replay.*`，已有 `_work` 时会退出，结束后清理本次创建的 `_work`。此前五轮实际命令按目录里的 `vm.log` 为准。
- `run_vm.py` 负责单 VM 生命周期、回环转发与探测。`guest-init.sh` 记录在 VM 中执行的命令。`console.log` 为串口原始输出，含内核和应用日志。末轮第 186 行进入 init，第 485 行进入 STARTUP_GO，第 618 行确认 HTTPS 监听。`netstat.txt` 逐字截取带有 NETSTAT_BEGIN 和 NETSTAT_END 的串口段落。`qemu.stderr` 为空表示该轮 QEMU 没有写入标准错误。
- `results.json` 摘录本次的状态行、字节数、哈希、监听和转发关系。原始错误位于相应轮次的 `console.log`、`probes.txt` 与 `vm.log`。启动器中 `start web ret:0` 只说明 Web 资源解压完成，应用就绪以握手和实际响应为准。
- `cleanup.txt` 汇总六次退场记录。每轮控制器都等待自己启动的 QEMU 退出。最终执行 `pgrep -a qemu-system` 并按本任务的工作路径过滤，结果为 0。其他任务的虚拟机未操作。末轮的两个宿主转发端口已释放。`_work/` 已删除，`sha256sum -c out/sample.sha256` 通过。
