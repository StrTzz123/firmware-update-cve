# B04-08 固件全系统仿真记录

2026-12-28，在 Tsinghua 服务器上用替代内核成功启动 OpenWrt 用户空间。最终轮 `04-runtime/` 执行到固件 S99 脚本之后，记录标记时来宾已运行 52.84 秒。固件自己的日志也给出了 `procd: - init complete -`（logread.txt 第 417 行）。procd 为 PID 1，ubus 的 LAN 状态查询返回 up=true，原厂 uhttpd 从服务器回环转发端口返回实际页面。**已验证到 HTTP Basic 认证入口**。没有提交凭据或执行升级。此结果不能证明写入闪存、重启持久化或真实板载外设兼容。

## 最终轮可达性

仅在运行期间存在 `127.0.0.1:48461 → 10.130.1.1:80`。curl 指定 Host 为 10.130.1.1，关闭代理且未传认证信息。两个跳转均来自 HTML 的 meta refresh。

| 请求 | 结果 | 证据（04-runtime 目录） |
|---|---|---|
| GET / | 200 OK，577 字节正文，指向 /home.html | http-1.raw，末次复测见 http-3.raw |
| GET /home.html | 200 OK，591 字节正文，指向 /cgi-bin/home.has | http-2.raw |
| GET /cgi-bin/home.has | 401 Authorization Required，WWW-Authenticate 为 Basic | landing.raw、landing.txt |

`http-checks.json` 显示第三、四轮的 6 个 HTTP 200 响应正文都与各自对应的 www/index.html 或 www/home.html 逐字节一致。状态码与响应头来自 curl -i 的实际输出，*.raw 是该命令的标准输出，*.stderr 为单独错误流。`probes.txt` 保存两页及复测的命令、UTC 时刻和退出码，`landing.txt` 单独保存 CGI 请求。来宾内 wget 的输出见 `guest-http.txt`。

| 来宾监听或接口 | 实测 |
|---|---|
| uhttpd | TCP 80，0.0.0.0 和 ::。没有观察到 443。虽然配置列出 HTTPS，但缺少默认密钥、证书和启动脚本使用的 px5g、openssl，见 file-checks.txt。 |
| Dropbear | TCP 22，0.0.0.0 和 ::。未对宿主转发。 |
| dnsmasq | TCP/UDP 53，绑定多个本地地址。日志显示 br-lan 已有 DHCP 服务器，dnsmasq 拒绝在该接口启动 DHCP。 |
| 其他 | 进程采样包含 ubusd、rpcd、netifd、logd、crond、dbus-daemon、ntpd 等。ntpd 与 fwd 的临时 UDP 端口不作为固定服务。 |
| 网卡 | eth0 加入 br-lan，LAN 10.130.1.1/24，别名 br-lan:9 为 172.31.255.254/30。eth1 从第二个隔离网络取得 10.0.3.15/24。 |

## 样本与解包

- 在 Tsinghua 的 `~/lab_runs/B04-08/` 执行。输入 `sample.fw` 共 10,878,980 字节，SHA-256 为 `668bd83aa2b66dc9293f486103f11f8cd26d3a6d6b957e48c5d26bac4b298300`。
- uImage 标记 Linux 4.9.109，目标是 OpenWrt 18.06-SNAPSHOT，r22-3055016，ar71xx/generic，mips_24kc。SquashFS v4、XZ、偏移 0x160000（1,441,792），长度 9,415,588 字节。文件系统元数据为小端。BusyBox、init、procd、uhttpd 的 ELF 头均表明用户程序是大端 MIPS32r2、o32，动态加载器为 `/lib/ld-musl-mips-sf.so.1`。
- `binwalk.txt` 保存偏移，`layout.txt` 含原始映像目录、解包清单、file 与 readelf -h。unsquashfs -s 提示 `xz: error reading stored compressor options from filesystem!`。实际解包创建 2,248 个普通文件、145 个目录及 429 个符号链接。普通用户创建 /dev/console 失败，退出码 2，见 `extract.log`。newc 打包时直接写入 5:1 的设备头，另加 null 和两条串口。无需在宿主机创建设备。用 unsquashfs -cat 逐字节比对了 10 个关键文件，见 `file-checks.txt`。

## 指定探测工具

先读 `emu_boot_probe.py`，按下列方式调用。禁用 Python 字节码落盘，临时目录及缓存归入本任务。另通过 IOT_QEMU_MIPSEB 指向本任务的启动包装脚本，以便限制网络及记录串口。这次工具在启动 QEMU 之前已经退出，包装脚本未被调用。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-08/emu_boot_probe.py \
  --rootfs ~/lab_runs/B04-08/_work/rootfs --probe "GET /" \
  --json ~/lab_runs/B04-08/out/boot.json > ~/lab_runs/B04-08/out/boot.log 2>&1
