# B10-17 固件 QEMU 启动记录

实验在 Tsinghua 的 Linux 服务器执行。所有时间按 2026-12-28 UTC 记录。样本目录为 `~/lab_runs/B10-17/`，下文的文件名相对于该目录下的 `out/`。

**结论**　固件用户空间可以运行到 BusyBox 控制台，普通模式的主程序 XGUI 未能持续运行。通过工具单独启动的 Web 服务和模拟开机按键后由固件启动的 Web 服务均可访问。两种方式都验证到首页和 Basic 认证提示为止。未进行认证、上传、写闪存或升级，不能据此认定设备已完整启动或升级流程可用。

## 运行结果

每次只运行一个本实验的 VM。下表端口均属于当时的运行实例，现已关闭。所有转发均绑定服务器回环地址，QEMU 用户网络使用 `restrict=on,ipv6=off`。表中 111 仅在来宾内观察，未转发。

| 轮次与记录 | 来宾状态 | 实测监听或 HTTP 结果 |
|---|---|---|
| 指定工具 `boot.json`、`boot.log` | armel、glibc、bus_mode=none，`ReachOK`，boot_s=27.449 | host_port=49801 → 192.168.0.1:80，GET / 返回 200，响应共 273 字节 |
| 工具复测 `observed.json`、`harness/` | `ReachOK`，boot_s=27.207，采集串口与来宾命令输出 | 55947 → 192.168.0.1:80，来宾仅见 165/httpd 监听 TCP 80 |
| 原厂内核 `oem/` | 3.4.74 zImage 在 virt 上尝试引导 15 秒，串口 0 字节，timeout 退出码 124 | 未启用网络，无法确认进入内核的阶段 |
| 固件默认分支 `normal/` | 6.1.0-50-armmp 内核，原始 rcS，postdetect=0，运行到 S099local 与控制台 | 约 41 秒时仅见 portmap 监听 TCP/UDP 111，未见 Web 监听 |
| 内存盘复测 `storage/` | 两个挂载点成功，postdetect=0，XGUI 退出码 1 | 同样仅见 portmap TCP/UDP 111 |
| 模拟开机按键 `post/` | 使用内存盘和 postdetect=1，原厂脚本拉起 `httpd -h /webroot -p 8080` | 43423 → 192.168.1.179:8080，357/httpd 监听 TCP 8080，另有 288/portmap TCP/UDP 111 |

工具首轮还设置了 46627 → 443 和 34851 → 8080。工具在完成探测后自动关机，首轮没有独立的 netstat 采样。复测时映射为 55947 → 80、59007 → 443、57351 → 8080，来宾 netstat 只显示 80。宿主机 ss 中的三个端口由 QEMU 打开，无法单凭转发判定来宾服务可用。

## Web 与接口

- 两次工具探测以及两次成功的 curl 首页响应均得到 85 字节正文，与样本 `/webroot/index.html` 逐字节相同。页面以 HTML meta refresh 指向 `/html/top.html`，HTTP 状态为 200。
- 在工具复测和按键分支中，手动 GET /html/top.html 均得到 `HTTP/1.0 401 Unauthorized` 和 `WWW-Authenticate: Basic realm="Web Server Authentication"`。未继续请求受保护内容。
- 在 POST 分支中，eth0 使用 192.168.1.179/24，lo 使用 127.0.0.1。来宾 80 和 443 无监听，映射到 51571 和 51027 的 curl 分别报告连接重置与 Broken pipe。只有 43423 转发的 8080 得到 HTTP 响应。这里的 POST 指固件的开机分支，所有 HTTP 探测均为 GET。
- `layout.txt` 列出了 `/webroot/cgi-bin/ota-upgrade-cgi` 和 `/webroot/cgi-bin/webconfig`。只做了静态文件与 ELF 识别，未验证 CGI 功能。

## 解包和引导

