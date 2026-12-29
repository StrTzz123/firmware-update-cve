# B07-16 · EWS377APv3 3.9.3.2 固件仿真

**原厂用户空间完成启动，Web 登录页可用。** 使用 QEMU ARM virt 和通用 Linux 6.1 内核。原厂 4.4.60 内核在 virt 上未取得串口输出。原厂无线和部分后台服务仍有异常，升级写入、重启和配置持久化均未验证。

## 最终轮的关键证据

- 原厂 /init、/sbin/init、procd 和 rc 序列自动执行。来宾第 35 次采样（uptime 231.63 秒）首次看到 lighttpd 监听。第 44 次采样（289.65 秒）已看到末尾标记与原厂 `procd: - init complete -`，见 [guest.log 第 5131 行](stock-init/guest.log#L5131)。主机约在第 294 秒观察到标记，差异来自启动开销和采样间隔。共 47 次完整采样。
- 主机第 150、210 秒 curl 仍报连接重置或 Broken pipe。第 250、286、294、313 秒四组 HTTP/HTTPS 响应都成功，核验结果见 [http-checks.txt](http-checks.txt)。因此早期连接失败不足以判定没有 Web 服务。
- 本轮 `S20network` 耗时较长，多次采样显示 `/sbin/wifi reload_legacy`，后来自行推进。串口见 `ath0 not ready`、`apcontroller::instance1 crashes` 和 `guestsyncd::instance1 crashes`。procd 另报 guestsyncd 循环崩溃及 `/usr/shc/snmpdtrap: not found`。启动序列结束时仍有无线相关后台任务重试。

| 在服务器上的最后一组 GET | 结果 | 内容核验 |
| --- | --- | --- |
| [HTTP /](stock-init/06-http-index.http)，127.0.0.1:55565 | 200 OK | 正文 312 字节，与原始 /www/index.html 一致 |
| [HTTPS /](stock-init/06-https-index.http)，127.0.0.1:40259 | 200 OK | 正文 312 字节，同样指向 /cgi-bin/luci |
| [HTTPS /cgi-bin/luci](stock-init/06-https-luci.http)，127.0.0.1:40259 | 200 OK | 正文 4,107 字节，含标题 EWS377APv3、版本 3.9.3.2 和登录表单 |

### 末次来宾监听

按 [netstat.txt](netstat.txt) 和同次进程列表对应。仅 80 和 443 做了 HTTP 层验证。下表里的端口均属于来宾，实验结束后所有本轮转发已关闭。

| 进程 | TCP LISTEN | UDP 绑定 |
| --- | --- | --- |
| lighttpd | 80、443 | — |
| senao-openapi-server | 4430、8000 | — |
| dnsmasq | 53 | 53 |
| telnetd | 23 | — |
| iperf3 | 5201、60001 | — |
| swd | 8002 | — |
| app_agentd | 9090 | — |
| snmpd | — | 161 |
| avahi-daemon | — | 5353 |
| locator | — | 51688 |

## 样本与提取

- 服务器 `Tsinghua`，主机名 `manakaao`。本次基目录 `~/lab_runs/B07-16/`。时间按服务器本地时区 UTC+08 记录，HTTP Date 和来宾 syslog 可能用 UTC。环境、版本和输入哈希见 [environment.txt](environment.txt)、[sample.sha256](sample.sha256)。
- `sample.fw` 共 28,185,362 字节，头内可见 `EWS377APv3`、`3.9.3.2`。外层直接跑 binwalk 无命中，7z 报 `Can not open the file as archive`，unsquashfs 报 `Can't find a valid SQUASHFS superblock on sample.fw`。原文分别见 [binwalk-extract.txt](binwalk-extract.txt)、[7z-list.txt](7z-list.txt)、[unsquashfs.txt](unsquashfs.txt) 和 [tar-list.txt](tar-list.txt)。
- 使用 [OpenWrt firmware-utils 的 mksenaofw](https://github.com/openwrt/firmware-utils/blob/ee373272424c782fb2526ee94dd97a72b9c3ab38/src/mksenaofw.c) 标准读取功能。源码在服务器的 `_work/` 内编译，版本和校验值见 [commands.sh](commands.sh) 和 [fwutils.sha256](fwutils.sha256)。取得 28,185,216 字节的 U-Boot FIT，逐项读取 data，外层三个 CRC32 全部匹配。只读取封装内容，未执行其中的闪存写入脚本。
- FIT 主 UBI 位于偏移 2400，长 25,559,040 字节，含 `kernel`、`ubi_rootfs`、空的 `rootfs_data`。独立 Wi-Fi UBI 位于偏移 25,561,668，长 2,621,440 字节。两者的 PEB 均为 131,072 字节。ubireader 导出的卷虽带 .ubifs 后缀，实际文件类型分别由 file 和 unsquashfs 核实。详见 [fit.txt](fit.txt)、[ubi.txt](ubi.txt)、[wififw_ubi_v2.txt](wififw_ubi_v2.txt) 和 [unpack.log](unpack.log)。
- 主 SquashFS 4.0、XZ、3,424 个 inode。导出 2,841 个普通文件、195 个目录（含根目录）、387 条软链接。另有 44 个 Wi-Fi 文件，仅作提取记录。宿主非 root 用户无法直接创建设备节点，唯一缺项为 `/dev/console`。用 newc 格式记录字符设备 5:1 和 1:3，按原始清单恢复主文件系统的权限及属主，不需要 sudo。目标 `/var` 是指向 `/tmp` 的链接。
- [layout.txt](layout.txt) 保留原始及落盘清单、各主程序 file 与 readelf -h。/sbin/init、procd、ubusd、BusyBox、lighttpd 和主要 CGI 二进制均为 ELF32 小端 ARM EABI5，软浮点调用约定，动态加载器为 `/lib/ld-musl-arm.so.1`。工具按目录识别到 musl、uClibc 两个标签。启动顺序、Web 默认配置及页面入口见 [init-web.txt](init-web.txt)。

## 五次启动，按实际顺序

1. **指定工具**。执行目录为 `~/IotAgentQemu`。输入为 `~/lab_runs/B07-16/_work/rootfs`，参数为 `--probe "GET /"`。退出码 0，`armel`，总线模式 uci，工具报告 `ReachOK`、ready=true、boot_s=40.329。转发的来宾 TCP 80、443、8080 分别映射至 127.0.0.1 的 53829、41617、44015。仅 80 在本轮实测。工具用 Host 192.168.0.1 发起请求，收到 166 字节，状态 301，Location 为 `https://192.168.0.1/`，响应体 0 字节，Server 为 lighttpd/1.4.45。工具自动关闭 VM。见 [boot.json](boot.json)、[boot.log](boot.log)、[probe-tool.http](probe-tool.http)。最后一个文件是从完整 resp_head 按 latin1 还原并核对字节数的响应。该工具直接拉起服务，不能单凭 ReachOK 判断整机启动完毕。
2. **样本内核试启动**。从 [kernel-fit.txt](kernel-fit.txt) 所示 kernel@1 取出 Linux 4.4.60，解 gzip，按 FIT 的加载地址与入口 0x41208000 打包为 QEMU 能读取的 uImage。在 virt、Cortex-A15、768 MiB、无网卡、QEMU 提供的设备树上，使用未压缩 cpio、rdinit=/init。18 秒超时，退出码 124，[vendor-console.log](vendor-console.log) 为 0 字节，[vendor-qemu.log](vendor-qemu.log) 记录超时终止。[vendor-config.txt](vendor-config.txt) 显示 ARCH_QCOM 和 SERIAL_MSM_CONSOLE 已启用，ARCH_VIRT、SERIAL_AMBA_PL011、VIRTIO_NET、RD_GZIP 未启用。[QEMU 机型清单](machines.txt) 无匹配的 IPQ807x。设备与串口不匹配可以解释无输出，无法凭空日志定位内核停点。
3. **通用内核短轮**。QEMU 10.2.1 的 ARM virt，TCG、Cortex-A15、2 vCPU、768 MiB。使用服务器 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，加载配套 virtio 驱动，内存根目录含固件用户空间。只为配置默认值在 /rom/etc 复制一份原始 /etc。[entry.sh](entry.sh) 启动观测脚本后 exec 原有 /init，再由原有 /sbin/init、procd 和各 rc 脚本启动服务。实测 28、55、88 秒的根路径请求均未取得 HTTP 响应。约 92 秒时主动关闭，末次采样仍在 S19factory_setting，早于 S50lighttpd。原始数据在 [full/](full/)。
4. **通用内核延长轮**。重建同一系统，增加末尾观测脚本 S99zz_lab_end，执行时仅在来宾内存中 touch /lab/rc-complete。来宾脚本每隔约 6 秒抓取一次 ifconfig、netstat -lntup、ps 和部分系统日志，测得的 uptime 见 [extended/timeline.tsv](extended/timeline.tsv)，短时进程可能在两次采样之间结束。网卡为 virtio-net，使用受限的 QEMU 用户网络，只转发来宾 10.0.2.15 的 TCP 80 和 443 至服务器回环口 53315、37885。若来宾未自行取得此地址，观测脚本会增加该别名。此轮数据在 [extended/](extended/)。
   第 32 次采样时 S20network 仍在执行。第 33 次采样前，观察脚本检测到没有 80 监听且没有 lighttpd 进程，调用了原厂 `/etc/init.d/lighttpd start`。返回 0，在 218.86 秒采样时已见 80、443，原启动序列也自行进入 S38systime。240 秒时两个首页和 HTTPS 的 LuCI 均返回 200。末次采样看到 S90l2_isolation。鉴于本轮主动调用过启动脚本，另行做了无此干预的验证。
5. **原厂用户空间自动启动复验**。仍然使用 ARM 6.1 适配内核和同一份固件。观察脚本换成 [observe-stock.sh](observe-stock.sh)，只收集状态、按需设置本地地址。保留所有原厂启动脚本及无线初始化。没有手动启动任何产品服务。虚拟机启动前逐个比对 newc 内容，2,841 个普通文件逐字节一致，387 个软链接目标一致，194 个非根目录全部存在。[ramfs-check.txt](ramfs-check.txt) 列出增补项。10.0.2.15 的 80、443 分别映射至 127.0.0.1 的 55565、40259。[stock-init/](stock-init/) 为本轮原始记录。

## 结果解释与局限

- 探测工具使用默认 lighttpd 配置，HTTP 返回 301。固件的启动脚本依据 UCI 在 /tmp/etc/lighttpd 生成运行配置，原始设定是 HTTPS 启用、强制跳转关闭。这与完整用户空间返回 200 相符。首页自身用 HTML meta refresh 进入 /cgi-bin/luci。未跟随指向外部 IP 的重定向。
- curl 请求均在服务器本机发往 127.0.0.1，显式禁用代理，沿用工具的 Host 192.168.0.1。HTTPS 使用 `-k` 仅验证内容可达性，不证明证书链或主机名可信。未输入凭据，未提交表单、上传升级包或刷写闪存。复测可确认的范围是 Web 入口和登录页。
- 各轮在 procd 启动期间出现 `Segmentation fault`，没有足够信息归因到具体进程。随后还出现 `export_store: invalid GPIO 34`、`export_store: invalid GPIO 33`、`******FW ini file not found******` 及 `fingerprint::instance1 crashes`。串口和来宾进程记录能证明其他服务继续启动。这些错误和平台设备差异均限制了仿真完整性。没有仿真 IPQ807x 的真实无线、GPIO、NAND/UBI 可写分区或重启后的持久化状态。
- 自建 VM 采用临时内存根和受限用户网络。宿主回环转发由 QEMU 建立，即使来宾内没有监听，宿主 ss 也可能看到端口。因此监听以同轮来宾 netstat 为准，HTTP 可用性以 curl 内容为准。UDP 表示绑定，不能据此推断外部可达性。未为其他服务建立自建 VM 的端口转发。

## 日志和复测

| 记录 | 内容 |
| --- | --- |
| [console.log](console.log)、[stock-init/guest.log](stock-init/guest.log) | 最终轮的串口、辅助串口完整输出，含进程、地址、监听和筛选过的 syslog |
| [netstat.txt](netstat.txt)、[timeline.tsv](timeline.tsv) | 最后一份完整的来宾 netstat 输出，以及每次采样的 uptime、脚本、地址和端口 |
| [probes.txt](probes.txt)、[requests.tsv](requests.tsv)、[http-checks.txt](http-checks.txt) | 每次 curl 命令、原始响应、标准错误、摘要和内容比对。各轮另有独立 .http 与 .stderr 文件 |
| [host-ss.txt](host-ss.txt)、[host-ss-after.txt](host-ss-after.txt) | 只针对本轮两个回环转发口的宿主 ss，分别记录运行中和关闭后 |
| [stock-init/qemu.cmd](stock-init/qemu.cmd)、[stock-init/run.log](stock-init/run.log) | 实际 QEMU 命令、主机时间、进程号和退出结果。full、extended 目录结构相同 |
| [commands.sh](commands.sh)、[mkramfs.py](mkramfs.py)、[run_vm.py](run_vm.py)、[summarize.py](summarize.py) | 从解包到采集、关闭、提取记录的脚本 |

从本机只复测最后一轮可执行下列命令。省略 `--stock-init-only` 会按顺序重放所有轮次。脚本在服务器 `out/replay.XXXXXXXX/out/` 下创建独立记录，重新获取并校验固定版本的 OpenWrt 工具源文件，自动选择空闲端口，退出后删除该轮临时工作目录。重放所用端口和时间可能变化。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B07-16/out/commands.sh --stock-init-only'
```

[replay-check.log](replay-check.log) 和 [replay-stock-check.log](replay-stock-check.log) 为解包与组装复测记录。早期复测因 shell 循环变量覆盖了路径而失败，见 [replay-check-initial.log](replay-check-initial.log)，已更正并复测。重放校验运行到生成镜像和对比文件为止。实际 VM 结果以上文各轮运行日志为准。

## 清理

每次仅运行本实验的一台 VM。工具自行关闭第一台，样本内核由 timeout 结束，其余虚拟机均由启动它们的 Python 进程终止并回收。最终用 `pgrep -a qemu-system` 按本次工作路径、名称和已知 PID 核对，未结束其他任务的进程。启动前后样本 SHA-256 一致，`_work/` 已删除。见 [cleanup.txt](cleanup.txt)、[sample-check.txt](sample-check.txt)。
