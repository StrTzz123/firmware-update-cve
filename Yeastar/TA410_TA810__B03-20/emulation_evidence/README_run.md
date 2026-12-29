# B03-20 固件仿真记录

**未进入 QEMU 启动阶段。** 在 Tsinghua 的 `~/lab_runs/B03-20/` 运行，主机名为 `manakaao`。2026-12-28 15:10:28–15:10:29 UTC 复跑了环境检查和解包步骤。所有下述文件均位于该项目的 `out/` 目录。

## 样本与报错

`sample.fw` 大小为 21,834,044 字节。解包前后 SHA-256 一致。

```text
e066a7cb5fdbc7b2278f554523039f52f43c44cb4313bcb441bb55f82c19bcbf
```

`binwalk` 在偏移 0 识别出加密 ZIP，在 21,834,022 处识别出 ZIP 结束记录。`7z l -slt` 和 `unzip -Z -v` 均只列出一个文件。外层 ZIP 的大小与样本大小相同，未发现可单独提取的其他文件系统镜像。

| 成员 | 压缩方法与加密 | 压缩字节数 | 声明的解包字节数 | 声明的 CRC32 |
| --- | --- | ---: | ---: | --- |
| `firmware.tar` | ZipCrypto Deflate | 21,833,854 | 21,944,320 | 39649B7B |

未提供解包密码。非交互运行 `unzip -n sample.fw -d _work </dev/null` 退出码为 **5**。`unpack.log` 原文如下。

```text
Archive:  sample.fw
   skipping: firmware.tar            unable to get password
```

没有取得内层 tar 或根文件系统，无法列出内层文件、对主程序运行 `file` 和 `readelf -h`、确定 CPU 架构或选择适配内核。该报错本身不能证明样本损坏。

## 启动及探测范围

- 读过 `emu_boot_probe.py` 源码，并在 `~/IotAgentQemu` 下用 iotverify Python 成功执行 `--help`。脚本需要真实的根文件系统目录才能识别架构和 Web 守护进程。
- 已检查 QEMU 10.2.1 的 arm、aarch64、mipsel、mips 和 riscv64 程序。探针能定位到 ARM virt 和两种字节序的 MIPS Malta 内核。它们与本样本的兼容性尚未验证。
- 缺少固件用户空间，自动和手工启动均未执行。`outcome` 和 `host_port` 无值。没有证据判断是否存在 Web 守护进程，不能判为 `NoWebDaemon`。没有串口输出、来宾监听端口、端口转发或 HTTP 响应，未发送 `GET /`，未测试升级流程。
- `run.json` 记录本次流程停在哪一步。没有产生探针的 `boot.json`、`boot.log` 或来宾运行日志。
- 本次启动的虚拟机数量为 0。`pgrep -a qemu-system` 在复跑前后均显示 4 个其他任务的进程，本项目路径匹配数为 0。未操作其他任务。`_work/` 已移除。

## 复现和继续条件

从本机执行以下命令可在远端复现无密码检查。脚本会重新写入本次检查日志，并返回 unzip 的退出码。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-20/out/commands.sh'
```

继续需要该样本的合法解包密码来源，或同一样本已解密的 `firmware.tar` 或 rootfs。若提供 tar，可先用上表的长度和 CRC32 核对。取得实际 rootfs 后才能运行下列探针命令（本轮未执行，ROOTFS 应为远端解包目录的绝对路径）。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
base=$HOME/lab_runs/B03-20
export TMPDIR="$base/_work/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR"
cd "$HOME/IotAgentQemu" || exit 1
"$HOME/.conda/envs/iotverify/bin/python" "$base/emu_boot_probe.py" \
    --rootfs "${ROOTFS:?请指定实际 rootfs 目录}" --probe "GET /" \
    --json "$base/out/boot.json" > "$base/out/boot.log" 2>&1
```

## 文件索引

| 文件 | 说明 |
| --- | --- |
| `layout.txt`、`binwalk.txt` | 外层文件类型、签名扫描和 ZIP 成员详情 |
| `unpack.log`、`run.json` | 解包原始输出和流程状态 |
| `environment.txt`、`probe-help.txt` | 主机、工具路径、内核检查和探针参数 |
| `commands.sh` | 已复跑的检查和解包命令 |
| `sample.sha256`、`cleanup.txt` | 样本校验、工作目录和进程检查 |
