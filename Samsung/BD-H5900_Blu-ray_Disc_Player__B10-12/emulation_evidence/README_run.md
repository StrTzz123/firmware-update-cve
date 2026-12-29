# B10-12 固件 QEMU 全系统仿真

**已启动固件的部分用户空间，主程序未启动。** 用通用 ARM 内核和补充启动配置，固件自带的 `/sbin/init` 进入运行级别 3，`ipcd`、`netinfd`、`dialserver` 可运行。DIAL 设备描述返回 HTTP 200，可以用来测试设备描述解析。没有观察到管理首页或升级界面，未执行升级操作。

记录来自 Tsinghua 远程 Linux 主机。原始运行时间为服务器当地 2026-12-29 04:38:03 至 04:45:51（UTC+8），目录为 `~/lab_runs/B10-12/`。以下端口来自首次成功运行，转发已随 VM 关闭。

## 样本与解包

- `sample.fw` 为 108721188 字节的 ZIP，SHA-256 为 `2b97ed6753dc506d2b87f3a7a1b725ce4cc3186fa30207d368fdc3d52dc2960b`。7-Zip 解出单个 `B-HM60BSPWWB-1016.3.RUF`，尾部标注 MT8560 和 SAMSUNG_2K13。
- 以下偏移都相对 RUF 起点。uImage 在 `0x68210`，ARM zImage 在 `0x68250`，长度 1531716 字节。内核解压后版本为 Linux 2.6.35，其内嵌 newc 仅列出 `/dev`、`/dev/console`、`/root` 和结束标记。
- `0x3c5bf0`（3955696）处为 SquashFS 4.0，小端，gzip。unsquashfs 返回 0，解得 2043 个普通文件、260 个目录、78 个符号链接，根下有 bin、sbin、lib、usr、res，缺少 /etc。完整原始清单、file、readelf -h/-A/-d 及启动脚本见 `layout.txt`，另有 `binwalk.txt`、`unsquashfs.log`、`files.txt` 和 `symlinks.txt`。
- `/usr/local/bin/bdpprog` 和 `dialserver` 均为 ELF32 ARM 小端 EABI5，ARMv6KZ，解释器 `/lib/ld-linux.so.3`，glibc 2.12.2。架构识别为 armel。

## 启动过程与失败证据

1. 在 `~/IotAgentQemu` 下先执行用户给出的 `emu_boot_probe.py --rootfs ... --probe "GET /" --json ...`。脚本返回 1，`outcome=NoWebDaemon`，`web_daemon` 为空，`supported_by_substrate=true`。该分支尚未启动 VM 或分配 host_port，未发出 HTTP 请求。它提前退出，只向标准输出打印 JSON，故将 `boot.log` 逐字节复制为 `boot.json`。手工仿真结果另存 `manual.json`。
2. 用 QEMU 10.2.1、virt、Cortex-A15 单独引导原厂 zImage，观察 12 秒。串口文件 `console.vendor.log` 为 0 字节，timeout 返回 124，终止消息见 `qemu.vendor.stderr`。QEMU 机型列表中未找到 MT8560。原板内存映射、串口和通用 virt 的差异可能影响启动，空串口无法定位原厂内核的具体停点。
3. 使用 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 及匹配模块、TCG、2 个 Cortex-A15 vCPU、1024 MiB RAM。把全部解包内容用 newc 打包，另加 `guest-init` 和设备节点元数据。引导脚本挂载 devtmpfs、proc、sysfs、devpts 后 exec 固件的 `/sbin/init`。不提供 inittab 的对照启动在 `console.init.log` 第 194–196 行显示 `INIT: No inittab file found` 和 `Enter runlevel:`，22 秒后主动超时。
4. 在额外的 initramfs 目录中加入最小 inittab、hosts、passwd、group 及 `guest-rc`。固件 SysV init 2.88 作为 PID 1 进入级别 3，运行实验脚本。脚本加载 virtio 模块，设定 `eth0=10.0.2.15/24`，启动指定固件程序。启动顺序是实验选取的，未恢复原板完整启动链。客机内的 BusyBox 是从 Debian 下载并仅解包到工作目录的静态 armel 包，未在主机安装。工具散列见 `tools.sha256`。
5. `console.log` 第 241–242、311–312 行显示 `libaacs.so => not found`、`libbdplus.so => not found`，实际启动报 `error while loading shared libraries: libaacs.so: cannot open shared object file: No such file or directory`，`bdpprog` 退出码 127。两个链接指向 `/mnt/rootfs_enc_it/usr/local/lib/`，提取的文件树中没有目标。主程序在动态加载阶段即停止。未替换这两个库，也未验证原板驱动或后续业务逻辑。
6. `netinfd` 与原厂 `run_dialserver.sh` 最初均在 `kmem_init` 触发 `fd_kmem != -1` 断言，退出码 134。第 375 行开始，仅在客机的 /dev 中创建 256 MiB 稀疏普通文件作为 /dev/kmem 占位，不映射真实内存。随后 netinfd 开始监听，dialserver 继续报 `can not open file /misc/dial_setting.inf`，退出码 1。
7. 第 429 行开始，在客机内创建该文件并写入测试 UUID 字符串。固件记录 `the setting count is : 0`，随后使用了不同的 UUID。只能确认文件存在后启动成功，不能认定该配置格式生效。响应 XML 中 friendlyName、modelName 为空。没有改写固件程序或用其他 Web 服务代替它。

