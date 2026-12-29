<div align="center">

# uulock

**Auto-lock Windows (`Win + L`) the moment someone connects via NetEase UU Remote (GameViewer).**

**检测到网易 UU远程（GameViewer）被控连入时，自动触发 Windows 系统锁屏（`Win + L`）。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg)](#requirements)
[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)](#requirements)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-2EA44F.svg)](#highlights)

[English](./README.md) · [简体中文](./README.zh-CN.md)

</div>

---

## Why uulock?

When you share a **NetEase UU Remote (GameViewer)** account with others—family, teammates, or friends—any logged-in device can connect directly to your PC without a secondary prompt. Leaving the desktop unlocked exposes your files and sessions; locking manually every time is easy to forget.

**uulock** solves this in the simplest, safest way possible: keep your PC unlocked while you work, and the instant an incoming UU Remote session starts, **uulock** calls Windows' native `LockWorkStation()` API—requiring your own Windows Hello **PIN / password** before anyone can touch the desktop.

| Approach | Bypassable with `Alt+Tab` / Task Manager? | Works with Shared Account? | Effort |
| --- | :---: | :---: | :---: |
| **uulock (System `Win + L`)** | **No (OS-level)** | **Yes** | **Automatic** |
| Custom fullscreen PIN overlay | Yes | Yes | Automatic |
| UU Remote client security lock | Doesn't block remote access | No | Manual |
| Manual `Win + L` | No | Yes | Easy to forget |

## Highlights

- **True OS-level protection** — Calls Windows `LockWorkStation()`, not a fake overlay. Nobody can bypass the lock screen with shortcuts or Task Manager.
- **Zero dependencies** — A single Python file using only the standard library and Win32 APIs via `ctypes`. No `pip install`, no admin privileges required.
- **Zero log decryption** — Only inspects file size growth via `os.stat()` and visible window titles. Never reads account info, tokens, or log contents.
- **Automatic path discovery** — Locates `GameViewer\log\server\log` automatically via running process path, Windows Uninstall registry, and common drive paths (overrideable via `--log-dir` or `UU_LOG_DIR`).
- **One lock per session** — After unlocking, the active session stays unlocked without nagging you. Re-arms automatically after `8` seconds of silence on disconnect.
- **Silent background daemon** — Single-instance mutex prevents duplicates; starts windowless via `启动守护.vbs`.
- **Transparent & auditable** — Distributed as plain source rather than a PyInstaller `.exe`, keeping it tiny and free of antivirus false positives.

## Install with an AI Agent

Copy and paste the prompt below to any local coding agent (Antigravity, Claude Code, Codex, Cursor, etc.):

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

## Quick Start

### Requirements

- Windows 10 / 11
- Python 3.8+ (with `Add Python to PATH` checked)
- NetEase UU Remote (`GameViewer`) installed on the host PC

### Setup

1. **Prepare Windows**
   - Set a numeric **PIN** in **Settings → Accounts → Sign-in options**.
   - Set **Sleep** to **Never** in Power settings (turning off the monitor is fine).
   - Verify once that after pressing `Win + L`, you can reconnect via UU Remote and enter your Windows PIN to unlock.
   - Make sure **"Auto-unlock remote PC" (自动解锁被控端)** is disabled (or gated by Face ID / fingerprint) on shared controller devices.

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

4. **Start silently in the background**

   Double-click **`启动守护.vbs`** (runs windowless via `pythonw.exe`).

   To stop the daemon, double-click **`停止守护.bat`**.

5. **Optional: Run at startup**

   Press `Win + R`, enter `shell:startup`, and place a shortcut to **`启动守护.vbs`** inside that folder.

## How It Works

```mermaid
stateDiagram-v2
    [*] --> Armed: Start daemon (3s grace period)
    Armed --> Active: Trigger signal detected -> LockWorkStation()
    Active --> Active: Keepalive signal (session still running)
    Active --> Armed: Quiet for idle_reset_sec (default 8s)
```

Every `0.5s`, **uulock** checks two lightweight signal groups:

- **Trigger signals** (locks the PC when `Armed`):
  - Growth in `connection_log_controlled*.slog`
  - Growth in `Nevaudiosdk*.slog`
  - Visible window owned by `GameViewerServer.exe` / `GameViewer.exe` matching controlled-state keywords
- **Keepalive signal** (keeps the current session from re-locking):
  - Growth in `streamer_log_controlled*.slog`

Rotated archive logs (e.g. `*.1.slog`, `*.2.slog`) are automatically skipped. If `GameViewerServer.exe` restarts, newly created log files won't cause a false trigger.

## CLI Reference

| Command | Description |
| --- | --- |
| `python uu_auto_lock.py` | Start the background guard daemon |
| `python uu_auto_lock.py --diag` | Print real-time log deltas and GameViewer windows |
| `python uu_auto_lock.py --test` | Immediately trigger Windows lock screen once |
| `python uu_auto_lock.py --stop` | Gracefully stop the running daemon |
| `python uu_auto_lock.py --log-dir "<path>"` | Override the `GameViewer\log\server\log` directory |
| `python uu_auto_lock.py --idle-reset 20` | Custom quiet duration (seconds) before re-arming (default: `8`) |

You can also set the environment variable `UU_LOG_DIR` instead of passing `--log-dir`.

## Repository Structure

```text
uulock/
├── uu_auto_lock.py     # Core detector, state machine, and Win32 lock trigger
├── 启动守护.vbs         # Silent windowless launcher (pythonw / pyw -3)
├── 停止守护.bat         # Graceful stop helper
├── 检测自检.bat         # Interactive diagnostic monitor
├── README.md           # English documentation
├── README.zh-CN.md     # Chinese documentation
└── LICENSE             # MIT License
```

## Privacy & Security

- **No network requests** — Runs 100% offline.
- **No credential handling** — Never touches UU Remote configs, accounts, or Windows passwords.
- **No log reading** — Uses `os.stat()` file sizes only; never opens `.slog` contents.
- **No admin required** — Operates entirely within standard user permissions.
- **Local audit log** — Writes timestamps and trigger reasons only to `uu_auto_lock.log` (gitignored, auto-truncated above 1 MB).

> **Note:** On shared UU Remote accounts, **uulock** prevents unauthorized desktop control once connected, but does not prevent another device on the same account from seeing your machine online or initiating file/setting actions inside the UU client. When possible, isolate your personal PC on its own UU Remote account and enable UU Remote's **client security lock**.

## FAQ

<details>
<summary><b>I disconnected and immediately reconnected, and it didn't lock again.</b></summary>
Wait at least <code>8</code> seconds after disconnecting so logs stop flushing and the daemon re-arms. Check <code>uu_auto_lock.log</code> to see the exact <code>已重新布防</code> timestamp.
</details>

<details>
<summary><b>It re-locked while I was idle during an active remote session.</b></summary>
Increase <code>IDLE_RESET_SEC</code> at the top of <code>uu_auto_lock.py</code> (e.g., to <code>20</code>–<code>30</code>), or start with <code>--idle-reset 25</code>.
</details>

<details>
<summary><b>Why is there no prebuilt <code>.exe</code> release?</b></summary>
<code>uulock</code> is a single ~380-line pure standard-library Python script. Shipping raw source keeps it transparent, auditable, and tiny—whereas PyInstaller binaries bundling <code>LockWorkStation</code> / <code>OpenProcess</code> frequently trigger antivirus false positives.
</details>

<details>
<summary><b>It couldn't find my UU Remote log directory.</b></summary>
Locate <code>GameViewer\log\server\log</code> under your UU Remote install path and pass <code>--log-dir "your\path"</code> (or set <code>UU_LOG_DIR</code>).
</details>

## Disclaimer

This tool is an independent, unofficial utility and is not affiliated with or endorsed by NetEase. Future updates to UU Remote (`GameViewer`) may change log filenames or window titles—if detection breaks, run `检测自检.bat` and open an Issue.

## License

Released under the [MIT License](./LICENSE).
