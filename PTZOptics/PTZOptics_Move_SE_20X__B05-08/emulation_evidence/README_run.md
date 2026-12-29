# B05-08 固件 QEMU 启动记录

**结果为厂商用户态及 Web 启动成功，原机硬件兼容性仍有缺口。** 在清华服务器上用 QEMU 全系统模式和通用 ARM 内核运行了固件原有的 BusyBox init、rcS 及 vhd_start.sh。最终能看到 getty、Lighttpd、FastCGI、vhd_app、upgrade 和 nvt。HTTP 及 HTTPS 的两轮 GET / 均返回 200。未执行登录、固件上传、刷写或重启升级测试，摄像、云台、ONVIF 等功能也未验证。

本次运行目录为 `~/lab_runs/B05-08/`，所有下列日志路径均相对于 `out/`。服务器时间为 2026-12-29（UTC+8）。最终一轮从 00:44:29 到 00:45:30。客机脚本开头将时间设为 2022-08-01，响应头 Date 受其影响，时序请看 `web/result.json` 和串口 uptime。

## 结论与证据

- 首轮指定工具输出保留在 `boot.json` 和 `boot.log`，其中 BootFail 属于该轮。最终一轮看 `result.json`、`console.log`、`netstat.txt`、`probes.txt` 及 `https.txt`。
- 最终客机 eth0 使用 192.168.100.88/24。服务经服务器回环地址访问，127.0.0.1:47763 转到客机 80，127.0.0.1:58241 转到客机 443。另为 DHCP 可能分配的 .89 预留 35493 和 51987，最终没有向这组端口发请求。转发均已关闭。
- `web/early.log`、`web/mid.log`、`web/final.log` 分别采自客机 uptime 约 17.42、33.95、51.56 秒。最终快照的 PID 1 是 /bin/busybox（init），能看到 /sbin/getty -L ttyS0 和 ./nvt，rcS 及 vhd_start.sh 已退出。QEMU 实际日志串口是 ttyAMA0，未验证 ttyS0 交互登录。
- `console.log` 是完整原始串口，含采集标记和末尾的 dmesg 回读。`dmesg.log`、`netstat.txt` 和分阶段快照按标记截取，将串口 CRLF 规范为 LF。curl 的 -i 输出、-v 标准错误分开按字节保存。各文件对应的命令、返回码和时间见各轮 `result.json`。

| 最终一轮检查 | 状态 | 正文字节 | 与解包文件比较 | 原始响应 |
|---|---|---:|---|---|
| 中期 HTTP GET / | 200 | 4573 | protected.html 一致 | web/mid-http.txt |
| 中期 HTTPS GET / | 200 | 4573 | protected.html 一致 | web/mid-https.txt |
| 后期 HTTP GET / | 200 | 4573 | protected.html 一致 | probes.txt |
| 后期 HTTPS GET / | 200 | 4573 | protected.html 一致 | https.txt |
| 后期 HTTP GET /css/bootstrap.css | 200 | 129926 | css/bootstrap.css 一致 | web/css.txt |

Lighttpd 响应头为 `Server: lighttpd/1.4.56-devel-lighttpd-1.4.55-341-gd2d5f2`。网页目录是 /customer/www。HTTPS 用 curl -k 在本地转发测试，协商 TLS 1.2，未检查证书信任链。见 `https.stderr`。`verification.txt` 记录了对 5 个正文的逐字节比较和 SHA-256。抓取范围仅为首页及其引用的一个样式表。FastCGI 配置包含 /api，已观察到进程及 Unix 套接字，未对动态接口发请求。

## 客机监听

下表取自 `web/final.log` 与 `netstat.txt`。宿主 `host-ss.txt` 只核对选中转发端口的 QEMU PID，不能据此判断客机应用是否就绪。

| 进程 | PID | TCP | UDP 或本地套接字 |
|---|---:|---|---|
| lighttpd | 455 | 0.0.0.0 上的 80、443 | 关联 FastCGI |
| fastcgi.fcgi | 461 | — | /dev/fastcgi.socket-0 |
| upgrade ARM_NO_EXIST | 426 | 0.0.0.0 上的 5555 | 0.0.0.0 上的 8005、8006 |
| vhd_app | 425 | 127.0.0.1:6888 | 0.0.0.0 上的 6800、11666、11667、57296 |
| autofocus | 544 | — | 127.0.0.1 上的 6789、7001 |
| nvt | 614 | — | 127.0.0.1:1260 |
| chronyd | 496 | — | 127.0.0.1 与 ::1 上的 323 |

另有 D-Bus 的本地 Unix 套接字。UDP 端口来自该次采样，其中 57296 在其他轮次数值不同。升级程序的日志出现 `init socket succeed`，同时出现 `open /customer/af_version_file failed`。仅确认进程和套接字存在，升级端口没有转发或交互。

## 解包和架构

样本 72,527,510 字节，SHA-256 为 `0ebfef5a2231529fe7028492756092eea6398ac82916ae265dedcff95d0c75cc`。版本文件显示 SOC 9.1.44、DeviceName V60SS、DeviceModel F63、CustomerCode HIS。所有解包和操作均在 Tsinghua 执行。通过 7z 解开外层 ZIP，再解开 userdata/upgrade.img 中的 ZIP。用 `sparse.py` 按 Android sparse 块类型还原 5 个 ext4 镜像，用只读 debugfs rdump 展开。在恢复脚本 restore_upgrade_emmc.sh 和主系统 rcS 中交叉核对路径，摘录见 `context.txt`。

