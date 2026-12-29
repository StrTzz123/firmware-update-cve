## 输入和工具

- 在清华服务器 `manakaao` 的 `~/lab_runs/B04-18/` 内运行，时间以 UTC 为准。见 `environment.txt`、`sample.sha256` 和 `help.txt`。
- `sample.fw` 是 ZIP 升级包。目录、两份 tar 的权限及清单、ELF 头、依赖、rcS 和 Apache 部分配置见 `layout.txt`。其中 `target.tgz` 含 HTTP 服务、CGI、`config/rcS` 和 `CB7102.bin`，`3800D.tgz` 含另一份内核、`5200p.bin`、模块和 FPGA 数据。均按独立目录解包，未执行升级脚本。
- 主程序、HTTP 服务均为 ELF32 小端 Renesas SuperH，标志为 SH4，动态解释器是 `/lib/ld-linux.so.2`。两份升级包均未提供完整根目录。检查内核中的 gzip/newc 数据，只发现 512 字节的初始文件系统，内含 /dev、/dev/console 和 /root，详见 `builtin-initramfs.txt`。
- 按要求先从 `~/IotAgentQemu` 运行指定工具。以含 rcS 和 Web 目录的 `_work/target/target` 作为最接近 rootfs 的目录。工具退出 1，输出 `arch=unknown`、`supported_by_substrate=false` 和 `UnsupportedArch`，在创建虚拟机前退出，未生成 host_port 和响应。工具在该分支未写 --json，`boot.json` 是原样复制的 `boot.log`，不代表后续手工启动结果。

## 原厂内核

两份 uImage 中都是 Linux 2.6.23.17_stm23_A26-pdk7105（#291 和 #1），标记为 STMicroelectronics PDK7105。见 `kernel.txt`。本机 QEMU 10.2.1 的 SH4 完整板型只有 R2D。每种方式、每个内核均单独运行，未连接网络和宿主机磁盘。原始记录以 `target` 和 `3800D` 区分。

1. 将 vmlinux.ub 直接交给 -kernel，两个串口均为空。保留 *.qemu.log、*.scif0.log、*.scif1.log 和退出码。
2. 去除 64 字节 uImage 头并解压 gzip，按 R2D 装载位置加 0x1000 进入。*.raw.trace 显示从 0xac801000 执行，随后分别跳到 0x80c48c40 和 0x80bc65a0，读到 0x0000，最后出现在 0x00000100。无串口输出。
3. 用 generic loader 放到物理地址 0x00800000，设置 PC 为固件标注的 0x80801000。*.fixed.trace 可以看到入口代码和清零循环，也未出现 Linux 启动日志。跟踪文件只取前 8192 字节，串口完整保留。首次尝试同时使用 -append 且未传 -kernel，QEMU 参数报错保存在 `attempt-loader/`，去掉 -append 后重试。
4. [QEMU R2D 板级实现](https://github.com/qemu/qemu/blob/v10.2.0/hw/sh4/r2d.c) 把 64 MiB SDRAM 映射到 0x0c000000，低 16 MiB 是板载闪存。原厂地址落在与预期不符的内存区，且板级外设不同。结合实测，判断原内核在串口初始化前就已停止正常执行，无法从空串口精确定位到内核源码行。QEMU 退出 0 不表示固件已启动。
