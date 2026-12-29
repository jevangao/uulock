# uu-remote-auto-lock

检测到网易 **UU远程（GameViewer）** 有新的远程控制连入时，自动触发 **Windows 系统锁屏（`Win + L`）**——使用你自己的 Windows 数字 PIN / 密码解锁，系统级安全，不可绕过。

> 适用于多人共用同一个 UU远程 账号、平时不想手动锁屏，但希望别人连进来时必须先输入 Windows PIN 才能操作电脑的场景。

## 特点

- **系统级锁屏**：直接调用 `LockWorkStation()`（等效 `Win + L`），不是普通遮罩弹窗，无法用 `Alt+Tab` / 任务管理器绕过。
- **零第三方依赖**：仅使用 Python 3 标准库 + Windows Win32 API，无需管理员权限。
- **无需解密日志**：仅通过 `os.stat()` 监测日志体积增长和被控浮窗状态，不读取任何账号或隐私内容。
- **自动定位安装目录**：按顺序通过运行中进程路径、注册表 Uninstall 信息及常见盘符自动发现 `GameViewer\log\server\log`（也支持 `--log-dir` 或 `UU_LOG_DIR` 手动指定）。
- **单次会话不打扰**：解锁后本次会话期间保持放行，断开并安静 `8` 秒后自动重新布防。
- **静默后台运行**：双击 `.vbs` 即可无黑框启动，单实例互斥防重复启动。

## 环境要求

- Windows 10 / 11
- Python 3.8+（安装时勾选 `Add Python to PATH`）
- 网易 UU远程（GameViewer）

## 快速开始

1. 在 Windows **设置 → 账户 → 登录选项** 中设置好数字 **PIN 码**。
2. 在 Windows **电源选项** 中将“睡眠”设为 **从不**（允许关闭显示器）。
3. 先用手机/另一台电脑测试一次：锁屏（`Win + L`）状态下，确认 UU远程 能正常连上并输入 Windows PIN 解锁。
4. 下载本项目到本地目录：
   - 双击 **`检测自检.bat`**，用另一台设备通过 UU远程 连一次电脑，确认看到 `TRIGGER(将触发系统锁屏)`（按 `Ctrl+C` 退出）。
   - 双击 **`启动守护.vbs`**，即可在后台静默运行。
   - 不想使用时，双击 **`停止守护.bat`** 即可优雅退出。

### 开机自启（可选）

按 `Win + R` 输入 `shell:startup` 回车，把 **`启动守护.vbs`** 的快捷方式放进打开的文件夹即可。

## 命令行参数

```bash
python uu_auto_lock.py                     # 启动后台守护
python uu_auto_lock.py --diag              # 实时自检模式
python uu_auto_lock.py --test              # 立即测试一次系统锁屏
python uu_auto_lock.py --stop              # 停止后台守护
python uu_auto_lock.py --log-dir "路径"     # 手动指定 GameViewer\log\server\log
python uu_auto_lock.py --idle-reset 20     # 自定义断开后重新布防的安静秒数（默认 8s）
```

## 工作原理

脚本每 `0.5s` 检查一次以下信号：

- **触发锁屏**：
  - `connection_log_controlled*.slog` 文件体积增长
  - `Nevaudiosdk*.slog` 文件体积增长
  - `GameViewerServer.exe` / `GameViewer.exe` 出现含“被控 / 远控中 / 断开连接”等字样的浮窗
- **会话保活**：
  - `streamer_log_controlled*.slog` 增长仅用于标记当前远控仍活跃，防止使用途中重复锁屏
- **自动重新布防**：
  - 全部信号连续安静 `8` 秒（`--idle-reset` 可调）后，自动恢复布防状态

## 常见问题

- **退出后马上重连没有弹锁屏？**  
  请等待至少 `8` 秒让日志完全静止后再重连。
- **远程画面静止时被重新锁屏？**  
  将脚本顶部的 `IDLE_RESET_SEC` 调大到 `20`～`30`（或启动时传 `--idle-reset 25`）。
- **没有自动找到日志目录？**  
  查看 UU远程 安装目录下的 `log\server\log`，运行 `python uu_auto_lock.py --diag --log-dir "你的路径"` 验证，或在脚本顶部填写 `LOG_DIR` / 设置环境变量 `UU_LOG_DIR`。
- **查看运行记录**  
  脚本会在同目录生成 `uu_auto_lock.log`（已被 `.gitignore` 忽略），记录每次启动、触发锁屏和重新布防的时间。

## 免责声明

本工具仅调用 Windows 原生 `LockWorkStation()` 接口用于保护本机隐私，不会修改 UU远程 的任何文件或网络行为，也不收集、上传任何数据。由于 UU远程 版本更新可能调整日志文件名或浮窗标题，如遇不触发请先运行 `检测自检.bat` 排查并提交 Issue。

## License

[MIT](./LICENSE)