| 包内路径 | 还原大小 | 本次处理 |
|---|---:|---|
| 外层 dev/rootfs-recovery.img_s | 16 MiB | 只读检查恢复逻辑 |
| 内层 dev/rootfs.img_s | 16 MiB | 主系统 /，对应 p3 |
| 内层 dev/miservice.img_s | 18 MiB | /config，对应 p6 |
| 内层 userdata/customer.img_s | 256 MiB | /customer，对应 p7 |
| 内层 userdata/data_ext.img_s | 256 MiB | /data_ext，对应 p8 |
| 内层 userdata/hsi | 目录 | /userdata/hsi |

`layout.txt` 开头为两层清单及 file 结果，76 行起有主要 ELF 的 readelf -h 和依赖，361 行起为目录、普通文件和符号链接清单。主程序、Web、FastCGI 和升级程序均为 ELF32 小端 ARM EABI5 硬浮点，动态解释器 /lib/ld-linux-armhf.so.3，glibc 2.30。loadNetwork 是 shell 脚本，初次 readelf 的报错在 `layout-initial-error.txt`，修正后仅对 ELF 读取头部。debugfs 作为普通用户不能还原部分属主，原警告保留在 `ext4.log`，生成 newc 时统一指定 UID/GID 0:0。文件属主与原机可能不同。

## 逐轮启动

1. 在 ~/IotAgentQemu 中执行指定的 emu_boot_probe.py，rootfs 指向内层主分区，探测 GET /。工具识别 armhf、glibc，选择 /usr/sbin/httpd，该路径链接到 BusyBox。37.219 秒后返回 BootFail，进程退出码为 0，判定理由为 `HTTP 404 is not an accepted readiness status`。host_port 55963，对应响应 231 字节，正文 124 字节。独立 curl 同样得到 404。厂商 Lighttpd 和网页在另一分区，工具没有走厂商的完整启动路径。见 `first-qemu.txt`、`first-http.txt`、`boot.json`。
2. 外层 RECOVER 与内层 KERNEL 摘要相同。剥去 64 字节 uImage 头后按实际 XZ 数据解压，内核版本字符串为 4.9.227。通用 file 对裸 Image 的分类不可靠。用 Cortex-A15、virt 和 ttyAMA0 试启动该镜像，15 秒内串口 0 字节，timeout 退出 124。见 `vendor.cmd`、`vendor-console.log`、`vendor-stderr.log`、`vendor.time`。可能涉及板级地址、设备树或串口差异，空日志不足以判断原内核停在哪条指令。
3. `cold/` 改用服务器现有的 6.1.0-50-armmp，单核。中期已有 Web 和升级监听，后期采集进度很慢，88 秒等待上限内未收到完整结束标记。HTTP 和 HTTPS 的 curl 均返回 28。该轮 netstat 取自中期，final.log 仅为部分输出。无法单凭超时确定瓶颈。
4. `full/` 改用四核，启动走到 getty。日志出现 `Received DHCP NAK`，随后 `Lease of 192.168.100.89 obtained, lease time 86400`。该轮 QEMU 固定转发到 .88，故虽有客机监听，中后期探测都超时。该轮 result.json 中 guest 是转发目标，实际地址见 final.log。
5. `web/` 仍启动完整用户态，保留厂商 DHCP 和网络配置。为 .88 与 .89 设置回环转发，依据串口实际地址选择，最终获得 .88。两轮 HTTP、HTTPS 和静态资源都成功。保留了前面所有失败轮次的独立证据。

## 仿真边界

最终使用 qemu-system-arm 10.2.1、TCG、virt（highmem=off）、4 个 Cortex-A15、768 MiB RAM 和服务器已有的 ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp。QEMU 用户网络 restrict=on，仅对回环地址转发 Web。完整参数见 `web/qemu.cmd`。未把真实块设备或宿主机目录接入客机。

`build.sh` 将各分区内容预置于内存文件系统，增加 /init、串口观察脚本和匹配内核的 virtio_mmio、failover、net_failover、virtio_net 模块。/init 随后 exec 原始 /sbin/init，使用原 inittab、rcS、vhd_start.sh 和厂商程序。没有替换 Web 服务、修改认证规则或预制页面。/data 等未提供持久镜像的目录使用内存中的初始目录，厂商程序自行生成配置。所有客机改动随 VM 退出而丢弃。

- 串口第 220 行起有 `mount: mounting /dev/mmcblk0p6 on /config failed: No such device` 等错误。分区内容已放在同名目录，仍可继续启动。缺少 eMMC 时 resize2fs 和环境读取失败，后续还出现 `Cannot access MTD device /dev/mmcblk0: No such file or directory`。
- 第 467 行起能看到模块版本差异。原 4.9.227 模块与 6.1.0-50-armmp 不兼容，串口共记录 47 次 `invalid module format`。另有 `i2cOpen: No such file or directory`、`can't open /dev/msys` 及 GPIO 错误。通用 virt 未提供对应传感器、视频处理和电机外设。不能用本次结果认定硬件初始化或升级写入成功。

## 复现与清理

从客户端执行以下命令。默认重现指定工具、原内核尝试及最终四核方案，追加 --history 可按本次顺序重放中间两轮。每轮独占本任务的 VM，动态端口、时序与 DHCP 地址可能变化。脚本在 out/replay-时间戳-PID/ 下保存新结果，拒绝覆盖已有 _work/。复现脚本按本次实际命令整理并检查了语法，未额外重放整个脚本。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-08/out/commands.sh'
```

运行结束后由控制程序终止并等待本轮 QEMU，因此 qemu.stderr 最后的 signal 15 是计划内关闭。使用 pgrep -a qemu-system 核对任务名和路径，未关闭其他任务的虚拟机。已删 _work/，样本前后 SHA-256 一致。见 `cleanup.txt`、`sha256.before`、`sha256.after`。

