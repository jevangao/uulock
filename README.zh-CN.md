<div align="center">

# uulock

**检测到网易 UU远程（GameViewer）被控连入时，自动触发系统锁屏（Windows `Win + L` / macOS `Control + Command + Q`）。**

**Auto-lock Windows (`Win + L`) or macOS (`Control + Command + Q`) the moment someone connects via NetEase UU Remote (GameViewer).**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20macOS-0078D6.svg)](#环境要求)
[![Python](https://img.shields.io/badge/Python-3.8%2B%20(Win)%20%7C%203.9%2B%20(macOS)-3776AB.svg)](#环境要求)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-2EA44F.svg)](#核心特性)

[English](./README.md) · [简体中文](./README.zh-CN.md)

</div>

---

## 为什么做 uulock？

很多人会和朋友、家人或同事共用一个**网易 UU远程（GameViewer）**账号，同账号下的其他设备可以直接连入你的电脑，不需要二次确认。平时不想每次离开都手动锁屏，但又担心别人连进来直接操控桌面。

**uulock** 提供**两档安保等级**，**一般用户只用第一等就够了**：

- **第一等 · 基础推荐（默认）：直接系统锁屏**  
  平时正常使用不锁屏，也不强退 UU远程；一旦检测到新的被控连接，立刻调用操作系统原生锁屏接口：
  - **Windows**：调用 `LockWorkStation()`（等效 **`Win + L`**），需输入 Windows 数字 **PIN / 登录密码**。
  - **macOS**：调用 `SACLockScreenImmediate()`（等效 **`Control + Command + Q`**，失败时回退 `pmset displaysleepnow`），需输入 macOS **本机登录密码 / Touch ID**。
- **第二等 · 进阶可选：直接踢出（强退）UU远程 + 系统锁屏**  
  只面向安全需求更高、或担心解锁进桌面后对方干扰抢鼠标的用户：可按需启用**紧急一键强退并锁屏**（Windows：`Ctrl + Alt + Shift + X` / `紧急断开.bat`；macOS：`⌃ ⌥ ⌘ X` / `紧急断开UU远程.shortcut`），在不断 Wi-Fi 的前提下强退 UU远程 并立刻锁屏。普通用户不需要加“退出”步骤。

| 方案 | 能否被快捷键 / 任务管理器绕过？ | 共享账号有效？ | 省心程度 |
| --- | :---: | :---: | :---: |
| **uulock（原生系统锁屏）** | **不能（系统级安全）** | **有效** | **全自动** |
| 自写全屏 PIN 遮罩弹窗 | 能绕过 | 有效 | 全自动 |
| UU远程 客户端安全锁 | 不拦远程接入 | 无效 | 手动 |
| 每次手动锁屏 | 不能 | 有效 | 容易忘记 |

## 核心特性

- **真·系统级锁屏**：Windows 调用 `LockWorkStation()`，macOS 调用 `login.framework` 的 `SACLockScreenImmediate()`（无需辅助功能权限，亦非桌面遮罩）。
- **零第三方依赖**：纯 Python 标准库 + 系统自带 API / 框架，无需 `pip install`，无需管理员 / root 权限。
- **不解密、不偷看日志**：仅通过 `os.stat()` 监测日志文件字节数变化（Windows 另辅助检测可见浮窗标题），不读取任何账号信息、凭证或日志正文。
- **主控与被控自动区分**：macOS 上 `UURemoteServer` 被控日志与 `UURemote` 主控日志物理隔离，本机主动远控其他设备时**不会误锁**。
- **单轮会话不打扰**：解锁后本次远控期间不会重复锁屏；断开并连续安静 `8` 秒后自动重新布防，再次连入即刻复锁。
- **单实例防重复守护**：Windows 使用命名互斥量，macOS 使用 `fcntl.flock` 锁文件，并支持 `--stop` 通过 `.stop_signal` 在 1 秒内优雅退出。
- **源码透明免误报**：不打包成容易触发安全软件误报的二进制，代码简洁可直接审计。

## 一键发给 AI Agent 自动安装

把对应系统的提示词复制发给任意本地 AI Agent（Antigravity、Claude Code、Codex、Cursor 等）即可协助部署：

<details>
<summary><b>Windows 安装提示词</b></summary>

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

</details>

<details>
<summary><b>macOS 安装提示词</b></summary>

```text
请帮我在 macOS 电脑上安装并验证开源工具 uulock（https://github.com/jevangao/uulock）：

1. 检查本机是否已安装 Python 3.9+（系统自带 `/usr/bin/python3` 或 Homebrew `python3`）以及 `git`。
2. 将 https://github.com/jevangao/uulock.git 克隆到一个干净的本地目录（例如 `~/uulock`）。不要安装任何 pip 包，它是零依赖的。
3. 运行 `/usr/bin/python3 uu_auto_lock_mac.py --diag` 检查：
   - `SACLockScreenImmediate` 与 `CGSSessionScreenIsLocked` 是否可用；
   - 是否自动识别到了 `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/` 目录。
4. 提醒我确认以下三项：
   - 在「系统设置 -> 能源 / 电池」中关闭自动睡眠（防止睡着后连不上）。
   - 手动按 Control+Command+Q 锁屏后，UU远程 可以正常连入并输入 Mac 登录密码解锁。
   - 共享控制端设备上建议关闭“自动解锁被控端”。
5. 在征得我同意后，再帮我运行 `--test` 测试锁屏，或配置 `~/Library/LaunchAgents/com.uuremote.autolock.plist` 实现开机自启。
```

</details>

## 快速开始

### 环境要求

- **Windows**：Windows 10 / 11，Python 3.8+（安装时勾选 `Add Python to PATH`），已安装网易 UU远程（GameViewer）
- **macOS**：macOS（已实测 **macOS 27.2.1 / arm64 + UU远程 4.51.0**），Python 3.9+（自带 `/usr/bin/python3` 即可），已安装网易 UU远程

---

### macOS 使用教程

#### 1. 前置检查
- 在 **系统设置 → 能源 / 电池** 中关闭**自动睡眠**（允许关闭显示器），避免无人时休眠失联。
- 手动按一次 **`Control + Command + Q`** 锁屏，再用手机 / 另一台电脑通过 UU远程 连入，确认能正常输入 Mac 登录密码解锁。
- 在共享的控制端设备上，建议关闭 **“自动解锁被控端”**（或仅配合面容 / 指纹验证使用）。

#### 2. 下载项目
打开 **终端（Terminal）**，执行：

```bash
git clone https://github.com/jevangao/uulock.git ~/uulock
cd ~/uulock
```

> 也可以在 GitHub 页面点击 **Code → Download ZIP** 解压到任意固定目录（下文以 `~/uulock` 为例，且直接兼容 macOS 自带 `/usr/bin/python3`）。

#### 3. 测试系统锁屏（会立即锁屏）

```bash
/usr/bin/python3 uu_auto_lock_mac.py --test
```

预期输出如下，并且屏幕会立即锁定：

```text
SACLockScreenImmediate 可用: True
CGSSessionScreenIsLocked 可用: True
锁屏前状态: 未锁屏
已触发系统锁屏，方式: SACLockScreenImmediate
```

#### 4. 自检诊断信号（可选，不会锁屏）

```bash
/usr/bin/python3 uu_auto_lock_mac.py --diag
```

看到 `--- 开始实时监测 ---` 后，可以依次做 3 个动作观察终端输出（已自动脱敏，不输出 IP / 账号 / 用户名）：
- **被控连入**：用手机 / 另一台电脑连入本机 → 会看到 `[TRIGGER]`（`connection_log_controlled_*.slog`）持续增长。
- **持续远控**：保持连接时，`[TRIGGER]` 约每 3 秒写入一次，`[KEEPALIVE]`（`streamer_log_controlled_*.slog`）同步写入。
- **反向主控**：断开被控，改用本机主动打开 UU远程 连其他设备 → 只会出现 `[CONTROLLER]`，**不会**出现 `[TRIGGER]`。

按 **`Control + C`** 退出诊断模式。

#### 5. 启动守护（三种方式任选其一）

- **方式 A：前台启动（适合首次测试观察日志）**

  ```bash
  cd ~/uulock
  /usr/bin/python3 uu_auto_lock_mac.py
  ```

  保持终端打开即可运行；直接按 **`Control + C`** 可立即退出。

- **方式 B：后台静默启动（关闭终端也能继续跑）**

  ```bash
  cd ~/uulock
  nohup /usr/bin/python3 uu_auto_lock_mac.py >/dev/null 2>&1 &
  ```

- **方式 C：配置开机自启（推荐长期使用，LaunchAgent）**

  1. 复制模板文件到 `~/Library/LaunchAgents/`：

     ```bash
     cp ~/uulock/com.uuremote.autolock.plist.example ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

  2. 将其中的 `/PATH/TO` 替换为你的实际目录绝对路径（例如通过 `$HOME/uulock` 一键替换）：

     ```bash
     sed -i '' "s|/PATH/TO|$HOME/uulock|g" ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

     > 如果你想使用 Homebrew 的 Python 而不是系统 `/usr/bin/python3`，可运行 `which python3` 查询后修改 plist 中的第一个 `<string>`。

  3. 加载并立即启动：

     ```bash
     launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

#### 6. 查看运行状态与日志

```bash
# 查看历史日志
cat ~/uulock/uu_auto_lock.log

# 实时跟踪日志（按 Ctrl+C 退出查看，不影响后台守护）
tail -f ~/uulock/uu_auto_lock.log

# 确认 LaunchAgent 是否在运行（仅方式 C）
launchctl print gui/$(id -u)/com.uuremote.autolock | head -n 20
```

#### 7. 关闭守护 / 卸载开机自启

- **关闭前台守护（方式 A）**：在运行它的终端窗口按 **`Control + C`**。
- **关闭后台守护（方式 B）**：在任意终端运行：

  ```bash
  /usr/bin/python3 ~/uulock/uu_auto_lock_mac.py --stop
  ```

  预期在 1 秒内输出：`守护进程已优雅退出。`

- **停用并卸载开机自启（方式 C）**：

  ```bash
  # 停用当前守护并取消开机自启
  launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.uuremote.autolock.plist

  # 如需彻底删除开机自启配置（不会删除 ~/uulock 脚本）
  rm -f ~/Library/LaunchAgents/com.uuremote.autolock.plist
  ```

  > 如果你以后想暂时停一下又重新开启（方式 C），执行 `bootout` 停用，需要时再执行一次 `bootstrap` 即可。

#### 8. 【第二等 · 按需可选】紧急一键断开并锁屏

> **安保等级说明**：本功能属于**第二等安保等级（进阶可选）**。一般用户日常使用上面的**第一等（直接自动锁屏）**就足够了，不需要额外加“强退 UU远程”；有更高防骚扰/防抢鼠标需求的用户再导入即可。

如果已经解锁进入桌面后鼠标被对方干扰、很难点到“退出控制”，可以直接导入仓库里的 Apple 签名快捷指令 **`紧急断开UU远程.shortcut`**（**不断 Wi-Fi**，不影响正在跑的下载/聊天）：

它内部执行的明文脚本为：

```bash
pkill -9 UURemoteServer 2>/dev/null || true
pkill -9 UURemote 2>/dev/null || true
/usr/bin/python3 -c 'import ctypes; ctypes.CDLL("/System/Library/PrivateFrameworks/login.framework/Versions/Current/login").SACLockScreenImmediate()' 2>/dev/null || pmset displaysleepnow
```

导入与绑定步骤：
1. 双击 **`紧急断开UU远程.shortcut`**（或在终端运行 `open ~/uulock/紧急断开UU远程.shortcut`），点 **「添加快捷指令」**。
2. 打开「快捷指令」App → 顶部菜单 **「快捷指令 → 设置 → 高级」** → 勾选 **「允许运行脚本」**。
3. 双击打开 **「紧急断开UU远程」** → 点右侧 **「ⓘ 信息」** → 勾选 **「用作快速操作」** → 点 **「添加键盘快捷键」**，推荐设为 **`Control + Option + Command + X`**（`⌃ ⌥ ⌘ X`，左手单手可盲按、系统无默认冲突）。

此后遇到抢鼠标干扰，盲按一下 **`⌃ ⌥ ⌘ X`** 即可强退 UU远程 并立刻回到系统锁屏密码页。

---

### Windows 使用教程

1. **检查 Windows 设置**
   - 在 **设置 → 账户 → 登录选项** 中设置好数字 **PIN 码**。
   - 在 **电源选项** 中将“睡眠”设为 **从不**（允许关闭显示器）。
   - 手动按一次 `Win + L`，再用手机 / 另一台电脑通过 UU远程 连上，确认能正常输入 PIN 解锁。
   - 在共享的控制端设备上，建议关闭 **“自动解锁被控端”**（或仅配合面容 / 指纹验证使用）。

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

4. **启动与停止后台守护**
   - **启动**：双击 **`启动守护.vbs`** —— 无黑框静默运行。
   - **停止**：双击 **`停止守护.bat`** —— 优雅停止后台守护。

5. **开机自启（可选）**

   按 `Win + R` 输入 `shell:startup` 回车，把 **`启动守护.vbs`** 的快捷方式放进去即可。

6. **【第二等 · 按需可选】紧急一键断开并锁屏（不断网）**

   > **安保等级说明**：本功能属于**第二等安保等级（进阶可选）**。一般用户只使用**第一等（直接自动锁屏）**即可，不需要加“退出 UU远程”；需求更高的用户再启用此功能。如果打游戏时不想注册全局热键，可加上 `--no-hotkey` 参数。

   守护运行期间，在任意窗口按下 **`Ctrl + Alt + Shift + X`**，即可立刻尝试强退 UU远程 并触发 **`Win + L`** 系统锁屏（**不断 Wi-Fi / 网卡**，不影响下载或通话）。

   - **自定义 / 禁用 / 单次触发**：
     - 自定义组合键：`python uu_auto_lock.py --hotkey "ctrl+alt+x"`
     - 仅保留自动锁屏、禁用热键：`python uu_auto_lock.py --no-hotkey`
     - 命令行立即执行一次：`python uu_auto_lock.py --panic`
   - **独立兜底脚本（守护没开也能用）**：直接双击 **`紧急断开.bat`**（也可绑定桌面快捷方式）。
   - **热键冲突与注销**：若组合键已被其他软件占用，日志会打印告警但**不影响**自动锁屏守护正常运行；运行 `停止守护.bat` / `--stop` 退出时会自动彻底注销热键。
   - **权限差异说明（实测 Windows 11 Build 26300 + GameViewer 4.52.0）**：
     - 与 macOS 不同（macOS 上 `UURemoteServer` 为普通用户权限，可直接强杀断线），Windows 上 `GameViewerServer.exe`、`GameViewerHealthd.exe`、`GameViewerService.exe` 以高权限 / SYSTEM 运行，普通权限 `taskkill` 会返回拒绝访问。
     - **普通权限模式（默认）**：强退 `GameViewer.exe` 界面并**立刻锁回 Windows PIN 页**——对方仍可能显示已连接但只能看到锁屏（输不对 PIN 操控不了），且你自己以后在外面还能直接重连输 PIN 回来。
     - **管理员模式（可选，直接踢断线）**：如需连同 `GameViewerServer.exe` / `GameViewerHealthd.exe` 一并强退，可右键 **`紧急断开.bat`** → **以管理员身份运行**。（*提示：若 `GameViewerService` 未自动拉起服务端，后续需人在电脑前重开 UU远程。*）
     - **可选：免 UAC 弹窗让快捷键直接强杀**：若想让 **`Ctrl + Alt + Shift + X`** 平时也能直接强杀 `GameViewerServer.exe` 且不弹提权框，可在 **Windows 任务计划程序** 中新建任务：勾选 **「使用最高权限运行」**，触发器选 **「登录时」**，操作运行 `pythonw.exe`，参数填 `"C:\你的目录\uulock\uu_auto_lock.py"`。

## 工作原理

```mermaid
stateDiagram-v2
    [*] --> 布防中: 启动守护（3 秒宽限期）
    布防中 --> 会话放行中: 检测到被控触发信号 -> 系统锁屏
    会话放行中 --> 会话放行中: 触发/保活信号续增（远控仍在进行）
    会话放行中 --> 布防中: 连续安静 idle_reset_sec（默认 8s）
```

| 平台 | 日志目录 | 触发信号（布防中锁屏） | 保活信号（仅放行期防重锁） | 轮询间隔 |
| --- | --- | --- | --- | --- |
| **Windows** | `GameViewer\log\server\log\`（自动探测） | `connection_log_controlled*.slog`、`Nevaudiosdk*.slog`、被控浮窗标题 | `streamer_log_controlled*.slog` | `0.5s` |
| **macOS** | `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/`（按当前 UID 动态定位） | `connection_log_controlled*.slog`（预留兼容 `Nevaudiosdk*.slog`） | `streamer_log_controlled*.slog` | `0.25s` |

### macOS 实测关键发现
1. **主控与被控完全物理隔离**：`UURemoteServer`（被控端）写入 `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/*_controlled_*.slog`，而 `UURemote`（主控端）写入 `~/Library/Application Support/com.netease.uuremote/Logs/streamerLog/*_controller*.slog`，本机主动控制其他设备时不会误触发。
2. **为什么不能用 `streamer_log_controlled` 单独触发**：实测空闲态下 `streamer_log_controlled_*.slog` 约每 3 分钟会出现约 `+221 B` 心跳写入，而 `connection_log_controlled_*.slog` 空闲 4 小时以上保持 `0` 字节增长，因此前者仅作会话期间保活。
3. **重连窗口说明**：被控会话期间 `connection_log_controlled_*.slog` 约每 3 秒持续写入（单次 1 KB～7 KB）；断开后 `streamer_log_controlled_*.slog` 在约 2～6 秒内可能还有小尾写，因此通常在断开后 **8～14 秒** 自动重新布防，再次连入即刻触发锁屏。
4. **Server 重启防误触**：通过 `/Users/Shared/UURemote/Shared/.active_pid`（失败回退 `pgrep -x UURemoteServer`）与新文件头检测，避免 `UURemoteServer` 重启生成新日志时误锁。

## 命令行参数

| 命令（Windows 用 `python uu_auto_lock.py`，macOS 用 `/usr/bin/python3 uu_auto_lock_mac.py`） | 适用平台 | 说明 |
| --- | :---: | --- |
| *无参数* | Win / macOS | 启动守护进程 |
| `--diag` | Win / macOS | 实时自检（进程、日志体积变化、Windows 浮窗 / macOS 脱敏网络摘要） |
| `--test` | Win / macOS | 立即测试一次系统锁屏 |
| `--panic` | Windows | 立即强退 UU远程 并触发系统锁屏（不断网） |
| `--hotkey "ctrl+alt+x"` | Windows | 自定义紧急断开全局热键（默认：`ctrl+alt+shift+x`） |
| `--no-hotkey` | Windows | 禁用紧急断开全局热键（仅保留自动锁屏） |
| `--stop` | Win / macOS | 写入 `.stop_signal` 让后台守护在 1 秒内优雅退出（Windows 同步注销热键） |
| `--idle-reset 20` | Win / macOS | 自定义断开后重新布防的安静秒数（默认 `8`） |
| `--log-dir "<路径>"` | Windows | 手动指定 `GameViewer\log\server\log` 目录（亦支持环境变量 `UU_LOG_DIR`） |

## 项目结构

```text
uulock/
├── uu_auto_lock.py                     # Windows 核心检测、状态机与 Win32 锁屏调用
├── 启动守护.vbs                         # Windows 无黑框静默启动（兼容 pythonw / pyw -3）
├── 停止守护.bat                         # Windows 优雅停止脚本
├── 检测自检.bat                         # Windows 实时信号自检工具
├── 紧急断开.bat                         # Windows 独立紧急断开并锁屏兜底脚本
├── uu_auto_lock_mac.py                 # macOS 核心检测、状态机与 SACLockScreenImmediate 调用
├── com.uuremote.autolock.plist.example # macOS LaunchAgent 开机自启模板（占位路径）
├── 紧急断开UU远程.shortcut             # macOS 紧急断开并锁屏快捷指令（Apple 签名，不断 Wi-Fi）
├── README.md                           # 英文说明文档
├── README.zh-CN.md                     # 中文说明文档
└── LICENSE                             # MIT 开源协议
```

## 隐私与安全说明

- **完全离线**：无任何联网请求或遥测上报。
- **不接触账号密码**：不读取 UU远程 配置、Token 或系统登录凭证。
- **不读日志内容**：只通过 `os.stat()` 读取文件字节数变化；macOS `--diag` 的网络连接摘要会自动隐藏具体 IP。
- **无需管理员 / root 权限**：完全运行在普通用户权限下。
- **本地日志透明**：仅在同目录生成 `uu_auto_lock.log`（已被 `.gitignore` 忽略，超过 1 MB 自动清空），记录启动、触发与重新布防时间。

> **安全边界提示**：在共享 UU远程 账号的场景下，**uulock** 能拦住未授权者操控你的桌面，但无法阻止同账号设备在客户端里看到你的在线状态或发起文件/设置类操作。条件允许时，仍建议将个人电脑迁到独立 UU远程 账号，并在客户端内开启**安全锁定**。

## 常见问题

<details>
<summary><b>退出后马上重连，为什么没有再弹锁屏？</b></summary>
请等待重新布防完成：Windows 通常需至少 <code>8</code> 秒；macOS 因断开后 <code>streamer_log_controlled</code> 可能有 2～6 秒尾写，建议等待约 <b>10～14 秒</b>。你可以查看 <code>uu_auto_lock.log</code> 中的 <code>已重新布防</code> 时间戳确认。
</details>

<details>
<summary><b>macOS 上执行 <code>--stop</code> 提示“未检测到正在运行的守护进程”？</b></summary>
如果你之前是直接运行 <code>/usr/bin/python3 uu_auto_lock_mac.py</code>（前台模式），按 <code>Ctrl + C</code> 时守护就已经退出了，所以再执行 <code>--stop</code> 会提示未检测到进程。只有使用 <code>nohup ... &amp;</code> 后台运行或在新终端标签页停止另一终端里运行中的守护时，才需要用 <code>--stop</code>。
</details>

<details>
<summary><b>远程连着画面静止不动时，偶发被重新锁屏？</b></summary>
把脚本顶部的 <code>IDLE_RESET_SEC</code> 调大到 <code>20</code>～<code>30</code>，或在启动时传入 <code>--idle-reset 25</code>。
</details>

<details>
<summary><b>macOS 版会不会把我主动远程控制别的电脑误判成被控？</b></summary>
不会。macOS 版 UU远程 将主控日志与被控日志放在完全不同的目录，<code>uu_auto_lock_mac.py</code> 仅监测 <code>UURemoteServer</code> 的被控日志目录，实测主动远控时不会误锁。
</details>

<details>
<summary><b>为什么不提供打包好的 <code>.exe</code> / <code>.app</code>？</b></summary>
两个脚本均只有数百行、零第三方依赖，源码直跑既轻量又透明可审；打包调用系统锁屏 API 的后台程序体积暴增且容易触发安全软件误报。
</details>

<details>
<summary><b>Windows 版没有自动找到 UU远程 的日志目录？</b></summary>
在 UU远程 安装目录下找到 <code>GameViewer\log\server\log</code>，通过 <code>--log-dir "你的路径"</code> 或环境变量 <code>UU_LOG_DIR</code> 指定即可。
</details>

## 免责声明

本项目为个人开源小工具，与网易官方无任何关联。若后续 UU远程（GameViewer）版本更新导致日志路径、文件名或浮窗标题变化而无法触发，请先运行 `--diag` 并欢迎提交 Issue 反馈。

## License

基于 [MIT License](./LICENSE) 开源。