1. 样本共 41,456,976 字节，SHA-256 为 `74c85293024727e5b86b06f618dc5810df863a0b7ee37631b5c257bcb9deb22e`。头部含 `_PHON01IMAG6926BINN`、`ota_BCM911188SV_x6_v6_5_.bin`，`/etc/product` 为 6926。binwalk 识别出 0x100 的 ARM zImage 和 0x289550 的 UBI。截取 UBI 后用 ubireader 提取卷 1 的 rootfs，卷内共有 686 个普通文件、197 个符号链接和 129 个目录（含根目录）。原始文件清单和各主程序的 file、readelf -h/-A 结果见 `layout.txt`。
2. 普通用户首次提取有四条 `Operation not permitted`，见 `extract.log`。第二次使用 `unpack.py` 保留执行权限，跳过 chown 和特权位。由 `devices.py` 在自建 initramfs 中写入 null、console、ttyAMA0、ttyAMA1 四个设备记录，在来宾挂载 devtmpfs。没有在服务器创建设备节点。
3. BusyBox、XGUI 和 post 均为 32 位小端 ARM EABI5，解释器为 `/lib/ld-linux.so.3`。BusyBox 标注 ARMv5TEJ，XGUI 标注 ARMv6。`/sbin/init` 与 `/usr/sbin/httpd` 都指向 BusyBox。
4. 首先从 `~/IotAgentQemu` 运行用户提供的 `emu_boot_probe.py --rootfs … --probe "GET /" --json …`。通过 IOT_QEMU_ARM 让 `harness_qemu.sh` 记录启动参数、标记进程并限制联网。复测用 `observe_harness.py` 在同一工具关闭 VM 前记录启动串口、dmesg、ps、ifconfig、netstat 和 curl。未修改工具或 IotAgentQemu 源文件。
5. 原厂内核试验仅检查 virt 板型的早期串口，未接原板 NAND 或 rootfs。内核标识为 BCMRING，当前 QEMU 的板型列表没有对应的 BCM911188SV，疑似板级初始化或串口不匹配。无输出不能确定具体停点。见 `oem/kernel-info.txt`、`oem/machines.txt`、`oem/qemu.log` 和空的 `oem/console.log`。
6. 自建 VM 用 QEMU 10.2.1、virt/highmem=off、Cortex-A15、TCG、单核、512 MiB、内核 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。将提取的 rootfs、观测脚本和四个配套网卡模块打包为 newc。内核执行 `/lab-init`，加载 virtio_mmio、failover、net_failover、virtio_net 后以 PID 1 执行固件 `/sbin/init`。此后按原版 inittab 进入 rcS。最早的 ifconfig 报 `/proc/net/dev: No such file or directory`，因为此时 inittab 尚未挂载 proc。后续网络信息来自挂载后的采样。

## 普通启动的限制

- `normal/console.log` 第 441、670 行显示 `Error - /nvdata _NOT_ mounted!!!` 和 `Error - /userdata _NOT_ mounted!!!`。脚本查找板载 MTD 分区，virt 环境下没有对应设备。厂商模块目录对应 3.4.74，modprobe 在 6.1.0-50-armmp 下找不到这些模块。
- 第 777 行首次采样时 eth0 已配置 192.168.1.179。第 893、911 行表明默认选择 XGUI。第 927、929 行显示 S099local 完成并出现控制台提示。之后采样中 eth0 不再有 IPv4 地址，未见 XGUI 常驻或 HTTP 监听。对三个转发端口的 curl 均超时。
- `storage.patch` 显示只在来宾覆盖层将两个 JFFS2 挂载改用 tmpfs，并记录 XGUI 返回值。原有目录初始化继续执行。`storage/console.log` 第 223、226 行确认挂载成功，第 624、628 行显示 `Cannot open the halaudio driver, errno = 2` 和 `LAB XGUI exit=1`。此前还有 mmdma、GPIO、OTA 控制块相关报错。临时存储无法补足这些板级依赖，现有日志不能把退出归因于单一驱动。
- `boot-inputs.txt` 保留了按键判定与启动分支代码。POST 复测在上述临时存储基础上加入 `S034lab-post`，模拟按键后将来宾的 postdetect、fwdog.disable 两个运行标志设为 1。原 S095onephone_apps 自行启动 post 和 httpd。`post/console.log` 第 222、442 行记录了切换，第 453 行显示 `init lcd error!`。约 29 秒和 42 秒的采样中均见 httpd 监听 8080，未见 post 常驻。未模拟真实 LCD 或可持久化的升级分区。

## 原始输出和复现

- 顶层 `console.log`、`netstat.txt`、`ifconfig.txt` 对应 POST 分支。`probes.txt` 依次拼接这轮 8080 首页和目标页的原始 curl 输出。独立原件为 `post/root-8080.http` 和 `post/top-8080.http`。
- `harness/` 保留工具复测证据。`normal/`、`storage/`、`post/` 的 `console.log` 保存原始串口，`ps.txt`、`netstat.txt`、`mounts.txt`、`ifconfig.txt` 截自第三次采样。`host-ss.txt` 只记录本轮转发，`curl.log` 含实际命令、错误和退出码，空的 .http 表示没有收到响应字节。`qemu.argv`、`run.json` 和 `qemu.log` 记录启动、耗时、PID 和停止情况。自建 VM 完成采样后由运行器发送 SIGTERM，日志中对应记录是主动收尾。
- 在客户端执行下列命令可重放全部步骤。需要保留本目录中的脚本、原始样本、原工具及服务器现有的内核与依赖。脚本将新结果放在独立的 `out/replay-*`，转发端口、PID 和时间随运行变化。各步骤已在本次实验中执行，整理后的脚本已做语法检查，未另跑整套重放。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-17/out/commands.sh'
```

`verification.txt` 记录响应正文、监听、启动与日志副本核对结果。`cleanup.log` 记录样本校验、删除 `_work/` 及按项目名和路径过滤的 `pgrep -a qemu-system` 结果。没有遗留本次实验的虚拟机，也没有停止服务器上其他任务的进程。
