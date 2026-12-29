# B03-20 仿真记录（补充，2026-12-29，报告撰写 Agent）

本目录中 2026-12-28 的文件（`README_run.md`、`commands.sh`、`layout.txt`、`unpack.log`、`run.json` 等）是
Codex 的"无口令"检查记录：当时口令未知，结论为"未进入 QEMU 启动阶段"。以下为本次报告任务新增的证据，
**取代**上述结论中"无法解包/无法仿真"的部分；原文件保留不动。

## 口令来源与核验

- 公开 PoC（CVE-2021-27328，Yeastar NeoGate TG400 91.3.0.3，路径穿越读取 `/bin/firmware_detect`）的截图
  显示：`/bin/ysunzip -q -P qazxcvvfrewsd321 %s -d %s/dev/shm/upgrade`。
  （https://github.com/SQSamir/CVE-2021-27328 ；packetstorm 161560）
- 用该口令解本固件：`unzip -P qazxcvvfrewsd321` 成功，`firmware.tar` 21944320 字节、CRC32 39649b7b。
- 解包后在**本固件自己的**设备端二进制 `/bin/firmware_detect`（ext2 ramdisk 内，sha256
  387e43eb…c7748）文件偏移 `0x10fc` 找到同一字符串：`firmware_detect_strings.txt`。
- 原分析报告关于"口令 ≥7 位且含 [A-Za-z0-9@#$_!] 之外字符"的推断不成立：口令是 15 位小写字母+数字的键盘走位。

## 本次新增文件

| 文件 | 说明 |
| --- | --- |
| `commands_l2.sh` | 本次真实执行的命令序列 |
| `firmware_detect_strings.txt` | 设备端 loader 的 sha256 与带文件偏移的字符串 |
| `firmware_update_main_trace.txt` | 包内 updater `firmware_update` 的 `main()` 带注释调用序列（`poc/disasm.py` 生成） |
| `firmware_info.decoded.txt` | 解码后的厂商 `firmware_info` |
| `make_poc.log` | PoC 构建日志（`image/3.png` 的来源，对应 poc.bin sha256 d40f006b…） |
| `l2_official.txt`、`l2_poc.txt`、`l2_poc_wrongpw.txt`、`l2_poc_stalemd5.txt` | qemu-arm 仿真逐字输出（`image/4/5` 的来源） |
| `l2_marker_check.txt` | 到达 updater 阶段的 ramdisk 镜像中，PoC 注入文件的存在性（host debugfs 只读） |
| `l2_cleanrun_*` | 从干净目录按 `poc/README.md` 复跑一遍的日志与输出（poc.bin 哈希每次构建不同） |
| `shot_*_source.txt` | 各截图的源文本与红框行 |

## 仿真方式与限制

- Level 2（qemu-arm 10.2.1 user mode）：厂商 `/bin/ysunzip`、`/bin/firmware_detect` **未修改**，在
  `unshare --user --map-root-user --mount --pid --net` + chroot 的 jail 中运行；厂商 ELF 由静态 trampoline
  重新进入 `qemu-arm -L /`（主机无 binfmt_misc）。未启动任何 qemu-system 虚拟机。
- 已动态确认：口令解密、解包、把包内 `firmware_update` 交给 exec；篡改后重打包的镜像与官方镜像行为一致；
  换口令封装被拒绝。
- 未动态确认：包内 `firmware_update` 在 qemu-arm 下无法启动（exit 1，未翻译任何客户机指令，原因未查明），
  因此 `verify_info` / `verify_files_md5` / `nand_update` 仅有反汇编证据；`poc_stalemd5.bin` 对照不算动态结果。
- jail 内的实验室挂钩：trampoline 符号链接、tar 包装脚本（为解出的 ELF 建立 trampoline）、`LD_PRELOAD` 的
  I2C eeprom 替身（未被触达）、`/persistent` 与 `/dev/shm` 为 tmpfs；`/bin/busybox reboot` 在 jail 中无法执行。
- 收尾：`_work/` 已删除；`pgrep -a qemu-system` 中没有本任务的进程。
