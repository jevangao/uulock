<div align="center">

# uulock

**Auto-lock Windows (`Win + L`) or macOS (`Control + Command + Q`) the moment someone connects via NetEase UU Remote (GameViewer).**

**检测到网易 UU远程（GameViewer）被控连入时，自动触发系统锁屏（Windows `Win + L` / macOS `Control + Command + Q`）。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20macOS-0078D6.svg)](#requirements)
[![Python](https://img.shields.io/badge/Python-3.8%2B%20(Win)%20%7C%203.9%2B%20(macOS)-3776AB.svg)](#requirements)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-2EA44F.svg)](#highlights)

[English](./README.md) · [简体中文](./README.zh-CN.md)

</div>

---

## Why uulock?

When you share a **NetEase UU Remote (GameViewer)** account with others—family, teammates, or friends—any logged-in device can connect directly to your computer without a secondary prompt. Leaving the desktop unlocked exposes your files and sessions; locking manually every time is easy to forget.

**uulock** solves this in **two security tiers**—most users only need **Tier 1**:

- **Tier 1 — Standard (Default, Recommended for most users): Auto System Lock**  
  Keep your machine unlocked while you work. The instant an incoming UU Remote session starts, **uulock** triggers the native OS lock screen without killing UU Remote:
  - **Windows**: Calls `LockWorkStation()` (same as **`Win + L`**) — requires your Windows Hello **PIN / password**.
  - **macOS**: Calls `SACLockScreenImmediate()` (same as **`Control + Command + Q`**, falls back to `pmset displaysleepnow`) — requires your macOS **login password / Touch ID**.
- **Tier 2 — High Security (Optional, Advanced): Force-Quit UU Remote + System Lock**  
  For users who need stricter protection (e.g., someone keeps interfering with your mouse after you unlock the desktop), **uulock** also provides an optional **emergency disconnect & lock** shortcut / fallback script (`Ctrl + Alt + Shift + X` + `紧急断开.bat` on Windows; `⌃ ⌥ ⌘ X` + `紧急断开UU远程.shortcut` on macOS) that **force-quits UU Remote** and immediately locks the screen (without turning off Wi-Fi). If you don't need force-quit, Tier 1 alone is enough.

| Approach | Bypassable with shortcuts / Task Manager? | Works with Shared Account? | Effort |
| --- | :---: | :---: | :---: |
| **uulock (Native OS Lock)** | **No (OS-level)** | **Yes** | **Automatic** |
| Custom fullscreen PIN overlay | Yes | Yes | Automatic |
| UU Remote client security lock | Doesn't block remote access | No | Manual |
| Manual lock | No | Yes | Easy to forget |

## Highlights

- **True OS-level protection** — Uses Windows `LockWorkStation()` and macOS `login.framework` `SACLockScreenImmediate()` (no Accessibility permission required, no fake overlay).
- **Zero dependencies** — Pure Python standard library + native system APIs/frameworks. No `pip install`, no admin/root privileges required.
- **Zero log decryption** — Only inspects file size growth via `os.stat()` (plus visible window titles on Windows). Never reads account info, tokens, or log contents.
- **Direction-aware on macOS** — `UURemoteServer` (controlled) and `UURemote` (controller) write to completely separate directories; controlling another device from your Mac will **not** trigger a lock.
- **One lock per session** — After unlocking, the active session stays unlocked without nagging you. Re-arms automatically after `8` seconds of silence on disconnect.
- **Single-instance daemon** — Named mutex on Windows, `fcntl.flock` on macOS, plus graceful `--stop` via `.stop_signal` within 1 second.
- **Transparent & auditable** — Distributed as plain source rather than packaged binaries, keeping it tiny and free of antivirus false positives.

## Install with an AI Agent

Copy and paste the prompt for your OS to any local coding agent (Antigravity, Claude Code, Codex, Cursor, etc.):

<details>
<summary><b>Windows Prompt</b></summary>

```text
Please install and verify uulock (https://github.com/jevangao/uulock) on my Windows machine:

1. Check that Python 3.8+ (`python` / `pythonw`, or `py -3`) and `git` are installed.
2. Clone https://github.com/jevangao/uulock.git to a clean local folder (e.g., `%USERPROFILE%\uulock`). Do not install any pip packages — it has zero dependencies.
3. Run `python uu_auto_lock.py --diag` briefly (or inspect `auto_detect_log_dir()`) to verify it finds my UU Remote (`GameViewer\log\server\log`) directory. If it doesn't, help me locate the folder and configure `--log-dir` or the `UU_LOG_DIR` environment variable.
4. Remind me to confirm:
   - Windows Hello numeric PIN is set (Settings -> Accounts -> Sign-in options).
   - Sleep is set to "Never" in Windows Power settings (turning off the display is fine).
   - Remote unlocking works over UU Remote after pressing Win+L.
5. Ask me before starting `启动守护.vbs` in the background or adding its shortcut to `shell:startup`.
```

</details>

<details>
<summary><b>macOS Prompt</b></summary>

```text
Please install and verify uulock (https://github.com/jevangao/uulock) on my Mac:

1. Check that Python 3.9+ (built-in `/usr/bin/python3` or Homebrew `python3`) and `git` are installed.
2. Clone https://github.com/jevangao/uulock.git to a clean local folder (e.g., `~/uulock`). Do not install any pip packages — it has zero dependencies.
3. Run `/usr/bin/python3 uu_auto_lock_mac.py --diag` to confirm:
   - `SACLockScreenImmediate` and `CGSSessionScreenIsLocked` are available.
   - `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/` is detected automatically.
4. Remind me to confirm:
   - Automatic sleep is disabled in System Settings -> Energy / Battery.
   - Remote unlocking works over UU Remote after pressing Control+Command+Q.
   - "Auto-unlock remote PC" is disabled on shared controller devices.
5. Ask me before running `--test` to lock the screen or installing `~/Library/LaunchAgents/com.uuremote.autolock.plist`.
```

</details>

## Quick Start

### Requirements

- **Windows**: Windows 10 / 11, Python 3.8+ (`Add Python to PATH` checked), NetEase UU Remote (`GameViewer`)
- **macOS**: macOS (verified on **macOS 27.2.1 / arm64 + UU Remote 4.51.0**), Python 3.9+ (built-in `/usr/bin/python3` works out of the box), NetEase UU Remote

---

### macOS Setup

#### 1. Prepare macOS
- Disable **automatic sleep** in **System Settings → Energy / Battery** (turning off the display is fine).
- Press **`Control + Command + Q`** once, then verify you can reconnect via UU Remote and unlock with your Mac login password.
- Disable **"Auto-unlock remote PC"** on shared controller devices (or gate it with Face ID / Touch ID).

#### 2. Download uulock
Open **Terminal** and run:

```bash
git clone https://github.com/jevangao/uulock.git ~/uulock
cd ~/uulock
```

> Or download and extract the ZIP from GitHub to any permanent folder (commands below assume `~/uulock`).

#### 3. Test Screen Lock (locks immediately)

```bash
/usr/bin/python3 uu_auto_lock_mac.py --test
```

Expected output (your screen locks immediately):

```text
SACLockScreenImmediate 可用: True
CGSSessionScreenIsLocked 可用: True
锁屏前状态: 未锁屏
已触发系统锁屏，方式: SACLockScreenImmediate
```

#### 4. Verify Detection Signals (optional, does not lock)

```bash
/usr/bin/python3 uu_auto_lock_mac.py --diag
```

After `--- 开始实时监测 ---` appears, test the three cases (network output is sanitized with no IPs, usernames, or account IDs):
- **Incoming connection**: Connect to this Mac from another device → `[TRIGGER]` (`connection_log_controlled_*.slog`) grows immediately.
- **Active session**: `[TRIGGER]` writes roughly every 3 seconds; `[KEEPALIVE]` (`streamer_log_controlled_*.slog`) also grows.
- **Outgoing (controller) test**: Disconnect and connect *from* this Mac to another device → only `[CONTROLLER]` updates, **never** `[TRIGGER]`.

Press **`Control + C`** to exit diagnostic mode.

#### 5. Start the Daemon (choose one)

- **Option A: Foreground (easy for initial testing)**

  ```bash
  cd ~/uulock
  /usr/bin/python3 uu_auto_lock_mac.py
  ```

  Keep the Terminal window open; press **`Control + C`** to stop.

- **Option B: Background (survives closing Terminal)**

  ```bash
  cd ~/uulock
  nohup /usr/bin/python3 uu_auto_lock_mac.py >/dev/null 2>&1 &
  ```

- **Option C: Auto-start at Login (LaunchAgent, recommended)**

  1. Copy the template to `~/Library/LaunchAgents/`:

     ```bash
     cp ~/uulock/com.uuremote.autolock.plist.example ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

  2. Replace `/PATH/TO` with your actual directory path:

     ```bash
     sed -i '' "s|/PATH/TO|$HOME/uulock|g" ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

     > To use Homebrew Python instead of `/usr/bin/python3`, check `which python3` and update the first `<string>` in the plist.

  3. Load and start immediately:

     ```bash
     launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.uuremote.autolock.plist
     ```

#### 6. Check Status & Logs

```bash
# View logs
cat ~/uulock/uu_auto_lock.log

# Follow logs live (Ctrl+C stops tailing only, not the daemon)
tail -f ~/uulock/uu_auto_lock.log

# Check LaunchAgent status (Option C)
launchctl print gui/$(id -u)/com.uuremote.autolock | head -n 20
```

#### 7. Stop & Uninstall

- **Foreground (Option A)**: Press **`Control + C`** in the running Terminal window.
- **Background (Option B)**: Run from any Terminal:

  ```bash
  /usr/bin/python3 ~/uulock/uu_auto_lock_mac.py --stop
  ```

  Exits gracefully within 1 second (`守护进程已优雅退出。`).

- **LaunchAgent (Option C)**:

  ```bash
  # Stop and disable auto-start at login
  launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.uuremote.autolock.plist

  # Optional: remove the plist file (keeps ~/uulock intact)
  rm -f ~/Library/LaunchAgents/com.uuremote.autolock.plist
  ```

  > Run `bootstrap` again whenever you want to re-enable it.

#### 8. [Tier 2 · Optional] Emergency Disconnect & Lock Shortcut

> **Security Tier 2 (Optional):** Most users only need **Tier 1 (auto system lock)** above—you do **not** need to force-quit UU Remote. Only set this up if you want stricter protection against mouse interference after unlocking.

If your desktop is already unlocked and someone is interfering with your mouse so you can't click "End Control", import the included Apple-signed shortcut **`紧急断开UU远程.shortcut`** (does **not** turn off Wi-Fi, so downloads/calls keep running):

Plaintext shell script inside the shortcut:

```bash
pkill -9 UURemoteServer 2>/dev/null || true
pkill -9 UURemote 2>/dev/null || true
/usr/bin/python3 -c 'import ctypes; ctypes.CDLL("/System/Library/PrivateFrameworks/login.framework/Versions/Current/login").SACLockScreenImmediate()' 2>/dev/null || pmset displaysleepnow
```

Setup:
1. Double-click **`紧急断开UU远程.shortcut`** (or run `open ~/uulock/紧急断开UU远程.shortcut`) and click **Add Shortcut**.
2. Open **Shortcuts → Settings → Advanced** and enable **Allow Running Scripts**.
3. Open **紧急断开UU远程** → click **ⓘ (Info)** on the right → check **Use as Quick Action** → click **Add Keyboard Shortcut**. Recommended combo: **`Control + Option + Command + X`** (`⌃ ⌥ ⌘ X`, easy left-hand blind press with no default macOS conflict).

Press **`⌃ ⌥ ⌘ X`** anytime to immediately kill UU Remote and drop straight back to the macOS lock screen.

---

### Windows Setup

1. **Prepare Windows**
   - Set a numeric **PIN** in **Settings → Accounts → Sign-in options**.
   - Set **Sleep** to **Never** in Power settings (turning off the monitor is fine).
   - Verify once that after pressing `Win + L`, you can reconnect via UU Remote and enter your Windows PIN to unlock.
   - Disable **"Auto-unlock remote PC"** on shared controller devices (or gate it with Face ID / fingerprint).

2. **Download uulock**

   ```powershell
   git clone https://github.com/jevangao/uulock.git
   cd uulock
   ```

   Or download the ZIP from the GitHub repository page and extract it.

3. **Verify detection signals**

   Double-click **`检测自检.bat`** (or run `python uu_auto_lock.py --diag`), then connect once from another device via UU Remote. Confirm you see:

   ```text
   [HH:MM:SS] TRIGGER(将触发系统锁屏) -> connection_log_controlled_....slog (+XXXXB)
   ```

   Press `Ctrl + C` to exit self-check.

4. **Start & stop the background daemon**
   - **Start**: Double-click **`启动守护.vbs`** (runs windowless via `pythonw.exe`).
   - **Stop**: Double-click **`停止守护.bat`**.

5. **Optional: Run at startup**

   Press `Win + R`, enter `shell:startup`, and place a shortcut to **`启动守护.vbs`** inside that folder.

6. **[Tier 2 · Optional] Emergency Disconnect & Lock Shortcut (keeps Wi-Fi on)**

   > **Security Tier 2 (Optional):** Most users only need **Tier 1 (auto system lock)**—no force-quit required. Use this only if you want stricter protection (e.g., kicking someone off if they grab your mouse after unlocking). If you play games or prefer not to register a global hotkey, launch with `--no-hotkey`.

   While the daemon is running, press **`Ctrl + Alt + Shift + X`** from any window to immediately attempt closing UU Remote and trigger **`Win + L`** (does **not** turn off Wi-Fi or disrupt downloads/calls).

   - **Customize or disable**:
     - Custom combo: `python uu_auto_lock.py --hotkey "ctrl+alt+x"`
     - Disable hotkey: `python uu_auto_lock.py --no-hotkey`
     - One-shot trigger via CLI: `python uu_auto_lock.py --panic`
   - **Standalone fallback (works even if the daemon isn't running)**: Double-click **`紧急断开.bat`**.
   - **Conflict safety**: If the hotkey is already used by another app, `uulock` logs a warning and keeps the auto-lock daemon running normally. Stopping the daemon via `停止守护.bat` / `--stop` cleanly unregisters the hotkey.
   - **Privilege note & macOS comparison (verified on Windows 11 Build 26300 + GameViewer 4.52.0)**:
     - Unlike macOS (where `UURemoteServer` runs as the normal user and can be force-killed directly), Windows runs `GameViewerServer.exe`, `GameViewerHealthd.exe`, and `GameViewerService.exe` elevated/SYSTEM (`ERROR_ACCESS_DENIED` without admin rights).
     - **Standard user mode (default)**: Force-quits `GameViewer.exe` (UI client) and **immediately locks Windows (`Win + L`)** back to your PIN screen—the remote user cannot control your desktop without your PIN, and you can still reconnect remotely later.
     - **Admin mode (optional hard-disconnect)**: To also force-terminate `GameViewerServer.exe` / `GameViewerHealthd.exe`, right-click **`紧急断开.bat`** → **Run as administrator**. *(Note: if `GameViewerService` does not auto-restart the server, you'll need to reopen UU Remote locally to reconnect later.)*
     - **Optional: Elevated hotkey with no UAC prompts**: If you want **`Ctrl + Alt + Shift + X`** itself to terminate `GameViewerServer.exe` without a UAC popup every time, create a **Task Scheduler** task running `pythonw.exe` with argument `"C:\path\to\uulock\uu_auto_lock.py"`, triggered **At log on**, with **Run with highest privileges** checked.

## How It Works

```mermaid
stateDiagram-v2
    [*] --> Armed: Start daemon (3s grace period)
    Armed --> Active: Trigger signal detected -> OS Lock Screen
    Active --> Active: Trigger / Keepalive signal (session active)
    Active --> Armed: Quiet for idle_reset_sec (default 8s)
```

| Platform | Log Directory | Trigger Signals | Keepalive Signal | Poll Interval |
| --- | --- | --- | --- | --- |
| **Windows** | `GameViewer\log\server\log\` (auto-detected) | `connection_log_controlled*.slog`, `Nevaudiosdk*.slog`, controlled overlay window | `streamer_log_controlled*.slog` | `0.5s` |
| **macOS** | `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/` (dynamic per UID) | `connection_log_controlled*.slog` (reserves `Nevaudiosdk*.slog`) | `streamer_log_controlled*.slog` | `0.25s` |

### Key macOS Findings (Real-Device Verified)
1. **Controller vs. controlled are physically isolated**: `UURemoteServer` (controlled) writes to `/Users/Shared/UURemote/<uid>/com.netease.uuremote.server/Logs/Streamer/*_controlled_*.slog`, while `UURemote` (controller) writes to `~/Library/Application Support/com.netease.uuremote/Logs/streamerLog/*_controller*.slog`. Outgoing connections never trigger a lock.
2. **Why `streamer_log_controlled` is keepalive-only**: When idle, `streamer_log_controlled_*.slog` emits small heartbeat writes (~`+221 B`) roughly every 3 minutes, whereas `connection_log_controlled_*.slog` stays at `0` bytes growth for 4+ hours.
3. **Reconnect window**: During an active session, `connection_log_controlled_*.slog` writes roughly every 3 seconds (1–7 KB). After disconnect, `streamer_log_controlled_*.slog` may flush trailing bytes for 2–6 seconds, so re-arming completes roughly **8–14 seconds** after disconnecting.
4. **Restart safety**: Tracks `/Users/Shared/UURemote/Shared/.active_pid` (with `pgrep -x UURemoteServer` fallback) and fresh file headers so server restarts never trigger false locks.

## CLI Reference

| Command (`python uu_auto_lock.py` on Windows / `/usr/bin/python3 uu_auto_lock_mac.py` on macOS) | Platform | Description |
| --- | :---: | --- |
| *(no args)* | Win / macOS | Start the guard daemon |
| `--diag` | Win / macOS | Real-time log deltas + GameViewer windows (Win) / sanitized network summary (macOS) |
| `--test` | Win / macOS | Immediately trigger the OS lock screen once |
| `--panic` | Windows | Immediately force-kill UU Remote and lock Windows (keeps Wi-Fi on) |
| `--hotkey "ctrl+alt+x"` | Windows | Custom emergency global hotkey (default: `ctrl+alt+shift+x`) |
| `--no-hotkey` | Windows | Disable the global emergency hotkey (auto-lock still runs) |
| `--stop` | Win / macOS | Gracefully stop the running daemon via `.stop_signal` within 1s (unregisters hotkey on Win) |
| `--idle-reset 20` | Win / macOS | Custom quiet duration (seconds) before re-arming (default: `8`) |
| `--log-dir "<path>"` | Windows | Override the `GameViewer\log\server\log` directory (or set `UU_LOG_DIR`) |

## Repository Structure

```text
uulock/
├── uu_auto_lock.py                     # Windows detector, state machine, and Win32 lock trigger
├── 启动守护.vbs                         # Windows silent windowless launcher (pythonw / pyw -3)
├── 停止守护.bat                         # Windows graceful stop helper
├── 检测自检.bat                         # Windows interactive diagnostic monitor
├── 紧急断开.bat                         # Windows standalone emergency disconnect & lock fallback
├── uu_auto_lock_mac.py                 # macOS detector, state machine, and SACLockScreenImmediate trigger
├── com.uuremote.autolock.plist.example # macOS LaunchAgent template (placeholder paths)
├── 紧急断开UU远程.shortcut             # macOS emergency disconnect & lock shortcut (signed, keeps Wi-Fi on)
├── README.md                           # English documentation
├── README.zh-CN.md                     # Chinese documentation
└── LICENSE                             # MIT License
```

## Privacy & Security

- **No network requests** — Runs 100% offline.
- **No credential handling** — Never touches UU Remote configs, accounts, or OS passwords.
- **No log reading** — Uses `os.stat()` file sizes only; macOS `--diag` network summaries hide all IP addresses.
- **No admin/root required** — Operates entirely within standard user permissions.
- **Local audit log** — Writes timestamps and trigger deltas only to `uu_auto_lock.log` (gitignored, auto-truncated above 1 MB).

> **Note:** On shared UU Remote accounts, **uulock** prevents unauthorized desktop control once connected, but does not prevent another device on the same account from seeing your machine online or initiating file/setting actions inside the UU client. When possible, isolate your personal computer on its own UU Remote account and enable UU Remote's **client security lock**.

## FAQ

<details>
<summary><b>I disconnected and immediately reconnected, and it didn't lock again.</b></summary>
Wait until the daemon re-arms: at least <code>8</code> seconds on Windows, or roughly <b>10–14 seconds</b> on macOS (due to 2–6s of trailing <code>streamer_log_controlled</code> writes). Check <code>uu_auto_lock.log</code> for the exact <code>已重新布防</code> timestamp.
</details>

<details>
<summary><b>On macOS, <code>--stop</code> says no running daemon was detected.</b></summary>
If you started <code>/usr/bin/python3 uu_auto_lock_mac.py</code> in the foreground and pressed <code>Ctrl + C</code>, it already exited gracefully. Use <code>--stop</code> when the daemon is running in the background (via <code>nohup ... &amp;</code>) or from a second Terminal tab.
</details>

<details>
<summary><b>It re-locked while I was idle during an active remote session.</b></summary>
Increase <code>IDLE_RESET_SEC</code> at the top of the script (e.g., to <code>20</code>–<code>30</code>), or start with <code>--idle-reset 25</code>.
</details>

<details>
<summary><b>Will controlling another device from my Mac trigger a false lock?</b></summary>
No. On macOS, controller logs live in a completely separate directory from <code>UURemoteServer</code> controlled logs, so outgoing sessions never trigger a lock.
</details>

<details>
<summary><b>Why are there no prebuilt <code>.exe</code> / <code>.app</code> binaries?</b></summary>
Both scripts are compact, zero-dependency pure standard-library Python files. Shipping raw source keeps them transparent, auditable, and tiny—whereas packaged binaries calling system lock APIs frequently trigger false positives.
</details>

<details>
<summary><b>Windows couldn't find my UU Remote log directory.</b></summary>
Locate <code>GameViewer\log\server\log</code> under your UU Remote install path and pass <code>--log-dir "your\path"</code> (or set <code>UU_LOG_DIR</code>).
</details>

## Disclaimer

This tool is an independent, unofficial utility and is not affiliated with or endorsed by NetEase. Future updates to UU Remote (`GameViewer`) may change log paths, filenames, or window titles—if detection breaks, run `--diag` and open an Issue.

## License

Released under the [MIT License](./LICENSE).