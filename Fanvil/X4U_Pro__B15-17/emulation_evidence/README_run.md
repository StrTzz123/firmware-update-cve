# B15-17 固件启动记录

在 Tsinghua 上完成，服务器日期 2026-12-28，时区 UTC+8。工作目录为 `~/lab_runs/B15-17`，下文的文件名相对 `out/`。主要结论见 `native/`。所有服务器转发端口都是运行时分配的临时端口，测试结束即关闭。

## 最终结果

用 QEMU ARM virt、内核 6.1.0-50-armmp、原厂三个文件系统的内容和虚拟帧缓冲启动到了原厂应用层。原厂 `/sbin/init` 是 PID 1，`rcS` 输出 `--------rc init done---------`。由原厂脚本启动的 `XGUI`（进程名 `callManager`）提供登录页面。此轮没有手工启动 httpd。

- `native/console.log` 保存整个串口。第 154 行注册 fb0，第 379 行完成 rc 初始化，第 526 行经 DHCP 获得 `192.168.1.15`。可见 xprop_srv、dbus-daemon、user_logd、xui_damon.sh 和 udhcpc。
- `native/host_ss.txt` 记录宿主监听 `127.0.0.1:55637`，转发至来宾 `192.168.1.15:80`。仅转发 TCP 80，使用 QEMU user 网络及 `restrict=on`。来宾另有 UDP 5060，未转发或发包验证。
- 来宾启动后 26.64、45.80 和 136.26 秒均观察到同一 PID 319 的 XGUI 在 IPv4、IPv6 上监听 TCP 80 和 UDP 5060。串口第 6589 行记录看门狗启动，最后一次采样及 HTTP 复测在此之后。
- 原始进程、网络和监听记录见 `native/state_{early,stock,final}.txt` 和 `native/netstat_{early,stock,final}.txt`。串口有并行设备日志，`native/listeners.txt` 只摘出表头及 TCP、UDP 记录。QEMU 参数、退出状态和标准错误见同目录的 `qemu.command`、`run.log`、`qemu.log`。

## 原厂 Web 兼容性

只对本机转发端口发出只读 GET。未登录、未提交表单、未上传镜像、未执行刷写或通过 Web 重启。未验证 SIP 通话、真实屏幕、音频或断电持久性。

| GET / 的客户端参数 | 结果 |
| --- | --- |
| curl 默认 HTTP/1.1 | 状态行 200，随后 curl 退出 56。响应头声明 chunked，带 `--raw` 的响应正文直接以 HTML 的 `<` 开始。不能把状态行当作读取成功。 |
| `--http1.1 -H 'Connection: close'` | 200，curl 退出 0，登录页含 `<title>Login</title>` 和结束标签，正文 19,794 字节。 |
| `--http1.0 -H 'Connection: close'` | 200，curl 退出 0，完整登录页，正文 19,796 字节。 |

原始报错为 `curl: (56) chunk hex-length char not a hex digit: 0x3c`。对比结果仅适用于这个仿真环境和记录中的 curl 版本。登录页引用的 `/style.css`、`/comm.js`、`/xmlUtil.js` 和 `/cookieUtil.js` 以 HTTP/1.1 加 Connection close 请求，保留页面原有版本查询串。两轮均得到 HTTP 200，四份 gzip 正文均可解压，且与 /customer/romfs/html_simp 下对应的 .gz 文件逐字节相同。

`native/http/` 保存逐次 curl 标准输出（.http，含响应头）、标准错误和退出码。部分资源是 gzip 二进制。协议差异见 `native/mid_compat_probes.txt` 和 `native/end_compat_probes.txt`，汇总见同前缀的 `compat_summary.json` 和 `native/checks.txt`。带 `--raw` 的请求见 `native/{early_,final_}probes.txt` 和 `native/probes.txt`，失败时只保留 curl 实际收到的内容。

## 分区和架构

`scan.txt`、`layout.txt` 和三份 `*.list` 记录 binwalk、unsquashfs 列表和主要 ELF 头。三个分区解包退出码均为 0，见 `*.unpack.log`。样本为 x4upro，产品号 6903，`buildprop.txt` 标示版本 2.12.26.4。BusyBox、XGUI、post、xprop_srv 与两个 CGI 均为 32 位小端 ARM EABI5，ARMv7 硬浮点，动态解释器为 `/lib/ld-linux-armhf.so.3`。

| 十进制偏移 | 内容 | 本次用途 |
| ---: | --- | --- |
| 372 | ARM uImage，载入和入口地址 0x20008000 | 保留镜像信息。QEMU virt 使用服务器已有的通用 ARM 内核。 |
| 2404564 | SquashFS，780 inodes | 根目录，含 BusyBox、XGUI 和 /webroot |
| 23720148 | SquashFS，147 inodes | /config，含 4.9.84 模块和 fbdev.ini |
| 30773780 | SquashFS，554 inodes | /customer，含启动脚本、默认用户数据和 romfs/html_simp |

`init_chain.txt` 保存启动链相关原文。使用 `cp -a` 预置 /config 和 /customer，并将 /customer/userdata 的默认内容复制到内存中的 /userdata。自制 initramfs 的 /init 挂载 devtmpfs、加载匹配的 virtio 模块，启动只读采样脚本，随后 exec 原厂 init。原厂链路为 inittab → rcS → sigmastar_init.sh → fv_0_boot.sh → x_app_init.sh → XGUI。未改写固件二进制文件或原厂脚本。