```

`boot.rc` 为 1，`boot.log` 保留完整 traceback。最后一行是

```text
ValueError: UCI package name 'http.conf' is not addressable on the uci bus
```

工具的 extract_uci_kv 将 /etc/config 中每个普通文件都按 UCI 包解析。uhttpd 配置另行引用的 http.conf 文件名未通过校验。工具未返回 outcome、host_port 或 HTTP 数据。根目录的 `boot.json` 是 collect.py 根据这次异常补记的失败摘要，明确标注 tool_emitted_json=false。实际全系统结果在 `summary.json` 和分轮 `run.json`。保留了原有 http.conf 和 Web 认证逻辑。

## 全系统仿真方式

用服务器现有的 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 配合 qemu-system-mips、Malta、24Kf、单核 TCG、256 MiB RAM。原固件面向 AR71xx 板卡，本次以替代内核运行原用户空间，未验证原板引导器与 4.9.109 内核。每轮从解包树新建内存根文件系统。终轮从 15:28:57 UTC 运行至 15:30:42 UTC，运行约 105 秒，最后一次 GET / 仍返回 200。/lab/start 加载兼容驱动，设置 INITRAMFS=1，然后 exec 原 /sbin/init，原 procd 作为 PID 1 运行启动脚本。没有单独手工拉起 Web 服务。ttyS0 记录内核与启动过程，ttyS1 接收来宾内的状态采样。

网卡使用两块 PCnet，均为 QEMU user 网络，restrict=on，ipv6=off。仅向服务器回环地址转发来宾 TCP 80。来宾内核仍能创建 IPv6 套接字。未转发 22、53 或其他端口。每次从空闲本机端口中选择一个，关机后不可继续访问。脚本记录服务器 UTC 时刻。固件 S15vt_setdate 将来宾时钟调至 2012-01-01，因此 HTTP Date 和部分 logread 日期会跳变，应以串口单调时间和 run.json 的 UTC 为准。

服务器自带 mii、pcnet32 两个驱动。为保留 br-lan，另从 [Debian 归档](https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb) 下载对应 MIPS 内核包到 _work，按 buster Packages 索引核对 SHA-256，又用 cmp 确认内核及两个网卡驱动均与服务器文件完全相同。仅提取来宾所用文件，未在服务器安装软件包。版本和校验见 `kernel-package.txt`、`modules.log`、`netmodules.log`、`module-set.sha256` 及 `inputs.sha256`。4.9 的板级模块不能直接用于 4.19，部分原模块名在新包中也没有独立文件。

## 分轮记录

| 目录 | 服务器回环端口 | 启动与探测结果 |
|---|---:|---|
| 01-stock | 60993 | 仅将网卡模块放在 /lab，kmodloader 报 Failed to find the folder holding the modules，两个 insmod 均返回 255。procd 和 uhttpd 已启动，只有 lo 可用。两次 curl 均超时，退出码 28。 |
| 02-bridge | 41967 | 将驱动放入对应内核版本目录，加入 llc、stp、bridge 和网络模块。eth0 加入 br-lan，eth1 获得 DHCP 地址，启动到 S99。17 个模块未能加载，包含 libcrc32c 和依赖它的连接跟踪模块。来宾有 80 监听，两次转发请求仍超时。 |
| 03-full | 41117 | 加入固件模块清单要求的 crc32c_generic。libcrc32c、nf_conntrack 等成功加载，两个静态页面及末次首页复测均为 200，页面指向的 CGI 为 401。S99 后 /tmp/run/ubus.sock 仍在，但 /var 已变成目录，/var/run 不存在。原先仅在 /var 完全缺失时修复的条件未触发，logread 报 Failed to connect to ubus。 |
| 04-runtime | 48461 | 延用第三轮驱动，在 S99auto_update 前后记录 /var。前一刻仍是原始符号链接，后一刻 /var 已消失而 /tmp/run/ubus.sock 仍在。新增的 S99b_varcheck 在来宾 RAM 中恢复 /var → tmp。S99zz_observe 确认末尾链接和套接字均在，随后 ubus、logread 和网页继续工作。 |

第二轮的超时与模块未加载同时出现，补齐 crc32c_generic 后转发恢复。没有逐条隔离网络规则，无法断言超时由某一条规则引起。/var 的变化已定位到 S99auto_update 运行时段。该脚本从 /dev/mtd6 读取设备信息，来宾缺少该设备。没有模拟出厂分区，也没有改写脚本或固件内容。

## 仿真限制及复现

原始错误可在 `observer.log` 中搜索 `/dev/mtd6`、`SPI READ FAILURE`、`/sys/class/gpio/export`、`Could not find PHY`。Malta 无法复现该机的无线射频、GPIO、SPI 和 LoRa 等硬件。看到 fwd 进程不代表无线收发可用。没有给来宾配置真实外网或闪存。镜像内置的更新相关启动脚本随原启动序列运行，未手工发起升级，也未测试登录后界面。最终轮 logread.txt 第 391 行记录 S99auto_update 无法读取 /dev/mtd6，第 410 行记录 S99opkg-update 在隔离网络中连接失败。

从本机发起以下命令可在服务器重放。默认重跑指定探测及最终方案。末尾追加参数 all 可顺序重放四轮。需要服务器能下载上述 Debian 归档及索引，脚本校验包哈希。新结果在 out/replay-时间戳-进程号/，端口动态分配。已有 _work 时脚本会退出，避免覆盖。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-08 && bash out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-08 && bash out/commands.sh all'
```

- 每轮目录的 qemu.txt 为实际命令，console.log 与 observer.log 为两路原始串口，qemu.log 为 QEMU 自身输出。netstat.txt、interfaces.txt、status.txt、logread.txt 是第二路串口最后一个完整同名区块。前几轮最后采样如遇 ubus 错误，可在 observer.log 查看较早的成功采样。host-ss.txt 仅检查该轮回环端口。
- 顶层同名日志取自最终轮。run.json 记录本轮 PID、UTC 起止、转发端口及探测。summary.json 汇总四轮和原工具异常。原始日志中可包含设备运行信息，应按实验数据保管。
- 实验按轮串行运行，各轮用独立 PID 记录，结束时向本轮 QEMU 发送 SIGTERM 并等待退出。qemu.log 里的 signal 15 是受控结束。pgrep.txt 只展示匹配本任务路径的进程及服务器总计，其他作业不受影响。清理记录见 cleanup.txt。
