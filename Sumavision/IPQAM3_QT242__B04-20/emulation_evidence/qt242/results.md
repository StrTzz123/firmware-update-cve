## HTTP 结果与剩余限制

| 请求 | 服务器原始状态 | 验证范围 |
|---|---|---|
| `GET /` | `HTTP/1.0 302 Redirect` | `Server: Sumavision-Webs`，`Location: http://192.168.1.101/home.asp`，见 `probes.txt` |
| `GET /home.asp` | `HTTP/1.1 404 Site or Page Not Found` | 响应正文有 `Cannot open URL`，见 `home.txt` |

两次 curl 退出码均为 0，表示传输完成。**当前可以复核 HTTP 服务启动和重定向，不能据此通过 Web 首页或升级流程兼容性测试。** 原包清单和展开树中没有独立的 home.asp、Web 目录或 HTML 文件。业务模块内虽能找到 home.asp 字面量，实际请求没有取得页面。可能缺少主板 Web 文件或路径配置，现有证据无法区分这两种情况。对照记录见 `qt242/page-check.txt`。

最后一轮 QEMU 从 2026-12-28 16:24:02 UTC 运行至 16:27:04 UTC，退出码 0。板级串口在来宾 141204 和 164204 tick 发出 inetstatShow。176301 tick 的只读 QMP 快照仍显示 loaded 为 1，监听表与串口一致。两次请求对应的 TCP 连接处于 TIME_WAIT。网卡模型计数 RX 26、TX 25、drop 0。三路配置时钟的实测次数为 47618210、26239338、26239338，各含末尾的 10 个时钟。

仍有 `eeprom has not been initial`、`getDecryptValue return is -3`、`[SFU] Init Sfu Fail`、缺少 XML、`set psi send time out` 和 `RequestMsg to card 255 timeout`。最后一轮原始串口包含 4096 次 PSI 超时和 214 次对 card 255 的请求超时，按日志字符串计数。仿真没有同版本主板的完整文件系统、已初始化的板卡数据与真实逻辑单元。后续可用配套的主板文件系统和原厂启动配置复核页面加载，并在具备对应硬件数据后单独验证升级流程。