## 各轮记录与限制

1. **指定工具**。先从 `~/IotAgentQemu` 调用 `emu_boot_probe.py`，参数为 `--rootfs ~/lab_runs/B15-17/_work/rootfs --probe "GET /" --json ~/lab_runs/B15-17/out/boot.json`。结果 `ReachOK`，25.585 秒，armhf、glibc，`/usr/sbin/httpd` 指向 BusyBox。127.0.0.1:50995 → TCP 80，HTTP 200，正文 85 字节，与 /webroot/index.html 一致，指向 /html/top.html。`boot.json`、`boot.log`、`boot.exit` 为原始输出。40155 → 443 和 47825 → 8080 仅是转发配置，未证实来宾有相应服务。工具自行结束虚拟机。
2. **无帧缓冲对照**。顶层 `console.log`、`state_stock.txt`、`netstat_stock.txt` 显示原厂 rc 完成，随后报 `Failed to open dev : /dev/fb0`，约 33.55 秒时没有应用监听。采样脚本将 eth0 调整到启动脚本预设的 192.168.1.179，补启固件内的 `/usr/sbin/httpd -f -p 80 -h /webroot`。顶层 `netstat.txt` 为 PID 482 的 httpd，`host_ss.txt` 为 127.0.0.1:51403。仅该轮手动补启。
3. **首次配置 simplefb**。`fb_v1/console.log` 报 `No memory resource`、`failed with error -22`。来宾 28.00 秒时短暂出现 XGUI 的 TCP 80 和 UDP 5060，46.81 秒和 67.21 秒时均已消失。该轮未发 HTTP 请求。
4. **修正设备树**。基于 QEMU 生成的 DTB，在 /chosen 补全地址和长度单元及 ranges，在来宾内存 0x5fe00000 处预留 2 MiB，按 fbdev.ini 的 240×320 配置 32 位 simple-framebuffer，stride 960。见 `add_simplefb.py`。内核注册 /dev/fb0，`framebuffer/` 里 28.23、47.24、67.69 秒三次观察均可见同一个 XGUI，127.0.0.1:43657。完整 HTTP 对照保存在 `framebuffer/http/{http10,http11close,default}.*`。延长观察的最后一轮见 `native/`。
5. **仍缺少的硬件**。在 `native/console.log` 第 201–210 行可查 `mount: mounting ubi0:userdata on /userdata failed: No such device`、mtdblock9、mtdblock11 及 overlayfs 挂载错误。后续 `invalid module format` 对应原厂 4.9.84 与 6.1.0-50-armmp 的模块版本冲突。还有 GPIO、SPI、/dev/mi/ai、/dev/mi/gfx 和 FBIO_WAITFORVSYNC 错误。simplefb 只提供通用帧缓冲。内存目录允许应用继续启动，未复现板载闪存分区、厂商图形加速或音频链路。此结果覆盖原厂用户空间和 Web 首屏，无法据此确认整机硬件和固件升级兼容性。

## 升级页的适用范围

顶层 `probes.txt`、`http/`、`http_summary.json`、`http_checks.txt` 是 BusyBox 对照服务的结果。以下均为 GET。

| 地址 | HTTP | 正文与含义 |
| --- | --- | --- |
| / | 200 | 85 字节，HTML meta refresh |
| /html/top.html、/html/navi_gen.html | 200 | 942、578 字节，框架页和导航 |
| /html/upgrade.html | 200 | 5,479 字节，升级表单模板 |
| /cgi-bin/webconfig?page=status、/cgi-bin/webconfig?page=upgrade | 200 | 各 5,618 字节，正文相同，包含升级模板及未替换的 `$upgrade/activename$` |

CGI 响应中有 LF 与 CRLF 混合换行。最初 `run.log` 按纯 CRLF 解析所得 5,525 字节有误。复核时按首个空行切分，正确计数及 SHA-256 见 `http_checks.txt`。原始响应未变。这些页面属于 /webroot 下的独立界面，不能证明 XGUI 登录后的升级功能可用。仅从表单可见 `/cgi-bin/ota-upgrade-cgi`，未向其发请求。

## 复现与清理

```bash
# 只复现最终原厂应用启动，自动记录并关闭
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-17/out/commands.sh --native'
# 按顺序复现指定工具、对照和原厂启动各轮
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-17/out/commands.sh'
```

脚本依赖同一服务器的 iotverify 环境、QEMU、libfdt.so.1、`~/datasets/kernels/arm_virt` 及原工具。重跑使用新的 `out/replay-*`，保留本次证据，端口和 PID 会变化。本次按阶段执行，随后将命令整理为重放脚本，已检查语法。各轮先后运行，`run_virt.py` 只终止自己启动的 QEMU，`qemu.log` 中的 signal 15 是测试收尾。临时目录、缓存、DTB 和 initramfs 只在本任务的 `_work/` 创建。结束已移除 `_work/`，并以 `pgrep -a qemu-system` 核对，没有本任务的 VM 残留。其他任务的虚拟机未操作。见 `qemu_final.txt`、`integrity.txt`、`sample.sha256` 和 `end.txt`。
