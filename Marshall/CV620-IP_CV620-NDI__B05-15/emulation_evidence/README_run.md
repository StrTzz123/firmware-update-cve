# B05-15 固件 QEMU 全系统仿真记录

**原厂用户空间进入了 SysV 运行级别 5，原厂 Web 后端未就绪。** 第二次全系统仿真在来宾启动约 55 秒时确认 PID 1 为 `/sbin/init.sysvinit`，约 91 秒时仍为级别 5。此时 `system_server` 一直等待设备就绪。单独启动原厂 Boa 因缺失 `/dev/cmem` 退出。固件内置的 BusyBox httpd 能单独提供四个原始 HTML 页面，可用于静态资源比对。没有验证登录、动态接口、视频流或固件升级。

实验在清华服务器 `~/lab_runs/B05-15/` 执行。服务器时区为 UTC+8，本次记录从 2026-12-29 00:49 至 00:57。`virt.json`、curl 记录用 UTC，串口中的内核时间与 `/proc/uptime` 用来宾启动后的秒数。所有端口均为当次分配，实验结束后已关闭。

## 结果与证据

| 阶段 | 服务器回环端口 → 来宾 TCP 端口 | 实测结果 | 主要证据 |
| --- | --- | --- | --- |
| 指定探测工具 | 38907 → 80，52471 → 443，56469 → 8080 | 选中 BusyBox httpd。GET / 返回 404，判为 BootFail。其余两项仅为工具配置的转发 | [boot.json](boot.json)、[boot.log](boot.log)、[完整 HTTP 响应](harness-http.txt) |
| 样本自带内核 | 禁用网络 | VExpress A15 试跑 10 秒，无串口字节，timeout 返回 124 | [QEMU 日志](zimage-qemu.log)、[空串口文件](zimage-console.log)、[机型和镜像](platform.txt) |
| ARM virt 首次启动 | 44205 → 80 | 原厂 init 到达级别 5。来宾仅见 telnetd 监听 TCP 23，Boa 启动退出码 1，GET / 连接重置 | [串口](console.log)、[netstat](netstat.txt)、[curl](probes.txt)、[启动参数](virt-command.txt) |
| ARM virt 延后复测 | 41553 → 80 | 原厂进程自行启动后仅见 TCP 23。延后手动启动 Boa 仍退出，三次 GET / 均无 HTTP 响应 | [串口](late/console.log)、[netstat](late/netstat.txt)、[curl](late/probes.txt)、[启动参数](late/virt-command.txt) |
| 延后复测中的静态服务 | 55237 → 8080 | 手动启动固件 BusyBox httpd 后才出现 TCP 8080。四次 GET 均 200，正文全部匹配 | [请求结果与散列](late/virt.json)、[逐文件核对](checks.txt) |

自建 ARM virt 虚拟机用 QEMU 10.2.1、TCG、Cortex-A15、单核、512 MiB、`virt,highmem=off`、`virtio-net-device` 和受限用户网络 `restrict=on`。仅将上表中的 HTTP 端口绑定到服务器 `127.0.0.1`。来宾 `eth0` 由引导脚本配置为 `192.168.0.1/24`，`lo` 为 `127.0.0.1`。来宾 `:::23` 没有转发，未连接 Telnet。原厂启动阶段的 netstat 快照中未见其他 TCP 或 UDP 监听。端口转发本身不能证明服务就绪。

## 样本和解包

- [原始样本 SHA-256](sample.sha256) 为 `638149b68cfa3fa35325ff2543a21d91118a62915730e793a2b7a9836f85c797`。ZIP 内为 `CV620-IP_CV620-NDI_Master_VHB124.bin`。启动日志也显示 Master Version VHB124。
- 下列偏移均相对解压后的 BIN，从 0 开始计。uImage 位于 `0x3D878`，64 字节头后的 ARM zImage 位于 `0x3D8B8`，长度 2,453,524 字节。UBI 位于 `0x295078`，共 179 个 128 KiB 物理擦除块，卷名 rootfs。
- 直接按 UBIFS 提取遇到 `UBIFS Fatal: Super block error: Wrong node type.`。改用 ubireader_extract_images 提取逻辑卷，虽有 .ubifs 扩展名，文件头为 hsqs。unsquashfs 确认为 SquashFS 4.0、LZO、3,381 个 inode。
- 远端普通用户无法创建设备节点，unsquashfs 返回 2。对照原始清单核实了全部非设备路径类型及 2,717 个普通文件大小。未在宿主创建设备的 78 条警告对应 38 个字符设备和 40 个块设备。自建 initramfs 中写入 console 和 null 的 newc 节点，再由来宾挂载 devtmpfs。原厂 udev 脚本之后又在 /dev 挂载 tmpfs。板载设备和真实 NAND 数据分区仍缺失。
- [layout.txt](layout.txt) 含容器信息、报错、原始文件列表与链接、11 个主要 ELF 的 file、readelf -h、ARM 属性和依赖。主程序均为 ARMv7、小端、ELF32、EABI5，解释器为 `/lib/ld-linux.so.3`。工具识别为 armel 和 glibc。[verify.txt](verify.txt) 记录清理前核对结果。

## 启动过程与失败定位

