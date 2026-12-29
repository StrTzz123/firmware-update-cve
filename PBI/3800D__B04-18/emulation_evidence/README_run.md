# B04-18 固件 QEMU 运行记录

**结论为部分启动。** 设备原厂内核未引导成功。使用 R2D 兼容的 SH4 Linux 内核和临时根文件系统后，原厂 Apache 1.3.39 在来宾中运行，首页和中英文升级页面可读。首页加载过程中请求的菜单 CGI 返回 401。两套业务主程序均在硬件相关报错后退出，无法据此确认登录后的 Web 功能、硬件控制或升级写入流程可用。

实验在 `ssh -o BatchMode=yes Tsinghua` 对应的 Linux 主机 `manakaao` 上执行。基目录为 `~/lab_runs/B04-18/`，本文路径相对 `out/`。主轮串口和 HTTP 证据保存在本层，时间为 2026-12-28 16:16:07 至 16:16:34 UTC。来宾时钟从 1970 年起算，原始响应中的 Date 和 Apache 日志按原样保存。运行的绝对时间以 `result.json` 为准。

## 运行结果

| 范围 | 实测 | 证据 |
|---|---|---|
| 指定工具 | 返回码 1，`UnsupportedArch`，没有创建 VM 或分配端口 | `help.txt`、`boot.log`、`boot.json`、`boot.exit` |
| 原厂内核 | 两份 uImage 各试三种载入方式，两路串口均无输出 | `kernel.txt`、`mtree.txt`、`target.*`、`3800D.*` |
| 替代内核 | Linux 5.15.18 到达 /init，两套来宾均完成关机 | `console.log`、`secondary/console.log` |
| target.tgz | Apache 配置检查通过，父进程与 5 个 nobody 子进程可见。CB7102.bin 初始化失败 | `main.log`、`apache.log`、`netstat.txt`、`result.json` |
| 3800D.tgz | 5200p.bin 退出码 139，取样时未看到 TCP/UDP 监听，未配置转发 | `secondary/main.log`、`secondary/netstat.txt`、`secondary/result.json` |

## HTTP 与监听

来宾 `eth0` 为 `10.10.70.48/24`，`lo` 为 `127.0.0.1`。来宾 `netstat -lntu` 仅见 `0.0.0.0:80/tcp LISTEN`，主程序运行前、退出后以及 HTTP 探测后均有记录。宿主 `ss -lntp` 验证 QEMU PID 3021772 在 `127.0.0.1:60403` 监听并转发到来宾 `10.10.70.48:80`，仅在测试期间有效。使用 QEMU 用户态网络、`restrict=on` 和 RTL8139，无宿主磁盘直通。详见 `interfaces.txt`、`host-ss.txt`、`qemu.command` 和 `console.log`。

每次请求都由服务器上的 curl 直连本机回环端口，使用 HTTP/1.1、Host 192.168.0.1 和 Connection close。命令见 `curl.command`，响应保留状态行、头部、空行与原始正文，标准错误单独保存。前六项的响应正文已逐字节对照 sample.fw 内的源文件。最后一项保留分块传输编码，未传凭据。

| GET 路径 | 状态 | 正文对照 | 原始响应 |
|---|---|---|---|
| `/` | 200 | index.html，389 字节，一致 | `probes.txt` |
| `/blank.html` | 200 | 509 字节，一致 | `blank.txt` |
| `/js/blank.js` | 200 | 2494 字节，一致 | `blank-js.txt` |
| `/upgrade.html` | 200 | 3843 字节，一致 | `upgrade.txt` |
| `/js/upgrade.js` | 200 | 3678 字节，一致 | `upgrade-js.txt` |
| `/chi/upgrade.html` | 200 | 3807 字节，一致 | `chi-upgrade.txt` |
| `/cgi-bin/top_menu0.cgi?cur_time=1798474577370` | 401 | WWW-Authenticate 为 Basic | `top-menu.txt` |

