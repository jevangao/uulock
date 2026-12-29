# -*- coding: utf-8 -*-
"""
UU远程（GameViewer）被控自动触发 Windows 系统锁屏（Win+L）
零第三方依赖，仅使用 Python 标准库 + Windows API。

用法：
  python uu_auto_lock.py                    # 启动后台守护
  python uu_auto_lock.py --log-dir <路径>   # 手动指定 server 日志目录
  python uu_auto_lock.py --diag             # 实时自检（查看日志变化与浮窗）
  python uu_auto_lock.py --test             # 立即测试一次 Windows 系统锁屏
  python uu_auto_lock.py --stop             # 停止后台守护
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import datetime
import glob
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

if sys.platform == "win32":
    import winreg

APP_DIR = Path(__file__).resolve().parent
STOP_FILE = APP_DIR / ".stop_signal"
LOG_PATH = APP_DIR / "uu_auto_lock.log"
MUTEX_NAME = "Global\\UURemoteAutoSystemLock_SingleInstance_v1"

# 可按需调整的参数
LOG_DIR = ""              # 留空自动探测（支持环境变量 UU_LOG_DIR 或 --log-dir 参数）
POLL_INTERVAL_SEC = 0.5   # 检测间隔（秒）
IDLE_RESET_SEC = 8        # 断开后连续安静多少秒重新布防
MIN_LOG_DELTA_BYTES = 1   # 日志至少增长多少字节才算有活动
STARTUP_GRACE_SEC = 3.0   # 启动宽限期，避免刚启动就误触发

DEFAULT_LOG_CANDIDATES = [
    r"C:\Program Files\Netease\GameViewer\log\server\log",
    r"C:\Program Files (x86)\Netease\GameViewer\log\server\log",
    r"D:\Netease\GameViewer\log\server\log",
    r"C:\ProgramData\Netease\GameViewer\log\server\log",
]

TARGET_PROCESS_NAMES = {"gameviewerserver.exe", "gameviewer.exe"}

CONTROLLED_KEYWORDS = [
    "正在被",
    "被控",
    "远控中",
    "远程控制中",
    "远程协助中",
    "断开连接",
    "结束控制",
]

IGNORED_WINDOW_TITLES = {"uu远程", "网易uu远程", "gameviewer", "uuremote"}


# ---------------------------------------------------------------------------
# Win32 API
# ---------------------------------------------------------------------------

def lock_windows() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception:
        return False


def is_desktop_locked() -> bool:
    if sys.platform != "win32":
        return False
    u32 = ctypes.windll.user32
    DESKTOP_SWITCHDESKTOP = 0x0100
    hdesk = u32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not hdesk:
        return True
    try:
        return not bool(u32.SwitchDesktop(hdesk))
    finally:
        u32.CloseDesktop(hdesk)


def acquire_single_instance_mutex() -> Optional[int]:
    if sys.platform != "win32":
        return 1
    k32 = ctypes.windll.kernel32
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None
    if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        k32.CloseHandle(handle)
        return None
    return handle


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(wintypes.ULONG)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def find_target_pids(target_names: Set[str]) -> Dict[int, str]:
    result: Dict[int, str] = {}
    if sys.platform != "win32":
        return result
    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return result
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile.lower() in target_names:
                    result[int(entry.th32ProcessID)] = entry.szExeFile
                if not k32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)
    return result


def get_process_exe_path(pid: int) -> Optional[str]:
    if sys.platform != "win32":
        return None
    k32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    hproc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hproc:
        return None
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if k32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        k32.CloseHandle(hproc)
    return None


def get_visible_windows_for_pids(pid_map: Dict[int, str]) -> List[Tuple[int, str, str]]:
    found: List[Tuple[int, str, str]] = []
    if sys.platform != "win32" or not pid_map:
        return found
    u32 = ctypes.windll.user32
    cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        try:
            if not u32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_int = int(pid.value)
            if pid_int not in pid_map:
                return True
            length = u32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            u32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if title:
                found.append((pid_int, pid_map[pid_int], title))
        except Exception:
            pass
        return True

    u32.EnumWindows(cb_type(callback), 0)
    return found


# ---------------------------------------------------------------------------
# 自动探测 UU远程 日志目录
# ---------------------------------------------------------------------------

def _log_dir_from_install_root(root: Path) -> Optional[str]:
    candidates = [
        root / "log" / "server" / "log",
        root / "GameViewer" / "log" / "server" / "log",
    ]
    for cand in candidates:
        if cand.is_dir():
            return str(cand)
    return None


def _detect_from_running_process() -> Optional[str]:
    pid_map = find_target_pids(TARGET_PROCESS_NAMES)
    for pid in pid_map:
        exe = get_process_exe_path(pid)
        if not exe:
            continue
        p = Path(exe)
        for base in (p.parent, p.parent.parent):
            found = _log_dir_from_install_root(base)
            if found:
                return found
    return None


def _detect_from_registry() -> Optional[str]:
    if sys.platform != "win32":
        return None
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, subkey in roots:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, name) as app_key:
                            disp = ""
                            try:
                                disp = str(winreg.QueryValueEx(app_key, "DisplayName")[0])
                            except OSError:
                                pass
                            if not any(k in disp.lower() for k in ("uu远程", "gameviewer", "uuremote")):
                                continue
                            for val_name in ("InstallLocation", "DisplayIcon", "UninstallString"):
                                try:
                                    raw = str(winreg.QueryValueEx(app_key, val_name)[0]).strip().strip('"')
                                    if "," in raw:
                                        raw = raw.split(",", 1)[0].strip().strip('"')
                                    path = Path(raw)
                                    base = path if path.is_dir() else path.parent
                                    for candidate_root in (base, base.parent):
                                        found = _log_dir_from_install_root(candidate_root)
                                        if found:
                                            return found
                                except OSError:
                                    continue
                    except OSError:
                        continue
        except OSError:
            continue
    return None


def _detect_from_common_drives() -> Optional[str]:
    for path in DEFAULT_LOG_CANDIDATES:
        if os.path.isdir(path):
            return path
    if sys.platform == "win32":
        for letter in "CDEFGHIJ":
            for rel in (
                r"uuyc\GameViewer\log\server\log",
                r"Netease\GameViewer\log\server\log",
                r"GameViewer\log\server\log",
                r"Program Files\Netease\GameViewer\log\server\log",
                r"Program Files (x86)\Netease\GameViewer\log\server\log",
            ):
                cand = f"{letter}:\\{rel}"
                if os.path.isdir(cand):
                    return cand
    return None


def auto_detect_log_dir(override: str = "") -> str:
    for explicit in (override, os.environ.get("UU_LOG_DIR", ""), LOG_DIR):
        if explicit and os.path.isdir(explicit):
            return explicit
    return (
        _detect_from_running_process()
        or _detect_from_registry()
        or _detect_from_common_drives()
        or DEFAULT_LOG_CANDIDATES[0]
    )


# ---------------------------------------------------------------------------
# 日志与检测器
# ---------------------------------------------------------------------------

def log_event(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1024 * 1024:
            LOG_PATH.write_text("", encoding="utf-8")
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


class UURemoteDetector:
    """
    通过 os.stat() 监测日志体积变化 + 浮窗标题检测被控连接（无需管理员权限，无需解密日志）：
      - 触发锁屏: connection_log_controlled*.slog / Nevaudiosdk*.slog 增长，或被控浮窗出现
      - 会话保活: streamer_log_controlled*.slog 增长（防止使用途中重复锁屏）
    """

    def __init__(self, log_dir: str) -> None:
        self.log_dir = log_dir
        self._conn_sizes: Dict[str, int] = {}
        self._audio_sizes: Dict[str, int] = {}
        self._stream_sizes: Dict[str, int] = {}
        self._server_pids: Set[int] = set()
        self._initialized = False

    def _stat_pattern(self, pattern: str) -> Dict[str, int]:
        result: Dict[str, int] = {}
        if not self.log_dir or not os.path.isdir(self.log_dir):
            return result
        try:
            for path in glob.glob(os.path.join(self.log_dir, pattern)):
                base = os.path.basename(path)
                parts = base.split(".")
                if len(parts) >= 3 and parts[-2].isdigit():
                    continue  # 跳过已轮转旧分片 (*.1.slog 等)
                try:
                    result[base] = os.stat(path).st_size
                except OSError:
                    continue
        except OSError:
            pass
        return result

    @staticmethod
    def _diff(old: Dict[str, int], new: Dict[str, int], count_new: bool) -> Tuple[int, List[str]]:
        total = 0
        details: List[str] = []
        for name, size in new.items():
            if name not in old:
                if count_new and size > 0:
                    total += size
                    details.append(f"新文件 {name} (+{size}B)")
                continue
            if size > old[name]:
                delta = size - old[name]
                total += delta
                details.append(f"{name} (+{delta}B)")
        return total, details

    def reset_baseline(self) -> None:
        self._conn_sizes = self._stat_pattern("connection_log_controlled*.slog")
        self._audio_sizes = self._stat_pattern("Nevaudiosdk*.slog")
        self._stream_sizes = self._stat_pattern("streamer_log_controlled*.slog")
        self._server_pids = set(find_target_pids({"gameviewerserver.exe"}).keys())
        self._initialized = True

    def poll(self) -> Tuple[bool, bool, List[str]]:
        if not self._initialized:
            self.reset_baseline()
            return False, False, []

        pid_map = find_target_pids(TARGET_PROCESS_NAMES)
        cur_server_pids = {p for p, n in pid_map.items() if n.lower() == "gameviewerserver.exe"}
        server_restarted = bool(cur_server_pids - self._server_pids)
        self._server_pids = cur_server_pids

        new_conn = self._stat_pattern("connection_log_controlled*.slog")
        new_audio = self._stat_pattern("Nevaudiosdk*.slog")
        new_stream = self._stat_pattern("streamer_log_controlled*.slog")

        count_new = not server_restarted
        conn_d, conn_info = self._diff(self._conn_sizes, new_conn, count_new)
        audio_d, audio_info = self._diff(self._audio_sizes, new_audio, count_new)
        stream_d, stream_info = self._diff(self._stream_sizes, new_stream, count_new)

        self._conn_sizes = new_conn
        self._audio_sizes = new_audio
        self._stream_sizes = new_stream

        triggered = False
        alive = False
        reasons: List[str] = []

        if conn_d >= MIN_LOG_DELTA_BYTES:
            triggered = alive = True
            reasons.extend(conn_info)

        if audio_d >= MIN_LOG_DELTA_BYTES:
            triggered = alive = True
            reasons.extend(audio_info)

        if stream_d >= MIN_LOG_DELTA_BYTES:
            alive = True
            reasons.extend([f"[保活] {s}" for s in stream_info])

        for pid, proc_name, title in get_visible_windows_for_pids(pid_map):
            t_low = title.lower()
            if t_low in IGNORED_WINDOW_TITLES:
                continue
            if any(kw in t_low for kw in CONTROLLED_KEYWORDS):
                triggered = alive = True
                reasons.append(f"浮窗 {proc_name}({pid}): {title}")

        return triggered, alive, reasons


# ---------------------------------------------------------------------------
# 主循环与辅助模式
# ---------------------------------------------------------------------------

def run_daemon(log_dir_override: str = "", idle_reset_sec: int = IDLE_RESET_SEC) -> None:
    mutex = acquire_single_instance_mutex()
    if mutex is None:
        log_event("已有守护实例在运行，跳过重复启动")
        return

    if STOP_FILE.exists():
        try:
            STOP_FILE.unlink()
        except Exception:
            pass

    log_dir = auto_detect_log_dir(log_dir_override)
    detector = UURemoteDetector(log_dir)
    detector.reset_baseline()

    armed = True
    last_activity_ts = 0.0
    grace_until = time.time() + STARTUP_GRACE_SEC

    log_event(f"守护启动 | 日志目录={log_dir} | 空闲重置={idle_reset_sec}s")

    while True:
        if STOP_FILE.exists():
            try:
                STOP_FILE.unlink()
            except Exception:
                pass
            log_event("收到停止信号，守护退出")
            return

        try:
            triggered, alive, reasons = detector.poll()
            now = time.time()

            if now >= grace_until:
                if armed:
                    if triggered:
                        if not is_desktop_locked():
                            ok = lock_windows()
                            log_event(f"检测到被控 -> 已触发系统锁屏({ok}): {' | '.join(reasons)}")
                        else:
                            log_event(f"检测到被控 -> 当前已是系统锁屏状态: {' | '.join(reasons)}")
                        armed = False
                        last_activity_ts = now
                else:
                    if alive:
                        last_activity_ts = now
                    elif now - last_activity_ts >= idle_reset_sec:
                        armed = True
                        log_event(f"连续 {idle_reset_sec}s 无远控活动，已重新布防")
        except Exception as exc:
            log_event(f"轮询异常: {exc}")

        time.sleep(POLL_INTERVAL_SEC)


def run_diag(log_dir_override: str = "") -> None:
    log_dir = auto_detect_log_dir(log_dir_override)
    det = UURemoteDetector(log_dir)
    det.reset_baseline()
    print("=== UU远程 被控自动锁屏 - 自检模式 ===")
    print(f"日志目录: {log_dir} (存在: {os.path.isdir(log_dir)})")
    print(
        f"基线文件数: connection={len(det._conn_sizes)}, "
        f"audio={len(det._audio_sizes)}, streamer={len(det._stream_sizes)}"
    )
    print("请用另一台设备通过 UU远程 连一下电脑，观察下方是否出现 TRIGGER（按 Ctrl+C 退出）。\n")
    try:
        while True:
            pid_map = find_target_pids(TARGET_PROCESS_NAMES)
            wins = get_visible_windows_for_pids(pid_map)
            triggered, alive, reasons = det.poll()
            ts = datetime.datetime.now().strftime("%H:%M:%S")
            if triggered or alive:
                tag = "TRIGGER(将触发系统锁屏)" if triggered else "ALIVE(保活)"
                print(f"[{ts}] {tag} -> {' | '.join(reasons)}")
            else:
                titles = [f"{pn}:{t}" for _, pn, t in wins]
                print(f"[{ts}] 空闲 | 进程数={len(pid_map)} | 可见窗口={titles or '无'}")
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n自检结束。")


def main() -> None:
    parser = argparse.ArgumentParser(description="UU远程被控自动触发 Windows 系统锁屏（Win+L）")
    parser.add_argument("--diag", action="store_true", help="实时自检模式")
    parser.add_argument("--test", action="store_true", help="立即测试一次系统锁屏")
    parser.add_argument("--stop", action="store_true", help="停止正在运行的守护进程")
    parser.add_argument("--log-dir", default="", help="手动指定 UU远程 server 日志目录")
    parser.add_argument("--idle-reset", type=int, default=IDLE_RESET_SEC, help="断开后重新布防的安静秒数")
    args = parser.parse_args()

    if args.stop:
        STOP_FILE.write_text("stop", encoding="utf-8")
        print("已发送停止信号，守护进程将在 1 秒内退出。")
    elif args.diag:
        run_diag(args.log_dir)
    elif args.test:
        lock_windows()
    else:
        run_daemon(args.log_dir, max(3, args.idle_reset))


if __name__ == "__main__":
    main()
