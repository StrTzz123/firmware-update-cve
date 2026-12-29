# B16-18 固件 QEMU 全系统仿真记录

2026-12-28，在 SSH 别名 `Tsinghua` 对应的 Linux 主机 `manakaao` 执行。这里的路径相对于服务器 `~/lab_runs/B16-18/out/`。时间戳按服务器时区 UTC+08:00 记录，客体时钟及 HTTP Date 可能显示 GMT。所有端口号都是当次记录。

## 结论

**原厂用户空间已启动到 XGUI 业务登录页。** 最终从原始样本重新构建的运行位于 `replay-dF6xe5zO/extended/`。使用 QEMU ARM virt、替代内核及内存文件系统，未运行原板引导器，未修改固件二进制。原厂 BusyBox init 拉起的 XGUI 同时绑定 IPv4 和 IPv6 的 TCP 80、UDP 5060。网页响应来自 Rapid Logic/1.1。未验证 SIP 通话、音频、实体外设和实际刷写。

最终运行在 21:37:11 至 21:39:26 之间，转发为 `127.0.0.1:45669 → 192.168.1.179:80`。客体启动后 13.78、23.42、38.06、68.58、114.09、130.61 秒的六个采样点均见 PID 202/XGUI 和上述四个套接字。每次紧接着的 `GET /` 都得到 HTTP/1.1 200，原始响应各 20,267 字节。第 989 行显示 `Starting XGUI watch dog damon...`，随后报告 /customer/core_iteration.sh 与 /customer/package_logs.sh 缺失，后两次采样仍由同一 PID 响应。观察期约两分钟，结果见 `verification.txt`。

| 运行与证据 | 本机转发至客体 TCP 80 | 结果 |
|---|---|---|
| 指定探针 `boot.json`、`boot.log`、`boot.rc` | 59647 | `armhf`，`bus_mode=none`，`ReachOK`，23.098 秒，GET / 返回 HTTP/1.0 200。273 字节含头，正文 85 字节，指向 /html/top.html |
| 首次串口 `first-boot/` | 42503 | 进入恢复分支与 shell。采集脚本在 mdev 之前缺 /dev/null，手工 curl 被重置，保留故障原文 |
| 恢复分支复测 `recovery/` | 51047 | 初始无 TCP/UDP 监听，curl 退出码 56。随后显式启动固件自带的 BusyBox httpd，PID 194 监听 TCP 80，恢复界面可用 |
| 只调整挂载 `normal/` | 51511 | XGUI 曾出现，随后退出。DHCP 改变地址，三次 curl 超时，三次 netstat 都未见持续业务监听 |
| 添加共有配置 `common/` | 58941 | DHCP 租约与转发一致，第一次采样网络尚未就绪，请求超时，此后四次根路径请求均返回 200 |
| 从头复跑 `replay-dF6xe5zO/extended/` | 45669 | 正常启动分支，未手工启动 httpd。下文给出采样与原始记录 |

探针还配置了 `40261 → 443` 和 `38643 → 8080`。这两个映射只表示转发规则。最终运行只转发 TCP 80，UDP 5060 仅由客体 netstat 观察，未发送 SIP 流量。自建 VM 使用 `restrict=on`，转发仅绑定服务器 127.0.0.1。

## 样本、内核和目录

- 样本为 13,265,444 字节，SHA-256 为 `44fc106f6b07478d4a945807d915bcafdcf85c3563f9e405f373db084acb60fe`。配置字段 Model Info 和 Phone Model 都是 C220。产品版本取自 `/customer/buildprop.txt`，客体 `prop_get` 读回 `2.12.23.5.1`。没有假设具体硬件 PID。
- `binwalk.txt` 显示 uImage 位于 384，载荷从 448 起长 5,278,684 字节。按实际 XZ 流解出 Linux 4.9.84，在解压内核偏移 3,360,900 取 gzip 得到 7,334,400 字节的 newc。原始 580 项见 `initramfs-list.txt`。宿主解包不创建设备节点，给 QEMU 的 cpio 保留原始 dev/console。
- 两个 XZ SquashFS 从 5,279,132 和 7,797,284 开始，依照 `/etc/init.d/sigmastar_init.sh` 放在 /customer 和 /app。完整清单以及 BusyBox、XGUI、post、xprop_srv 和两个 CGI 的 file、readelf -h/-A/-d 输出见 `layout.txt`。XGUI 是 32 位小端 ARMv7 EABI5 硬浮点程序，解释器为 `/lib/ld-uClibc.so.0`。探针的 libc 字段同时列出 glibc、uClibc，实际库链接见清单。
- 自建 VM 使用 QEMU 10.2.1、TCG、virt,highmem=off、Cortex-A15、512 MiB 和 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，加载同版本 virtio 网卡与随机数模块。版本、关键文件散列在 `environment.txt`。所有固件程序均只在客体内运行。每轮具体 argv、PID、curl 命令和退出码见各目录 `run.txt`。

