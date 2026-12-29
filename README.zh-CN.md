<div align="center">

# uulock

**检测到网易 UU远程（GameViewer）被控连入时，自动触发 Windows 系统锁屏（`Win + L`）。**

**Auto-lock Windows (`Win + L`) the moment someone connects via NetEase UU Remote (GameViewer).**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg)](#环境要求)
[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)](#环境要求)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-2EA44F.svg)](#核心特性)

[English](./README.md) · [简体中文](./README.zh-CN.md)

</div>

---

## 为什么做 uulock？

很多人会和朋友、家人或同事共用一个**网易 UU远程（GameViewer）**账号，同账号下的其他设备可以直接连入你的电脑，不需要二次确认。平时不想每次离开都手动锁屏，但又担心别人连进来直接操控桌面。

**uulock** 用最克制、最安全的方式解决这个痛点：**平时正常使用不锁屏**；一旦检测到 UU远程 出现新的被控连接，立刻调用 Windows 原生 `LockWorkStation()`（等效 **`Win + L`**），必须输入你自己的 **Windows 数字 PIN / 登录密码**才能进入桌面。

| 方案 | 能否被 `Alt+Tab` / 任务管理器绕过？ | 共享账号有效？ | 省心程度 |
| --- | :---: | :---: | :---: |
| **uulock（系统 `Win + L`）** | **不能（系统级安全）** | **有效** | **全自动** |
| 自写全屏 PIN 遮罩弹窗 | 能绕过 | 有效 | 全自动 |
| UU远程 客户端安全锁 | 不拦远程接入 | 无效 | 手动 |
| 每次手动按 `Win + L` | 不能 | 有效 | 容易忘记 |

## 核心特性

- **真·系统级锁屏**：直接调用 Windows `LockWorkStation()`，不是普通桌面遮罩，无法用快捷键或任务管理器绕过。
- **零第三方依赖**：单文件纯 Python 标准库 + Win32 API（`ctypes`），无需 `pip install`，无需管理员权限。
- **不解密、不偷看日志**：仅通过 `os.stat()` 监测日志体积增长与浮窗标题，不读取任何账号信息、凭证或日志正文。
- **全自动目录探测**：依次通过运行中进程路径、Windows 注册表卸载信息和常见盘符自动定位 `GameViewer\log\server\log`（也支持 `--log-dir` 或 `UU_LOG_DIR`）。
- **单轮会话不打扰**：解锁后本次远控期间不会重复锁屏，断开并连续安静 `8` 秒后自动重新布防。
- **静默后台守护**：内置单实例互斥防重复启动，双击 `.vbs` 即可无黑框运行。
- **源码透明免误报**：不打包成容易触发杀软误报的 `.exe`，代码简洁可直接审计。

## 一键发给 AI Agent 自动安装

把下面这段提示词直接复制发给任意本地 AI Agent（Antigravity、Claude Code、Codex、Cursor 等）即可自动部署：

```text
请帮我在 Windows 电脑上安装并验证开源工具 uulock（https://github.com/jevangao/uulock）：

1. 检查本机是否已安装 Python 3.8+（`python` / `pythonw` 或 `py -3`）以及 `git`。
2. 将 https://github.com/jevangao/uulock.git 克隆到一个干净的本地目录（例如 `%USERPROFILE%\uulock`）。不要安装任何 pip 包，它是零依赖的。
3. 运行 `python uu_auto_lock.py --diag`（或调用 `auto_detect_log_dir()`）确认是否自动识别到了我的 UU远程 日志目录（`GameViewer\log\server\log`）。如果没找到，请帮我定位该目录并用 `--log-dir` 或环境变量 `UU_LOG_DIR` 指定。
4. 提醒我确认以下三项：
   - Windows 设置 -> 账户 -> 登录选项 中已设置数字 PIN 码。
   - Windows 电源设置中“睡眠”设为“从不”（关闭显示器没关系）。
   - 手动按 Win+L 锁屏后，UU远程 可以正常连接并输入 Windows PIN 解锁。
5. 在征得我同意后，再帮我启动 `启动守护.vbs`，以及（可选）把它的快捷方式放到 `shell:startup` 实现开机自启。
```

## 快速开始

### 环境要求

- Windows 10 / 11
- Python 3.8+（安装时勾选 `Add Python to PATH`）
- 已安装网易 UU远程（GameViewer）

### 使用步骤

1. **检查 Windows 设置**
   - 在 **设置 → 账户 → 登录选项** 中设置好数字 **PIN 码**。
   - 在 **电源选项** 中将“睡眠”设为 **从不**（允许关闭显示器）。
   - 手动按一次 `Win + L`，再用手机/另一台电脑通过 UU远程 连上，确认能正常输入 PIN 解锁。
   - 在共享的控制端设备上，建议关闭 **“自动解锁被控端”**（或仅配合面容/指纹验证使用）。

2. **下载项目**

   ```powershell
   git clone https://github.com/jevangao/uulock.git
   cd uulock
   ```

   也可以直接在 GitHub 页面点击 **Code → Download ZIP** 解压到本地目录。

3. **自检验证信号**

   双击 **`检测自检.bat`**（或运行 `python uu_auto_lock.py --diag`），用另一台设备通过 UU远程 连一次电脑，确认出现如下输出：

   ```text
   [HH:MM:SS] TRIGGER(将触发系统锁屏) -> connection_log_controlled_....slog (+XXXXB)
   ```

   确认无误后按 `Ctrl + C` 退出自检。

4. **启动后台守护**

   - 双击 **`启动守护.vbs`** —— 无黑框静默运行。
   - 双击 **`停止守护.bat`** —— 优雅停止后台守护。

5. **开机自启（可选）**

   按 `Win + R` 输入 `shell:startup` 回车，把 **`启动守护.vbs`** 的快捷方式放进去即可。

## 工作原理

```mermaid
stateDiagram-v2
    [*] --> 布防中: 启动守护（3 秒宽限期）
    布防中 --> 会话放行中: 检测到被控信号 -> LockWorkStation()
    会话放行中 --> 会话放行中: 收到保活信号（远控仍在进行）
    会话放行中 --> 布防中: 连续安静 idle_reset_sec（默认 8s）
```

脚本每 `0.5s` 检查两类轻量信号：

- **触发信号**（处于“布防中”时立即触发系统锁屏）：
  - `connection_log_controlled*.slog` 文件体积增长
  - `Nevaudiosdk*.slog` 文件体积增长
  - `GameViewerServer.exe` / `GameViewer.exe` 出现含“被控 / 远控中 / 断开连接”等字样的浮窗
- **保活信号**（避免同一轮会话内重复锁屏）：
  - `streamer_log_controlled*.slog` 文件体积增长

自动跳过轮转旧分片（如 `*.1.slog`、`*.2.slog`）；检测到 `GameViewerServer.exe` 重启时不会因新建日志头而误触发。

## 命令行参数

| 命令 | 说明 |
| --- | --- |
| `python uu_auto_lock.py` | 启动后台守护 |
| `python uu_auto_lock.py --diag` | 实时自检，打印日志变化与可见浮窗 |
| `python uu_auto_lock.py --test` | 立即测试一次 Windows 系统锁屏 |
| `python uu_auto_lock.py --stop` | 优雅停止正在运行的守护进程 |
| `python uu_auto_lock.py --log-dir "<路径>"` | 手动指定 `GameViewer\log\server\log` 目录 |
| `python uu_auto_lock.py --idle-reset 20` | 自定义断开后重新布防的安静秒数（默认 `8`） |

也可以通过环境变量 `UU_LOG_DIR` 指定日志目录。

## 项目结构

```text
uulock/
├── uu_auto_lock.py     # 核心检测、状态机与 Win32 系统锁屏调用
├── 启动守护.vbs         # 无黑框静默启动（兼容 pythonw / pyw -3）
├── 停止守护.bat         # 优雅停止脚本
├── 检测自检.bat         # 实时信号自检工具
├── README.md           # 英文说明文档
├── README.zh-CN.md     # 中文说明文档
└── LICENSE             # MIT 开源协议
```

## 隐私与安全说明

- **完全离线**：无任何联网请求或遥测上报。
- **不接触账号密码**：不读取 UU远程 配置、Token 或 Windows 凭证。
- **不读日志内容**：只通过 `os.stat()` 读取文件字节数变化。
- **无需管理员权限**：完全运行在普通用户权限下。
- **本地日志透明**：仅在同目录生成 `uu_auto_lock.log`（已被 `.gitignore` 忽略，超过 1 MB 自动清空），记录启动、触发与重新布防时间。

> **安全边界提示**：在共享 UU远程 账号的场景下，**uulock** 能拦住未授权者操控你的桌面，但无法阻止同账号设备在客户端里看到你的在线状态或发起文件/设置类操作。条件允许时，仍建议将个人电脑迁到独立 UU远程 账号，并在客户端内开启**安全锁定**。

## 常见问题

<details>
<summary><b>退出后马上重连，为什么没有再弹锁屏？</b></summary>
请等待至少 <code>8</code> 秒让日志 flush 结束并重新布防。你可以查看同目录的 <code>uu_auto_lock.log</code>，里面会记录每次 <code>已重新布防</code> 的精确时间。
</details>

<details>
<summary><b>远程连着画面静止不动时，偶发被重新锁屏？</b></summary>
把 <code>uu_auto_lock.py</code> 顶部的 <code>IDLE_RESET_SEC</code> 调大到 <code>20</code>～<code>30</code>，或在启动时传入 <code>--idle-reset 25</code>。
</details>

<details>
<summary><b>为什么不提供打包好的 <code>.exe</code>？</b></summary>
整个项目只有一个约 380 行、零第三方依赖的 Python 文件，源码直跑既轻量又透明可审；用 PyInstaller 打包调用 <code>LockWorkStation</code> / <code>OpenProcess</code> 的无窗口后台程序，反而体积暴增且极易被 Windows Defender 等杀软误报木马。
</details>

<details>
<summary><b>没有自动找到 UU远程 的日志目录？</b></summary>
在 UU远程 安装目录下找到 <code>GameViewer\log\server\log</code>，通过 <code>--log-dir "你的路径"</code> 或环境变量 <code>UU_LOG_DIR</code> 指定即可。
</details>

## 免责声明

本项目为个人开源小工具，与网易官方无任何关联。若后续 UU远程（GameViewer）版本更新导致日志文件名或浮窗标题变化而无法触发，请先运行 `检测自检.bat` 并欢迎提交 Issue 反馈。

## License

基于 [MIT License](./LICENSE) 开源。
