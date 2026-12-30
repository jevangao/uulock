# -*- coding: utf-8 -*-
"""
UU远程（GameViewer）被控自动触发 Windows 系统锁屏（Win+L）
并支持全局快捷键（默认 Ctrl+Alt+Shift+X）一键紧急断开 UU远程 并锁屏（不断网）。
零第三方依赖，仅使用 Python 标准库 + Windows API。

用法：
  python uu_auto_lock.py                         # 启动后台守护（含全局热键）
  python uu_auto_lock.py --hotkey "ctrl+alt+x"   # 自定义紧急断开全局热键
  python uu_auto_lock.py --no-hotkey             # 仅自动锁屏，不注册全局热键
  python uu_auto_lock.py --panic                 # 立即强退 UU远程 并锁屏
  python uu_auto_lock.py --log-dir <路径>        # 手动指定 server 日志目录
  python uu_auto_lock.py --diag                  # 实时自检（查看日志变化与浮窗）
  python uu_auto_lock.py --test                  # 立即测试一次 Windows 系统锁屏
  python uu_auto_lock.py --stop                  # 停止后台守护（同时注销全局热键）
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import datetime
import glob
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

if sys.platform == "win32":
    import winreg

APP_DIR = Path(__file__).resolve().parent
STOP_FILE = APP_DIR / ".stop_signal"
LOG_PATH = APP_DIR / "uu_auto_lock.log"
MUTEX_NAME = "Global\\UURemoteAutoSystemLock_SingleInstance_v1"

# 可按需调整的参数
LOG_DIR = ""                  # 留空自动探测（支持环境变量 UU_LOG_DIR 或 --log-dir 参数）
POLL_INTERVAL_SEC = 0.5       # 检测间隔（秒）
IDLE_RESET_SEC = 8            # 断开后连续安静多少秒重新布防
MIN_LOG_DELTA_BYTES = 1       # 日志至少增长多少字节才算有活动
STARTUP_GRACE_SEC = 3.0       # 启动宽限期，避免刚启动就误触发
DEFAULT_HOTKEY = "ctrl+alt+shift+x"
PANIC_TIMEOUT_SEC = 1.5       # taskkill 超时上限（保证 LockWorkStation 永远快速执行）
PANIC_COOLDOWN_SEC = 3.0      # 紧急断开后短暂屏蔽残留尾写

# 紧急断开目标进程（实测 GameViewer 4.52.0：GameViewer.exe 普通权限可杀；
# GameViewerServer.exe / GameViewerHealthd.exe 需管理员权限，但 LockWorkStation 普通权限始终 100% 生效）
PANIC_PROCESS_NAMES = (
    "GameViewerServer.exe",
    "GameViewerHealthd.exe",
    "GameViewer.exe",
)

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

# Win32 热键与消息常量
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000
HOTKEY_ID = 0x554C  # 'UL'
CREATE_NO_WINDOW = 0x08000000

_MODIFIER_MAP = {
    "ctrl": (MOD_CONTROL, "Ctrl"),
    "control": (MOD_CONTROL, "Ctrl"),
    "alt": (MOD_ALT, "Alt"),
    "option": (MOD_ALT, "Alt"),
    "shift": (MOD_SHIFT, "Shift"),
    "win": (MOD_WIN, "Win"),
    "super": (MOD_WIN, "Win"),
    "meta": (MOD_WIN, "Win"),
}

_NAMED_VK_MAP = {
    "esc": (0x1B, "Esc"),
    "escape": (0x1B, "Esc"),
    "space": (0x20, "Space"),
    "pause": (0x13, "Pause"),
    "insert": (0x2D, "Insert"),
    "ins": (0x2D, "Insert"),
    "delete": (0x2E, "Delete"),
    "del": (0x2E, "Delete"),
    "home": (0x24, "Home"),
    "end": (0x23, "End"),
    "pgup": (0x21, "PgUp"),
    "pageup": (0x21, "PgUp"),
    "pgdn": (0x22, "PgDn"),
    "pagedown": (0x22, "PgDn"),
}


# ---------------------------------------------------------------------------
# Win32 API
# ---------------------------------------------------------------------------

def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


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
# 紧急一键断开并锁屏（不断网） + Win32 全局热键
# ---------------------------------------------------------------------------

def parse_hotkey(spec: str) -> Tuple[int, int, str]:
    """解析形如 'ctrl+alt+shift+x' 的组合键，返回 (modifiers, vk_code, display_name)。"""
    raw = (spec or "").strip()
    if not raw:
        raise ValueError("热键不能为空")
    parts = [p.strip().lower() for p in raw.replace(" ", "+").split("+") if p.strip()]
    if len(parts) < 2:
        raise ValueError(f"热键必须包含至少一个修饰键和一个主键: {spec}")

    modifiers = 0
    mod_labels: List[str] = []
    vk: Optional[int] = None
    key_label = ""

    for part in parts:
        if part in _MODIFIER_MAP:
            flag, label = _MODIFIER_MAP[part]
            if not (modifiers & flag):
                modifiers |= flag
                mod_labels.append(label)
        else:
            if vk is not None:
                raise ValueError(f"热键不能包含多个主键: {spec}")
            if len(part) == 1 and ("a" <= part <= "z" or "0" <= part <= "9"):
                vk = ord(part.upper())
                key_label = part.upper()
            elif part.startswith("f") and part[1:].isdigit():
                num = int(part[1:])
                if not (1 <= num <= 24):
                    raise ValueError(f"不支持的功能键: {part}")
                vk = 0x70 + (num - 1)  # VK_F1 = 0x70
                key_label = f"F{num}"
            elif part in _NAMED_VK_MAP:
                vk, key_label = _NAMED_VK_MAP[part]
            else:
                raise ValueError(f"不支持的按键: {part}")

    if modifiers == 0 or vk is None:
        raise ValueError(f"无效热键格式: {spec}")
    if modifiers == MOD_WIN and vk == ord("L"):
        raise ValueError("Win+L 为 Windows 系统保留快捷键，请换用其他组合（如 ctrl+alt+shift+x）")

    # 统一修饰键展示顺序
    ordered = [lbl for lbl in ("Ctrl", "Alt", "Shift", "Win") if lbl in mod_labels]
    display = "+".join(ordered + [key_label])
    return modifiers, vk, display


def emergency_disconnect_and_lock(source: str = "manual") -> Tuple[bool, int, str]:
    """
    强退 UU远程 进程并立即触发 Windows 系统锁屏（不断网）。
    无论 taskkill 是否成功或是否遇到权限拒绝，finally 块均保证调用 LockWorkStation()。
    返回 (locked_ok, elapsed_ms, summary)。
    """
    t0 = time.monotonic()
    kill_summary = ""
    locked = False
    elevated = is_admin()
    try:
        if sys.platform == "win32":
            cmd = ["taskkill", "/F"]
            for name in PANIC_PROCESS_NAMES:
                cmd.extend(["/IM", name])
            try:
                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=PANIC_TIMEOUT_SEC,
                    creationflags=CREATE_NO_WINDOW,
                )
                out_text = (proc.stdout or b"").decode("mbcs", errors="replace").strip()
                err_text = (proc.stderr or b"").decode("mbcs", errors="replace").strip()
                rc = proc.returncode
                if rc == 0:
                    kill_summary = "已强退目标进程"
                else:
                    compact_err = " | ".join(
                        line.strip() for line in err_text.splitlines() if line.strip()
                    )
                    compact_out = " | ".join(
                        line.strip() for line in out_text.splitlines() if line.strip()
                    )
                    detail = " ; ".join(x for x in (compact_out, compact_err) if x)
                    if not elevated and ("拒绝访问" in detail or "access is denied" in detail.lower()):
                        kill_summary = f"部分高权限进程需管理员权限才能强退(rc={rc})，已直接锁屏拦住操控"
                    else:
                        kill_summary = f"taskkill rc={rc}" + (f": {detail[:180]}" if detail else "")
            except subprocess.TimeoutExpired:
                kill_summary = f"taskkill 超时({PANIC_TIMEOUT_SEC}s)，已跳过并立即锁屏"
            except Exception as exc:
                kill_summary = f"taskkill 异常: {exc}"
    finally:
        locked = lock_windows()

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    log_event(
        f"紧急断开[{source}] -> 锁屏={locked} | 耗时={elapsed_ms}ms | "
        f"管理员={elevated} | {kill_summary}"
    )
    return locked, elapsed_ms, kill_summary


class GlobalHotkeyThread:
    """独立 Win32 消息循环线程：RegisterHotKey + GetMessageW，支持退出时彻底注销热键。"""

    def __init__(self, hotkey_spec: str, on_trigger: Callable[[], None]) -> None:
        self.modifiers, self.vk, self.display_name = parse_hotkey(hotkey_spec)
        self.on_trigger = on_trigger
        self.registered = False
        self.error_code = 0
        self.thread_id = 0
        self._ready = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self, wait_timeout: float = 2.0) -> bool:
        if sys.platform != "win32":
            return False
        self._thread = threading.Thread(target=self._run, name="uulock-hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=wait_timeout)
        return self.registered

    def _run(self) -> None:
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32

        u32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        u32.RegisterHotKey.restype = wintypes.BOOL
        u32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.UnregisterHotKey.restype = wintypes.BOOL
        u32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
        ]
        u32.PeekMessageW.restype = wintypes.BOOL
        u32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        u32.GetMessageW.restype = ctypes.c_int
        k32.GetCurrentThreadId.restype = wintypes.DWORD

        self.thread_id = int(k32.GetCurrentThreadId())
        msg = wintypes.MSG()
        # 确保当前线程消息队列已创建，避免 PostThreadMessageW 竞争失败
        u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)

        ok = bool(u32.RegisterHotKey(None, HOTKEY_ID, self.modifiers | MOD_NOREPEAT, self.vk))
        if not ok:
            self.error_code = int(k32.GetLastError())
            self.registered = False
            self._ready.set()
            log_event(
                f"警告: 全局热键 {self.display_name} 注册失败（可能已被其他软件占用，Win32 错误码={self.error_code}），"
                "自动锁屏守护仍正常运行"
            )
            return

        self.registered = True
        self._ready.set()
        log_event(f"全局热键已注册: {self.display_name}（紧急断开 UU远程 并锁屏，不断网）")

        try:
            while True:
                ret = u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and int(msg.wParam) == HOTKEY_ID:
                    try:
                        self.on_trigger()
                    except Exception as exc:
                        log_event(f"热键回调异常: {exc}")
        finally:
            u32.UnregisterHotKey(None, HOTKEY_ID)
            self.registered = False
            log_event(f"全局热键已注销: {self.display_name}")

    def stop(self, timeout: float = 1.5) -> None:
        if sys.platform != "win32" or not self._thread:
            return
        if self._thread.is_alive() and self.thread_id:
            u32 = ctypes.windll.user32
            u32.PostThreadMessageW.argtypes = [
                wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            ]
            u32.PostThreadMessageW.restype = wintypes.BOOL
            u32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self._thread.join(timeout=timeout)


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

_LOG_LOCK = threading.Lock()


def log_event(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _LOG_LOCK:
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

def run_daemon(
    log_dir_override: str = "",
    idle_reset_sec: int = IDLE_RESET_SEC,
    enable_hotkey: bool = True,
    hotkey_spec: str = DEFAULT_HOTKEY,
) -> None:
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

    panic_event = threading.Event()
    hotkey_thread: Optional[GlobalHotkeyThread] = None

    if enable_hotkey:
        try:
            def _on_hotkey() -> None:
                emergency_disconnect_and_lock(source=f"hotkey {hotkey_spec}")
                panic_event.set()

            hotkey_thread = GlobalHotkeyThread(hotkey_spec, _on_hotkey)
            hotkey_thread.start()
        except ValueError as exc:
            log_event(f"警告: 热键参数无效 ({exc})，已跳过全局热键，自动锁屏守护继续运行")
            hotkey_thread = None

    armed = True
    last_activity_ts = 0.0
    panic_cooldown_until = 0.0
    grace_until = time.time() + STARTUP_GRACE_SEC

    hk_desc = (
        hotkey_thread.display_name
        if (hotkey_thread and hotkey_thread.registered)
        else "未启用/注册失败"
    )
    log_event(
        f"守护启动 | 日志目录={log_dir} | 空闲重置={idle_reset_sec}s | 紧急热键={hk_desc}"
    )

    try:
        while True:
            if STOP_FILE.exists():
                try:
                    STOP_FILE.unlink()
                except Exception:
                    pass
                log_event("收到停止信号，守护退出")
                return

            if panic_event.is_set():
                panic_event.clear()
                now = time.time()
                panic_cooldown_until = now + PANIC_COOLDOWN_SEC
                detector.reset_baseline()
                armed = False
                last_activity_ts = now

            try:
                triggered, alive, reasons = detector.poll()
                now = time.time()

                if now >= grace_until and now >= panic_cooldown_until:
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
    except KeyboardInterrupt:
        log_event("收到中断信号，守护退出")
    finally:
        if hotkey_thread is not None:
            hotkey_thread.stop()


def run_diag(log_dir_override: str = "") -> None:
    log_dir = auto_detect_log_dir(log_dir_override)
    det = UURemoteDetector(log_dir)
    det.reset_baseline()
    print("=== UU远程 被控自动锁屏 - 自检模式 ===")
    print(f"日志目录: {log_dir} (存在: {os.path.isdir(log_dir)})")
    print(f"当前管理员权限: {is_admin()}")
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
    parser.add_argument("--panic", action="store_true", help="立即紧急强退 UU远程 并锁屏（不断网）")
    parser.add_argument("--hotkey", default=DEFAULT_HOTKEY, help=f"紧急断开全局热键（默认: {DEFAULT_HOTKEY}）")
    parser.add_argument("--no-hotkey", action="store_true", help="禁用紧急断开全局热键")
    parser.add_argument("--stop", action="store_true", help="停止正在运行的守护进程并注销热键")
    parser.add_argument("--log-dir", default="", help="手动指定 UU远程 server 日志目录")
    parser.add_argument("--idle-reset", type=int, default=IDLE_RESET_SEC, help="断开后重新布防的安静秒数")
    args = parser.parse_args()

    if args.stop:
        STOP_FILE.write_text("stop", encoding="utf-8")
        print("已发送停止信号，守护进程将在 1 秒内退出并注销热键。")
    elif args.panic:
        locked, elapsed_ms, summary = emergency_disconnect_and_lock(source="cli --panic")
        print(f"已执行紧急断开并锁屏: locked={locked}, elapsed={elapsed_ms}ms, {summary}")
    elif args.diag:
        run_diag(args.log_dir)
    elif args.test:
        lock_windows()
    else:
        run_daemon(
            log_dir_override=args.log_dir,
            idle_reset_sec=max(3, args.idle_reset),
            enable_hotkey=not args.no_hotkey,
            hotkey_spec=args.hotkey,
        )


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        log_event(f"致命异常退出:\n{traceback.format_exc()}")
        raise