## 原厂启动路径与适配依据

1. 指定脚本执行完即关闭自身 VM。其 `/usr/sbin/httpd` 是 BusyBox 软链接，响应正文与 `/webroot/index.html` 按字节一致。后续串口与 curl 来自单独的 QEMU 全系统运行。
2. `lab-init.sh` 加载 virtio 模块、建立网络并交给 `/sbin/init`。原版 rcS 调用 sigmastar_init。日志 `recovery/console.log` 第 202、206 行有 `mounting mtd:userdata on /userdata failed: No such device` 和 `mounting /dev/mtdblock6 on /customer failed: No such device`。固件转入 system_recovery.sh，随后有 `main: gpio_init failed`。第 282 行才手工运行 `/usr/sbin/httpd -f -p 80 -h /webroot`。该轮 BusyBox 不接受 ps w，netstat 仍可用，后续改用 ps。
3. `normal-mounts.diff` 展示客体覆盖层全部挂载改动。将两分区预置进 initramfs，使用 /customer/userdata 初始化内存中的 /userdata。原厂 fv_0_boot.sh → base_srv.sh、网络和产品初始化 → x_app_init.sh → XGUI、xui_damon.sh 得以运行。
4. 此时 Flash 控制区仍不可用。日志 `normal/console.log` 第 234、514–527、613 行依次显示 `Unable to open '/usr/script/productprop.txt'`、`Failed to obtain the resolution from getPhoneRatioValue`、`Screen Init spiCs -1 spiCmdData -1 spiRst -1` 和 PID 202 的 core 文件名。只记录到退出和这些伴随错误，未确定唯一崩溃原因。DHCP 还把 eth0 从 192.168.1.179 改到了 192.168.1.15，影响原来的转发。
5. 最后两轮取固件全部 10 份数字编号的 productprop 配置中完全相同的 13 行，预置为客体 `/usr/script/productprop.txt`。内容见 `shared-productprop.txt`，包括 132×64 和 LCD SPI 0、3、4。将 QEMU DHCP 起始地址设为脚本自用的 192.168.1.179。原厂 xprop_srv 建立本地 property_service，udhcpc 获得相同地址。XGUI 以 callManager 名称运行，未替换程序或添加外部 Web 服务。

## Web 与升级兼容性边界

- 业务服务的 `GET /` 返回标题为 Login 的页面。对该页引用的 `GET /comm.js` 得到 200，去除 HTTP 分块后共 41,877 字节。与固件 /customer/romfs/html_simp/comm.js 的 1,394 行相比，仅第 8 行的 lineKeyStartNum 模板被替换为 0。比对见 `body-checks.txt`。
- 恢复界面的 `GET /`、`GET /html/top.html`、`GET /html/upgrade.html` 与首页 frame 引用的 `GET /cgi-bin/webconfig?page=status` 均返回 200。最后一项返回 Upgrade Software 表单。恢复页与正常业务登录页对应不同进程。正常业务资源中另有 `/customer/romfs/html_simp/upgrade.htm`，仅凭该文件不能确认在线接口可用。
- 仅做本地 GET，未登录、上传、提交升级、写 Flash 或测试重启后持久化。原板 4.9.84 模块在 6.1 内核出现 `invalid module format`，另有 `ota_OpenFlashCtrl failed`、`Cannot access MTD device /dev/mtd1`、GPIO、PWM、/dev/mi/ai 和 /dev/mi/ao 缺失等记录。需要真实或等价的板级设备才能验证相关功能。

## 文件与复现

- 顶层 `console.log`、`netstat.txt`、`host-ss.txt`、`probes.txt` 与最后一次运行对应。串口含内核、进程、地址、路由、挂载和套接字采样。每个子目录的 `*.http` 保留 curl -i --raw 原始输出，`*.err` 保存 stderr，空响应要结合退出码解读。HTTP 头按要求原样保留，仅供本地使用。QEMU 受控结束时 stderr 的 signal 15 是采集器停止 VM 的记录。
- 从本机复现最终业务启动可执行下列命令。省略 `--app-only` 会顺序执行指定探针、恢复分支、挂载调整、共有配置和延长观察。复跑写入新的 `out/replay-*` 子目录，端口动态分配，结束清理本轮工作目录。首次采集故障单独归档，不重复引入该错误。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B16-18 && bash out/commands.sh --app-only'
```

本次在清理首次工作目录后，实际执行了上述 `--app-only` 命令。复跑的文件清单和环境散列与首次一致，脚本退出码为 0。各轮按顺序执行，本任务一次只有一台虚拟机。结束时 `sha256sum -c` 校验通过，`_work/` 已移除，`pgrep -a qemu-system` 和转发端口检查均无本任务残留。记录见 `cleanup.txt`。