首页使用框架载入 blank.html，该页引用的 js/blank.js 会请求菜单 CGI，正常情况下再根据 XML 选择语言。此次只确认收到认证质询，无法确认 CGI 是否进入业务逻辑。升级页按静态文件单独读取。未进行登录、上传、提交升级或写入闪存，未运行升级脚本。配置里出现的其他服务不计入实测端口。

## 解包和原厂启动

1. `sample.fw` 为 17,085,525 字节 ZIP，含两份 tgz 和三份文档。分别解压至 `_work/current/{target,3800D}/target/`，避免同名路径覆盖。target.tgz 提供 config/rcS、Apache、CGI、CB7102.bin 及 FPGA 数据，3800D.tgz 提供 5200p.bin、另一份内核、testmmap.ko 及 FPGA 数据。没有完整的 /bin、基础运行库和 init。对两份内核中 gzip 压缩的 newc 归档进行检查，分别发现一个 512 字节归档，仅含 /dev、/dev/console 和 /root。见 `layout.txt` 和 `builtin-initramfs.txt`。
2. `file` 与 `readelf -h` 均指向 ELF32、小端 Renesas SuperH（标志 0x9，SH4），动态解释器为 /lib/ld-linux.so.2。架构据此选用 qemu-system-sh4。指定工具在 ~/IotAgentQemu 运行，输入含 Web 和 rcS 的 `_work/current/target/target`。工具报告 arch=unknown、supported_by_substrate=false，提前返回，未到写入 --json 的代码分支。`boot.json` 为原始标准输出 `boot.log` 的逐字节副本。手工仿真的端口和响应在 `result.json`。
3. 两份内核均标识 Linux 2.6.23.17_stm23_A26-pdk7105，分别为 #291、#1，编译目标为 STMicroelectronics PDK7105。当前 QEMU 10.2.1 的 SH4 机器列表只有 none 和 r2d。先用 -kernel 传入原始 vmlinux.ub，再剥除 64 字节 uImage 头并用 gzip 解压，分别测试 R2D 默认载入位置加 0x1000 的入口、以及按镜像指定地址载入。原始 uImage 的装载地址为 0x80800000，入口为 0x80801000。选项见 `original.sh`，不接网卡或磁盘。
4. 默认位置的 `*.raw.trace` 显示从 0xac801000 执行，随后分别跳至 0x80c48c40 或 0x80bc65a0 并读到 0x0000，最后出现在 0x00000100。按物理地址 0x00800000 载入、PC 设为 0x80801000 时，`*.fixed.trace` 可见入口指令和清零循环。诊断跟踪各保留前 8192 字节，双串口文件未截断。各次退出码均为 0，但未出现内核启动标志。R2D 监视器 `info mtree` 显示 0x00000000 至 0x00ffffff 为 flash，SDRAM 位于 0x0c000000 至 0x0fffffff。载入位置与 RAM 布局、外设型号存在差异，推断原厂内核在正常串口输出之前便异常停止。现有证据不能定位到具体源码行。

## 替代内核和硬件边界