1. 先在 `~/IotAgentQemu` 按指定参数运行 emu_boot_probe.py。进程退出码为 0，但 JSON 的 `ok=false`、`outcome=BootFail`、`boot_s=43.339`。就绪判据给出 `HTTP 404 is not an accepted readiness status`。TCP 已监听，最终原始 GET 响应为 231 字节，含 124 字节正文。由 JSON 的完整 resp_head 按 Latin-1 无损写出 harness-http.txt。工具尚在运行时另一次手动 curl 在 4 秒后超时，见 [harness-curl.txt](harness-curl.txt)。两者发生时间不同。自动选择的 `/usr/sbin/httpd` 是指向 BusyBox 的链接。固件的 Boa 位于 `/opt/ipnc/boa`，其 [配置及启动脚本摘录](startup.txt) 指定端口 80、目录 /var/www、首页 index.htm。
2. 自带内核名为 `Linux-2.6.37_DM8127_CV620IP_TL1`。本机 QEMU 机型列表无该 TI 平台。VExpress 首次命令出现 [音频参数错误](zimage-audio-error.log)，改用 `-audio none` 后实际运行 10 秒。未见内核串口输出，只能确认这个板型和串口组合未给出启动证据，无法据此定位原内核停在哪条指令。
3. 改用服务器已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和匹配的 virtio_mmio、failover、net_failover、virtio_net 模块。[pack.py](pack.py) 将解包文件与 /lab 观测脚本封装为 initramfs。[引导脚本](guest-boot.sh) 在来宾准备基本挂载和网卡后 exec 原始 /sbin/init。保留原厂 inittab、rcS、S99lumens.sh、运行级别 5 脚本、Boa 和应用程序。没有用厂商引导加载器启动，也未模拟完整的板载外设。
4. [首次观测](guest-observe.sh) 在较早阶段手动尝试 Boa。[延后复测](late-observe.sh) 先等待 50 秒，再记录原厂服务。见 late/console.log 第 242–323 行，runlevel 输出 `N 5`，ps 显示 `init [5]`、swwdt、lumensCore、system_server、telnetd、syslogd、klogd。lumensCms 有启动日志，未确认常驻。早期的 `/dev/root` 挂载和 udev hotplug 报错未阻止进入级别 5。
5. late/console.log 第 381–411 行显示 system_server 虽报告局部初始化成功，但反复输出 `Wait for ready...[ 0x00807FFF ]`。缺失 /dev/cmem、/dev/syslinkipc_Ipc、/dev/mtd6，媒体程序还报告 SysLink 错误。样本的 cmemk.ko 和 syslink.ko 具有 2.6.37 系列 vermagic，与来宾 6.1 内核不匹配。在 level 5 后单独运行 `/opt/ipnc/boa -c /etc`，独立捕获的输出和退出码如下。

```text
CMEM Error: init: Failed to open /dev/cmem: 'No such file or directory'
1
```

这直接解释了手动启动 Boa 的失败。结合缺失的 TI 设备、驱动版本与媒体程序日志，板级依赖是当前完整应用启动的主要障碍。仅凭这些证据不能断定修复 CMEM 后所有功能都会恢复。两个 virt 试验中，对来宾 80 的 curl 原文均为 `curl: (56) Recv failure: Connection reset by peer`。

## 静态页面验证

延后复测完成原厂服务采样后，在来宾 /lab/static 中仅链接固件的 HTML、脚本、样式和其他静态资源，将 index.html 指向 /var/www/index.htm。使用 `/usr/sbin/httpd -f -p 8080 -h /lab/static`。此目录不包含 CGI。以下请求均经服务器回环转发，使用 Host 192.168.0.1 和 Connection close。未提交表单、上传或写入固件。

| GET 路径 | HTTP | 正文字节 | 与原文件逐字节比较 | 原始响应头与正文 |
| --- | --- | ---: | --- | --- |
| / | 200 | 807 | 一致 | [头](late/static-root.headers) · [正文](late/static-root.body) |
| /en/login.html | 200 | 6,273 | 一致 | [头](late/static-login.headers) · [正文](late/static-login.body) |
| /en/maintenance.html | 200 | 10,784 | 一致 | [头](late/static-maintenance.headers) · [正文](late/static-maintenance.body) |
| /fw_upgrade/MaintJ.htm | 200 | 11,517 | 一致 | [头](late/static-maint.headers) · [正文](late/static-maint.body) |

首页 HTML 使用 JavaScript 指向 en/login.html。登录页由 curl 单独请求，未运行浏览器 JavaScript。表中结果只能证明页面文件可以读取。固件升级服务、身份验证与动态 API 的兼容性仍待具备对应硬件环境后验证。

## 复现与清理

从本机执行以下命令。脚本只在清华服务器运行，复跑时创建 out/replay-时间-PID 子目录，保留本次记录。需要当前已有的 iotverify 环境、IotAgentQemu、ARM 内核和模块。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-15/out/commands.sh'
```

[commands.sh](commands.sh) 按顺序执行解包、指定工具、原内核试跑和两次 virt 启动。复跑使用修正后的音频参数，跳过首次临时 curl。端口由 [run-virt.py](run-virt.py) 动态选择。原始 QEMU 串口分别保存在 console.log、late/console.log。netstat.txt 是其中按阶段截取的原始段落，probes.txt 含 curl 命令、响应及错误，各请求另有 .headers、.stderr 和成功时的 .body。脚本中的 ready 标记代表采样完成，服务状态以 netstat 和 HTTP 实测为准。

各轮 VM 串行运行。试验完成后只终止所启动的进程，QEMU 日志里的 signal 15 对应超时或正常收尾。使用 `pgrep -a qemu-system` 核对后，匹配本次名称或路径的 [qemu.ours](qemu.ours) 为空。共享服务器上的其他 QEMU 未操作，前后记录只保留 PID 和程序名。已删除 _work，样本散列与开始一致，见 [integrity.txt](integrity.txt)。
