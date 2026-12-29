# B12-24 PoC 仿真补充记录（CVE 报告 Agent，2026-12-28）

在 Codex 的全系统启动配方（见 `README_run.md`、`commands.sh`，最后一轮 `*-auto.*`：原版 init/rcS/S95nanokvm 拉起
`NanoKVM-Server`，首页 200）基础上，补做了漏洞本身的动态验证。本机即清华服务器（`ssh Tsinghua` 在本机不可用），
所有文件写在 `report_dir` 内，样本只读（`sha256sum` 复核 OK）。

## 环境与命令
- `qemu-system-riscv64 -M virt -accel tcg -m 1024M -smp 1 -cpu thead-c906 … -kernel vmlinux-6.12.117+deb13-riscv64
  -initrd ram.gz -drive file=disk.img,snapshot=on … -netdev user,restrict=on,hostfwd=tcp:127.0.0.1:46309/46324-10.0.2.15:80`
  （完整 argv 见 `poc-qemu-cmd.txt`；与 Codex 最后一轮相同，仅路径不同）。
- 配方改动一处：无视频桩库 `libkvm.so` 不再 bind-mount，而是**复制**进快照盘的 `/kvmapp/server/dl_lib/`
  （`poc/emu/init-poc`），否则厂商更新器 `backupCurrentApp` 重命名 `/kvmapp` 时报 `device or resource busy`。
- 来宾内 root 报告脚本 `poc/emu/report-poc`（由 initramfs 追加到 inittab 的 runlevel 3 任务）：
  打印服务进程/监听端口/`/etc/shadow` root 行，更新安装后自动打印落盘核对结果。
- 重建/启动/打点脚本：`poc/emu/prep.sh`、`poc/emu/build_emu.sh`、`poc/emu/run_poc_vm.sh`；HTTP 链路：`poc/nanokvm_chain_poc.py`。

## 三次运行
| 运行 | 串口日志 | 结果 |
|---|---|---|
| run1（bind-mount 桩库） | `poc-console-run1-bindmount.log` | 登录 `admin/admin` 成功；自制更新包通过校验和/包名/归档检查，安装阶段 `rename …/libkvm.so: device or resource busy`（仿真副作用，`poc-7-offline-update-accepted.http`） |
| run2（复制桩库） | `poc-console-run2.log`，`poc-chain-transcript-run2.txt` | 全链路成功：更新包被接受 `{"code":0,"msg":"success"}`，服务重启；串口 `root/root` 登录返回 `Login incorrect`（原因未定） |
| run3（最终取证，出厂状态全新快照） | `poc-console-run3.log`，`poc-chain-transcript.txt`，`poc-guest-console-extract.txt` | 全链路成功并由来宾内 root 报告脚本核对 |

## run3 关键结果（均为原始输出）
- `NanoKVM-Server pid=623 exe=/tmp/server/NanoKVM-Server uid=0`，`tcp LISTEN *:80 users:(("NanoKVM-Server"…`，
  `/tmp/server/NanoKVM-Server` sha256 `81685c41…9cdf6`（与镜像文件一致）。
- `/etc/shadow` root 行首次启动后仍为镜像原值 `$5$VLrvc0P0Ij$2zRW0Gem…`；`SSH does not start`。
- 无会话 `GET /api/auth/account` → `HTTP 401 "unauthorized"`；错误口令 → `{"code":-2,"msg":"invalid username or password"}`。
- `admin/admin`（前端同款 AES 口令密文）→ `{"code":0,"msg":"success"}` + `Set-Cookie: nano-kvm-token=…; Max-Age=2678400`；
  服务日志 `[login.go:65] user logged in: admin`。
- `/api/auth/account` → `role:"admin"`，权限含 `terminal`、`update`；`/api/auth/password` → `{"isUpdated":false}`。
- 离线更新：`X-SHA256-Checksum` 全 0 → `sha256 checksum mismatch`；同一 16,088,429 字节自制包 + 上传者自算 sha256 →
  `{"code":0,"msg":"success"}`。
- 来宾内更新后：`PoC hook executed: 2026-12-28T11:29:53Z` / `uid=0(root) gid=0(root)` / `installed version file: 9.9.9` /
  `/root/old` 保存旧应用 / 服务以 `uid=0` 重启（pid 748）。

## 限制
- 通用内核 + 无视频桩库；`kvm_system` 在来宾内 SIGSEGV，视频/HID/I2C/Wi-Fi 不可用。
- 串口控制台 `root/root` 登录未成功（`Login incorrect`），系统口令仅由离线 crypt 比对与登录页文案支持。
- 仅请求了首页、认证与更新接口；未对真实设备/网络做任何操作。QEMU 进程已全部关闭，`_work/` 已删除。