- 复用工作目录里已有的 TuxBoot SH4 zImage、Debian SH4 BusyBox 和动态库包，校验后在 `runtime/` 留一份离线复现所需文件。来源记录和哈希见 `packages.urls`、`packages.sha256`、`packages-check.txt`。无需在服务器上安装软件。来宾使用 64 MiB RAM、TCG、ttySC1 和 gzip/newc initramfs。串口 0 单独记录于 `scif0.log`，内核和用户态在 `console.log`，模拟器警告在 `qemu.log`。
- 根据 rcS 布局编写最小 /init，设置 /proc、/sys、/dev、/var 和网络，按顺序启动原厂 httpd 与主程序。保留 Apache 的原始配置、目录和文件权限，在来宾内恢复 tar 记录的 99:99 所有权并移除过期 httpd.pid。未修改厂商 ELF。构建时 cmp 对比关键文件，来宾再计算 SHA-256，见 `guest-files.sha256`、`check.txt`。未模拟完整的厂商 init、udev、ST 驱动或板载 FPGA。包内缺少 rcS 引用的 vsftpd、telnetd 及 load_modules.sh，snmpd 启动行已注释，均未另行启动。
- `tux-01/` 和 `tux-02/` 记录前两次试验。内核报 `Initramfs unpacking failed: write error`，根文件系统为 22624 KiB 的 tmpfs，解包后缺失部分 Web 目录。首次 Apache 报无法打开 error_log，curl 报连接重置。BusyBox 不支持 netstat 的 -p 选项。第二次临时创建日志目录后 HTTP 返回 403。改用 `rootfstype=ramfs` 和 `netstat -lntu` 后，`tux-03/` 首次得到与固件一致的首页。正式运行无需额外创建 Apache 日志目录。
- CB7102.bin 输出 `Unable to find stsys device !`、`The dev path enviroment variable is not defined: STBUFFER_IOCTL_DEV_PATH` 和 `SYS_Init(): **ERROR** !!! Unable to initialize stbuffer memory manager, go out !!!`。虽然返回码为 0，进程已退出。来宾缺少 ST 设备接口和对应模块环境。QEMU 另有 SH7750 寄存器读取被忽略的警告，未据此推断具体故障指令。
- 为 3800D.tgz 单独构建来宾，仅放入该包的主程序、版本和 FPGA 数据及通用运行库。5200p.bin 报 stsys 不可用、STPIO_IOCTL_DEV_PATH、STEVT_IOCTL_DEV_PATH、STI2C_IOCTL_DEV_PATH 未定义及 Bad file descriptor，随后返回 139（通常对应 SIGSEGV）。日志不足以确定退出的精确原因。该包不带 Apache，未混入另一套 Web 文件。

## 复现和校验

在具有相同 SSH 配置的客户端运行以下命令。脚本在服务器上重新解包、使用指定探针、串行测试两份原厂内核、记录 R2D 内存映射，然后依次启动 3800D 与 target 来宾，执行本机 GET、关机、检查证据和清理。每次写入新的 `out/replay-<UTC时间>-<PID>/`，动态分配回环端口。工作目录已存在时脚本退出，避免覆盖其他运行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-18/out/commands.sh'
```

- 已在清空 _work 后复跑，见 `replay-20261228T161731Z-3808814/`。第二轮本机端口为 47385，HTTP 状态、六个静态文件的字节对照、两份主程序的错误和退出码均与主轮相符。两轮各有 `check.txt`，其中的 OK 表示该项与记录的现象一致，包括预期的失败现象。
- 脚本分工见 `inventory.sh`（解包清单、ELF 和内核）、`original.sh`（原厂内核）、`build.sh` 与 `guest-init`（构建来宾和启动流程）、`run.py`（进程、串口、网络和 HTTP）及 `check.py`（对照 ZIP 与原始证据）。`qemu.command` 及 `curl.command` 存放测试当时的参数。由于临时镜像已删除且端口已关闭，复现应使用 `commands.sh`。
- 完成后已核对 `pgrep -a qemu-system` 和两轮端口，见 `pgrep-after.txt`、`host-ss-after.txt` 和 `cleanup.txt`。其他任务的 QEMU 仅保留 PID 与进程名，未干预。本任务各来宾串行运行，所有本次启动的 QEMU 均已退出，_work 已删除。sample.fw 的 SHA-256 运行前后均为 `9703b6f9994c8581f798da52147f29d22dcb6f5293685b581b858078bd2ec3e5`。
- 目录原先已有未完成的尝试，已在 `previous/` 保存原记录。原有 `attempt-*` 和 `download-notes.txt` 也属于早期记录。本轮使用 runtime 里校验通过的 zImage，未采用早期 mkroot 启动方案。