## 端口、请求与响应

QEMU 使用受限用户网络 `restrict=on,ipv6=off`，主机转发只绑定服务器 127.0.0.1。客机用 BusyBox netstat 和 /proc/net 表记录端口，通过套接字 inode 与客机进程 fd 关联确认进程归属。主机 ss 仅查看本次转发端口。所有请求由远端主机上的 curl 发出。

| 客机地址 | 进程及首次成功运行的证据 | 主机回环端口 | HTTP 结果 |
| --- | --- | --- | --- |
| 10.0.2.15:80/TCP | 未监听，只有 QEMU 转发 | 59691 | GET / 被重置，curl 56，0 字节 |
| 0.0.0.0:4096/TCP | dialserver，PID 193，inode 1341 | 38707 | GET / 与 GET /dd.xml 均返回 404 |
| 0.0.0.0:35633/TCP | dialserver，PID 193，inode 1343 | 48671 | GET / 返回 404，GET /dd.xml 返回 200，含响应头共 523 字节 |
| 239.255.255.250:1900/UDP | dialserver，inode 1344，SSDP | 未转发 | 只观察到组播套接字 |
| 127.0.0.1:58530/TCP | ipcd，PID 121，inode 10765 | 未转发 | 只在客机回环监听 |
| 127.0.0.1:55050/TCP | netinfd，PID 167，inode 10862 | 未转发 | 只在客机回环监听 |

`GET /dd.xml` 返回的设备类型为 `urn:schemas-upnp-org:device:tvdevice:1`，响应头为 `Application-URL: http://10.0.2.15:4096/apps/`。这里只记录服务公布的地址，未对 /apps/ 执行应用操作。根路径的 404 是有效 HTTP 响应，不能据此判定存在管理页面。

## 证据与复现

- `console.log` 保存完整串口，含内核、进程、动态库、/proc 表及 fd 信息。第 456–491 行为成功后的首组监听记录，末尾还有探测后的快照。`netstat.txt` 从串口按原字节截取，`host-ss.txt` 和 `usernet.txt` 为宿主机监听和 QEMU 映射。
- `probes.txt` 包含 curl 命令、诊断、响应及退出码。各 `get-*.http` 和 `get-*.curl` 分别保留 curl 标准输出与标准错误。`get-80-root.http` 为空符合实际结果。`run.log` 含命令、时间、VM PID 及回收状态。QEMU 最后的 signal 15 由实验脚本主动发出。
- `attempt1/` 保留第一轮 BusyBox 不支持 netstat -p 的报错及 80 端口的请求。`attempt2/` 保留修正参数、添加临时文件后仍缺少 DIAL 配置的日志。顶层为包含全部阶段的成功运行，复跑另存目录。
- 使用以下命令在同一服务器重跑。默认执行解包、原工具、原内核、无 inittab 对照和最终实验。若还需重复中间两次失败实验，在远端 bash 前加 `ALL_TRIALS=1`。每次使用新的 `out/replay-*`，端口从当次 `manual.json` 读取。脚本依赖同目录下的 `pack.sh`、`guest-init`、`guest-rc`、`run_vm.py` 以及服务器上已有的内核、工具和网络可下载的固定版本 BusyBox。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-12/out/commands.sh'
```

## 复跑与清理确认

从空白工作区执行 `bash out/commands.sh`，复跑日志位于 `replay-20261229-044551-56299/`。服务器时间 04:45:51 至 04:47:40。自动工具结果、原厂串口现象、init 停点、主程序加载错误及补配置后各 HTTP 状态均重现。设备描述端口改为 TCP 41475，宿主 59997 转发到该端口。宿主 52249 转发到 4096，49525 转发到 80。两次描述 XML 都能解析，设备类型和 Application-URL 相同，UDN 随运行变化。做兼容性测试时需读取当次端口和设备标识。

`verify.py` 对照两次运行的原始串口、netstat、ss、HTTP 字节、XML 和样本哈希，结果见 `verify.txt`。可在实验目录运行 `python out/verify.py out/replay-20261229-044551-56299` 复核。

所有本次 VM 均串行运行。原内核和无 inittab 的两次对照由 timeout 回收，其余各轮由 `run_vm.py` 在 finally 中终止并等待退出。两次运行前后样本 SHA-256 一致，`_work/` 已删除。每轮的 `qemu.before.txt`、`qemu.after.txt` 来源于 `pgrep -a qemu-system`。最后复查见 `cleanup.txt` 和 `qemu.final.txt`，无 B10-12 实例残留。共享主机上其他任务的 QEMU 进程未作处理。
