#!/usr/bin/env python3
"""
UU远程（UURemote / GameViewer）macOS 被控自动锁屏守护脚本

特点：
- 仅使用 Python 3 标准库 + macOS 系统自带框架/命令，零第三方依赖（无需 pip install）。
- 不解密日志、不读取日志敏感内容，仅通过 os.stat().st_size 监测日志文件体积增长。
- 检测到本机 UU远程 被他人连入（被控）时，立即触发 macOS 系统锁屏
  （首选 login.framework 的 SACLockScreenImmediate，等效 Control+Command+Q；
   备选 pmset displaysleepnow）。
- 与 Windows 版保持一致的 CLI 参数与状态机逻辑：
    python3 uu_auto_lock_mac.py          # 启动守护
    python3 uu_auto_lock_mac.py --diag   # 实时诊断进程、日志体积增量与网络连接变化（脱敏）
    python3 uu_auto_lock_mac.py --test   # 立即测试一次 macOS 系统锁屏
    python3 uu_auto_lock_mac.py --stop   # 写入停止信号文件，让守护在 1 秒内优雅退出

兼容 Python 3.9+（macOS 自带 /usr/bin/python3 及 Homebrew python3 均可运行）。
"""

import argparse
import ctypes
import ctypes.util
import datetime
import fcntl
import glob
import os
import re
import signal
import subprocess
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

# ===================== 可调参数（与 Windows 版保持一致） =====================
POLL_INTERVAL_SEC = 0.25         # 日志体积轮询间隔（秒）
STARTUP_GRACE_SEC = 3.0          # 启动宽限期（秒），期间只记基线不触发锁屏
SERVER_RESTART_GRACE_SEC = 2.0   # 检测到 UURemoteServer 重启后的新文件宽限期（秒）
IDLE_RESET_SEC = 8.0             # 会话安静多久后重新布防（秒）
MAX_LOG_BYTES = 1 * 1024 * 1024  # 守护自身日志上限（1 MB），超出后清空重写
PID_CHECK_INTERVAL_SEC = 2.0     # 检查 UURemoteServer PID 变化的间隔（秒）
DIAG_NET_INTERVAL_SEC = 2.0      # --diag 模式下刷新网络连接摘要的间隔（秒）
STOP_WAIT_TIMEOUT_SEC = 2.5      # --stop 等待守护退出的最长秒数

# ===================== 文件路径（不硬编码用户名或 UID） =====================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCK_FILENAME = ".uu_auto_lock.lock"
STOP_SIGNAL_FILENAME = ".stop_signal"
LOG_FILENAME = "uu_auto_lock.log"

ACTIVE_PID_FILE = "/Users/Shared/UURemote/Shared/.active_pid"
STREAMER_DIR_TEMPLATE = "/Users/Shared/UURemote/{uid}/com.netease.uuremote.server/Logs/Streamer"
SERVER_XLOG_DIR_TEMPLATE = "/Users/Shared/UURemote/{uid}/com.netease.uuremote.server/Logs/Server"
CONTROLLER_STREAMER_DIR = os.path.expanduser(
    "~/Library/Application Support/com.netease.uuremote/Logs/streamerLog"
)

# 仅被控目录（UURemoteServer 写入），与主控目录（UURemote 写入）物理隔离
TRIGGER_PATTERNS = (
    "connection_log_controlled*.slog",
    "Nevaudiosdk*.slog",  # 预留兼容：若后续 macOS 版本新增音频 SDK 日志
)
KEEPALIVE_PATTERNS = (
    "streamer_log_controlled*.slog",
)
SERVER_XLOG_PATTERNS = (
    "UURemoteServer_*.xlog",
)
CONTROLLER_PATTERNS = (
    "connection_log_controller*.slog",
    "streamer_log_controller*.slog",
)

# ===================== 运行时全局状态 =====================
_STOP_REQUESTED = False
_LAST_SERVER_PID_CHECK_TS = 0.0
_CACHED_SERVER_PID: Optional[int] = None


def _ensure_runtime_paths() -> Tuple[str, str, str]:
    """返回 (lock_path, stop_signal_path, log_path)，脚本目录不可写时自动回退。"""
    if os.access(SCRIPT_DIR, os.W_OK):
        return (
            os.path.join(SCRIPT_DIR, LOCK_FILENAME),
            os.path.join(SCRIPT_DIR, STOP_SIGNAL_FILENAME),
            os.path.join(SCRIPT_DIR, LOG_FILENAME),
        )
    uid = os.getuid()
    log_dir = os.path.expanduser("~/Library/Logs")
    os.makedirs(log_dir, exist_ok=True)
    return (
        f"/tmp/uu_auto_lock_{uid}.lock",
        f"/tmp/uu_auto_lock_{uid}.stop_signal",
        os.path.join(log_dir, LOG_FILENAME),
    )


LOCK_PATH, STOP_SIGNAL_PATH, LOG_PATH = _ensure_runtime_paths()


class DaemonLogger:
    """轻量日志记录器：仅记录时间、状态切换、文件名与字节增量，超 1MB 自动清空重写。"""

    def __init__(self, path: str, max_bytes: int = MAX_LOG_BYTES) -> None:
        self.path = path
        self.max_bytes = max_bytes

    def log(self, message: str, echo: bool = False) -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {message}\n"
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) >= self.max_bytes:
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(f"[{ts}] 日志超过 {self.max_bytes} 字节，已自动清空重写。\n")
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
        if echo:
            sys.stdout.write(line)
            sys.stdout.flush()


class MacScreenLocker:
    """macOS 系统锁屏与锁屏状态查询封装。"""

    _LOGIN_FRAMEWORK = "/System/Library/PrivateFrameworks/login.framework/Versions/Current/login"
    _K_CF_STRING_ENCODING_UTF8 = 0x08000100

    def __init__(self) -> None:
        self._login_lib = None
        self._lock_fn = None
        self._cg = None
        self._cf = None
        self._locked_key = None
        self._init_frameworks()

    def _init_frameworks(self) -> None:
        try:
            lib = ctypes.CDLL(self._LOGIN_FRAMEWORK)
            fn = getattr(lib, "SACLockScreenImmediate", None)
            if fn is not None:
                fn.restype = None
                self._login_lib = lib
                self._lock_fn = fn
        except OSError:
            pass

        try:
            cg_path = ctypes.util.find_library("CoreGraphics")
            cf_path = ctypes.util.find_library("CoreFoundation")
            if cg_path and cf_path:
                cg = ctypes.CDLL(cg_path)
                cf = ctypes.CDLL(cf_path)
                cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
                cf.CFStringCreateWithCString.restype = ctypes.c_void_p
                cf.CFStringCreateWithCString.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_char_p,
                    ctypes.c_uint32,
                ]
                cf.CFDictionaryGetValue.restype = ctypes.c_void_p
                cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                cf.CFBooleanGetValue.restype = ctypes.c_bool
                cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
                cf.CFRelease.argtypes = [ctypes.c_void_p]

                key = cf.CFStringCreateWithCString(
                    None, b"CGSSessionScreenIsLocked", self._K_CF_STRING_ENCODING_UTF8
                )
                if key:
                    self._cg = cg
                    self._cf = cf
                    self._locked_key = key
        except (OSError, AttributeError):
            pass

    @property
    def has_sac_lock(self) -> bool:
        return self._lock_fn is not None

    @property
    def has_lock_state_query(self) -> bool:
        return self._cg is not None and self._cf is not None and self._locked_key is not None

    def is_screen_locked(self) -> Optional[bool]:
        """返回当前是否处于锁屏状态；若系统接口不可用则返回 None。"""
        if not self.has_lock_state_query:
            return None
        session_dict = self._cg.CGSessionCopyCurrentDictionary()
        if not session_dict:
            return None
        try:
            val = self._cf.CFDictionaryGetValue(session_dict, self._locked_key)
            if not val:
                return False
            return bool(self._cf.CFBooleanGetValue(val))
        finally:
            self._cf.CFRelease(session_dict)

    def lock_now(self) -> str:
        """执行系统锁屏，返回实际使用的锁屏方式说明。"""
        if self._lock_fn is not None:
            try:
                self._lock_fn()
                return "SACLockScreenImmediate"
            except Exception as exc:
                fallback_reason = f" (SAC 异常: {exc.__class__.__name__})"
        else:
            fallback_reason = " (SAC 不可用)"

        subprocess.run(["pmset", "displaysleepnow"], check=False)
        return f"pmset displaysleepnow{fallback_reason}"


def _resolve_server_dirs() -> Tuple[List[str], List[str]]:
    """
    动态定位当前用户的 UURemoteServer 日志目录。
    优先匹配当前 UID，绝不硬编码特定 UID；若当前 UID 目录尚未创建，则回退通配检查。
    """
    uid = os.getuid()
    primary_streamer = STREAMER_DIR_TEMPLATE.format(uid=uid)
    primary_server = SERVER_XLOG_DIR_TEMPLATE.format(uid=uid)

    if os.path.isdir(primary_streamer):
        streamer_dirs = [primary_streamer]
    else:
        streamer_dirs = sorted(glob.glob(STREAMER_DIR_TEMPLATE.format(uid="*")))

    if os.path.isdir(primary_server):
        server_dirs = [primary_server]
    else:
        server_dirs = sorted(glob.glob(SERVER_XLOG_DIR_TEMPLATE.format(uid="*")))

    return streamer_dirs, server_dirs


def _glob_files(dirs: List[str], patterns: Tuple[str, ...]) -> List[str]:
    found: List[str] = []
    seen: Set[str] = set()
    for d in dirs:
        for pat in patterns:
            for path in glob.glob(os.path.join(d, pat)):
                if path not in seen:
                    seen.add(path)
                    found.append(path)
    found.sort()
    return found


def _stat_sizes(paths: List[str]) -> Dict[str, int]:
    sizes: Dict[str, int] = {}
    for p in paths:
        try:
            sizes[p] = os.stat(p).st_size
        except OSError:
            continue
    return sizes


def get_uuremote_server_pid(force: bool = False) -> Optional[int]:
    """轻量读取当前活跃 UURemoteServer PID（优先读 .active_pid，失败回退 pgrep）。"""
    global _LAST_SERVER_PID_CHECK_TS, _CACHED_SERVER_PID
    now = time.monotonic()
    if not force and (now - _LAST_SERVER_PID_CHECK_TS) < PID_CHECK_INTERVAL_SEC:
        return _CACHED_SERVER_PID
    _LAST_SERVER_PID_CHECK_TS = now

    pid: Optional[int] = None
    try:
        with open(ACTIVE_PID_FILE, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if raw.isdigit():
            candidate = int(raw)
            os.kill(candidate, 0)
            pid = candidate
    except (OSError, ValueError):
        pid = None

    if pid is None:
        try:
            proc = subprocess.run(
                ["pgrep", "-x", "UURemoteServer"],
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=2,
            )
            for line in proc.stdout.splitlines():
                line = line.strip()
                if line.isdigit():
                    pid = int(line)
                    break
        except (OSError, subprocess.SubprocessError):
            pid = None

    _CACHED_SERVER_PID = pid
    return pid


def _list_uuremote_processes() -> List[Tuple[int, str]]:
    """返回当前运行的 UU远程 / GameViewer 相关进程列表 (pid, name)。"""
    try:
        proc = subprocess.run(
            ["pgrep", "-la", "-i", "uuremote|gameviewer"],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    procs: List[Tuple[int, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            procs.append((int(parts[0]), parts[1]))
    procs.sort()
    return procs


def _network_summary_sanitized() -> Dict[str, int]:
    """
    通过 lsof 采集 UU远程 相关网络连接摘要（自动脱敏：不输出具体 IP 地址）。
    key 格式："{进程名} {协议} {状态或端口类型}" -> 连接数。
    """
    try:
        proc = subprocess.run(
            ["lsof", "-nP", "-i"],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return {}

    counts: Dict[str, int] = {}
    for line in proc.stdout.splitlines():
        lower = line.lower()
        if "uuremote" not in lower and "gameviewer" not in lower:
            continue
        cols = line.split()
        if len(cols) < 9:
            continue
        cmd = cols[0]
        proto = cols[7]  # TCP / UDP
        state = "OPEN"
        match = re.search(r"\(([A-Z_]+)\)", line)
        if match:
            state = match.group(1)
        endpoint = cols[8]
        # 仅提取是否为回环地址以及远端端口（如 443 / 其他），绝不输出 IP
        if "127.0.0.1" in endpoint or "[::1]" in endpoint:
            scope = "loopback"
        elif "->" in endpoint:
            remote = endpoint.split("->", 1)[1]
            rport = remote.rsplit(":", 1)[-1] if ":" in remote else "?"
            scope = f"remote:{rport}"
        else:
            scope = "unbound/listen"
        key = f"{cmd} {proto} {state} {scope}"
        counts[key] = counts.get(key, 0) + 1
    return counts


def _acquire_instance_lock() -> Optional[int]:
    """通过 fcntl.flock 获取非阻塞排他锁，返回文件描述符；已有实例运行时返回 None。"""
    fd = os.open(LOCK_PATH, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    except OSError:
        os.close(fd)
        return None

    try:
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
    except OSError:
        pass
    return fd


def _is_daemon_running() -> bool:
    """非破坏性探测是否已有守护实例持有锁文件。"""
    if not os.path.exists(LOCK_PATH):
        return False
    try:
        fd = os.open(LOCK_PATH, os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _remove_file_quiet(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _handle_signal(_signum: int, _frame: object) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def _extract_pid_from_filename(path: str) -> Optional[int]:
    name = os.path.basename(path)
    match = re.search(r"_(\d+)\.slog$", name)
    return int(match.group(1)) if match else None


def _is_fresh_file_header(path: str, size: int, now_wall: float) -> bool:
    """
    判断新出现的日志是否只是 Server 重启或日志轮转时刚写入的文件头。
    避免新建日志头被误判为“被控连入”。
    """
    if size <= 4096:
        return True
    try:
        st = os.stat(path)
        birth = getattr(st, "st_birthtime", st.st_ctime)
        if abs(now_wall - birth) <= 5.0:
            return True
    except OSError:
        pass
    return False


def cmd_test() -> int:
    locker = MacScreenLocker()
    print(f"SACLockScreenImmediate 可用: {locker.has_sac_lock}")
    print(f"CGSSessionScreenIsLocked 可用: {locker.has_lock_state_query}")
    before = locker.is_screen_locked()
    if before is not None:
        print(f"锁屏前状态: {'已锁屏' if before else '未锁屏'}")
    method = locker.lock_now()
    print(f"已触发系统锁屏，方式: {method}")
    return 0


def cmd_stop() -> int:
    if not _is_daemon_running():
        _remove_file_quiet(STOP_SIGNAL_PATH)
        print("未检测到正在运行的守护进程。")
        return 0

    try:
        with open(STOP_SIGNAL_PATH, "w", encoding="utf-8") as f:
            f.write(f"stop {os.getpid()} {time.time():.3f}\n")
    except OSError as exc:
        print(f"写入停止信号失败: {exc}", file=sys.stderr)
        return 1

    deadline = time.monotonic() + STOP_WAIT_TIMEOUT_SEC
    while time.monotonic() < deadline:
        if not _is_daemon_running():
            _remove_file_quiet(STOP_SIGNAL_PATH)
            print("守护进程已优雅退出。")
            return 0
        time.sleep(0.05)

    print("已写入 .stop_signal，但在超时时间内未确认守护退出，请检查日志。")
    return 1


def cmd_diag() -> int:
    print("=== UU远程 macOS 自动锁屏诊断模式 (--diag) ===")
    print("说明：仅监测文件体积变化与脱敏网络摘要，不解密、不输出账号/设备 ID/IP。")
    print("按 Ctrl+C 退出诊断。\n")

    locker = MacScreenLocker()
    print(f"锁屏接口 SACLockScreenImmediate: {'可用' if locker.has_sac_lock else '不可用（将回退 pmset）'}")
    print(f"锁屏状态查询 CGSSessionScreenIsLocked: {'可用' if locker.has_lock_state_query else '不可用'}")

    procs = _list_uuremote_processes()
    print(f"当前相关进程 ({len(procs)}):")
    for pid, name in procs:
        print(f"  PID {pid}: {name}")
    last_procs = procs

    streamer_dirs, server_dirs = _resolve_server_dirs()
    controller_dirs = [CONTROLLER_STREAMER_DIR] if os.path.isdir(CONTROLLER_STREAMER_DIR) else []
    print(f"被控 Streamer 日志目录存在: {bool(streamer_dirs)} (共 {len(streamer_dirs)} 个)")
    print(f"主控 streamerLog 目录存在: {bool(controller_dirs)}")

    def collect_all() -> Dict[str, Tuple[str, int]]:
        items: Dict[str, Tuple[str, int]] = {}
        for p, sz in _stat_sizes(_glob_files(streamer_dirs, TRIGGER_PATTERNS)).items():
            items[p] = ("TRIGGER", sz)
        for p, sz in _stat_sizes(_glob_files(streamer_dirs, KEEPALIVE_PATTERNS)).items():
            items[p] = ("KEEPALIVE", sz)
        for p, sz in _stat_sizes(_glob_files(server_dirs, SERVER_XLOG_PATTERNS)).items():
            items[p] = ("SERVER_XLOG", sz)
        for p, sz in _stat_sizes(_glob_files(controller_dirs, CONTROLLER_PATTERNS)).items():
            items[p] = ("CONTROLLER", sz)
        return items

    prev_files = collect_all()
    print(f"\n基线监控文件 ({len(prev_files)}):")
    for p in sorted(prev_files):
        tag, sz = prev_files[p]
        print(f"  [{tag:11s}] {os.path.basename(p)}: {sz} B")

    last_net = _network_summary_sanitized()
    print(f"\n基线网络连接摘要 (已脱敏，共 {sum(last_net.values())} 条):")
    for key in sorted(last_net):
        print(f"  {key} x{last_net[key]}")

    last_net_ts = time.monotonic()
    last_server_pid = get_uuremote_server_pid(force=True)
    print(f"\n当前 UURemoteServer active_pid: {last_server_pid}")
    print("\n--- 开始实时监测 ---\n", flush=True)

    try:
        while True:
            time.sleep(POLL_INTERVAL_SEC)
            ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
            now_mono = time.monotonic()

            cur_server_pid = get_uuremote_server_pid()
            if cur_server_pid != last_server_pid:
                print(f"[{ts}] [SERVER_PID] {last_server_pid} -> {cur_server_pid}", flush=True)
                last_server_pid = cur_server_pid

            cur_files = collect_all()
            for p in sorted(cur_files):
                tag, sz = cur_files[p]
                name = os.path.basename(p)
                if p not in prev_files:
                    print(f"[{ts}] [{tag:11s}] NEW {name} size={sz} B", flush=True)
                else:
                    old_sz = prev_files[p][1]
                    if sz > old_sz:
                        print(f"[{ts}] [{tag:11s}] {name} +{sz - old_sz} B ({old_sz}->{sz})", flush=True)
                    elif sz < old_sz:
                        print(f"[{ts}] [{tag:11s}] {name} TRUNCATED ({old_sz}->{sz})", flush=True)
            prev_files = cur_files

            if (now_mono - last_net_ts) >= DIAG_NET_INTERVAL_SEC:
                last_net_ts = now_mono
                cur_procs = _list_uuremote_processes()
                if cur_procs != last_procs:
                    added = sorted(set(cur_procs) - set(last_procs))
                    removed = sorted(set(last_procs) - set(cur_procs))
                    if added:
                        print(f"[{ts}] [PROCESS]    启动: {added}", flush=True)
                    if removed:
                        print(f"[{ts}] [PROCESS]    退出: {removed}", flush=True)
                    last_procs = cur_procs

                cur_net = _network_summary_sanitized()
                if cur_net != last_net:
                    all_keys = sorted(set(cur_net) | set(last_net))
                    diffs = []
                    for key in all_keys:
                        old_v = last_net.get(key, 0)
                        new_v = cur_net.get(key, 0)
                        if old_v != new_v:
                            diffs.append(f"{key}: {old_v}->{new_v}")
                    if diffs:
                        print(f"[{ts}] [NETWORK]    " + "; ".join(diffs), flush=True)
                    last_net = cur_net
    except KeyboardInterrupt:
        print("\n诊断已退出。")
    return 0


def cmd_daemon(idle_reset_sec: float = IDLE_RESET_SEC) -> int:
    lock_fd = _acquire_instance_lock()
    if lock_fd is None:
        print("已有 uu_auto_lock_mac 守护进程正在运行，退出。")
        return 0

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    _remove_file_quiet(STOP_SIGNAL_PATH)

    logger = DaemonLogger(LOG_PATH)
    locker = MacScreenLocker()

    now_mono = time.monotonic()
    grace_until = now_mono + STARTUP_GRACE_SEC
    armed = True
    last_activity_ts = 0.0

    last_server_pid = get_uuremote_server_pid(force=True)
    streamer_dirs, _ = _resolve_server_dirs()
    trigger_sizes = _stat_sizes(_glob_files(streamer_dirs, TRIGGER_PATTERNS))
    keepalive_sizes = _stat_sizes(_glob_files(streamer_dirs, KEEPALIVE_PATTERNS))

    logger.log(
        f"守护启动 pid={os.getpid()} server_pid={last_server_pid} "
        f"trigger_files={len(trigger_sizes)} keepalive_files={len(keepalive_sizes)} "
        f"sac_lock={locker.has_sac_lock} lock_query={locker.has_lock_state_query} "
        f"grace={STARTUP_GRACE_SEC}s idle_reset={idle_reset_sec}s",
        echo=sys.stdout.isatty(),
    )

    try:
        while not _STOP_REQUESTED:
            if os.path.exists(STOP_SIGNAL_PATH):
                logger.log("收到 .stop_signal，优雅退出。", echo=sys.stdout.isatty())
                break

            now_mono = time.monotonic()
            now_wall = time.time()

            # 1. 检测 UURemoteServer 重启（重启新建日志头不触发锁屏）
            cur_server_pid = get_uuremote_server_pid()
            if cur_server_pid != last_server_pid:
                logger.log(
                    f"检测到 UURemoteServer PID 变化: {last_server_pid} -> {cur_server_pid}，"
                    f"进入 {SERVER_RESTART_GRACE_SEC}s 基线刷新宽限期。"
                )
                last_server_pid = cur_server_pid
                grace_until = max(grace_until, now_mono + SERVER_RESTART_GRACE_SEC)
                streamer_dirs, _ = _resolve_server_dirs()
                trigger_sizes = _stat_sizes(_glob_files(streamer_dirs, TRIGGER_PATTERNS))
                keepalive_sizes = _stat_sizes(_glob_files(streamer_dirs, KEEPALIVE_PATTERNS))
                time.sleep(POLL_INTERVAL_SEC)
                continue

            # 若启动时目录尚不存在，动态重试发现
            if not streamer_dirs:
                streamer_dirs, _ = _resolve_server_dirs()

            # 2. 采样触发信号与保活信号体积
            cur_triggers = _stat_sizes(_glob_files(streamer_dirs, TRIGGER_PATTERNS))
            cur_keepalives = _stat_sizes(_glob_files(streamer_dirs, KEEPALIVE_PATTERNS))

            in_grace = now_mono < grace_until
            trigger_events: List[str] = []
            keepalive_delta_total = 0

            for path, sz in cur_triggers.items():
                name = os.path.basename(path)
                if path not in trigger_sizes:
                    file_pid = _extract_pid_from_filename(path)
                    if in_grace or _is_fresh_file_header(path, sz, now_wall):
                        logger.log(f"记录新触发文件基线: {name} size={sz}B (file_pid={file_pid})")
                    elif sz > 0:
                        trigger_events.append(f"{name}(NEW+{sz}B)")
                else:
                    old_sz = trigger_sizes[path]
                    if sz > old_sz:
                        delta = sz - old_sz
                        if not in_grace:
                            trigger_events.append(f"{name}(+{delta}B)")
                    elif sz < old_sz:
                        logger.log(f"触发文件被截断/重置基线: {name} ({old_sz}->{sz})")

            for path, sz in cur_keepalives.items():
                if path in keepalive_sizes:
                    old_sz = keepalive_sizes[path]
                    if sz > old_sz:
                        keepalive_delta_total += (sz - old_sz)

            trigger_sizes = cur_triggers
            keepalive_sizes = cur_keepalives

            # 3. 状态机处理
            if in_grace:
                time.sleep(POLL_INTERVAL_SEC)
                continue

            if trigger_events:
                last_activity_ts = now_mono
                detail = ", ".join(trigger_events)
                if armed:
                    locked = locker.is_screen_locked()
                    if locked is True:
                        logger.log(f"检测到被控触发 [{detail}]，系统已处于锁屏状态，切换为放行。")
                    else:
                        method = locker.lock_now()
                        logger.log(f"检测到被控触发 [{detail}] -> 已执行锁屏 ({method})，切换为放行。")
                    armed = False
                else:
                    logger.log(f"会话活跃（触发日志续增）: {detail}")
            elif keepalive_delta_total > 0 and not armed:
                # 保活信号仅在会话放行期刷新活跃时间，空闲期不触发锁屏
                last_activity_ts = now_mono

            if (not armed) and (now_mono - last_activity_ts) >= idle_reset_sec:
                armed = True
                logger.log(f"连续安静达到 {idle_reset_sec:.1f}s，已重新布防 (armed=True)。")

            time.sleep(POLL_INTERVAL_SEC)
    finally:
        _remove_file_quiet(STOP_SIGNAL_PATH)
        logger.log("守护已退出。")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
        except OSError:
            pass
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="UU远程（UURemote / GameViewer）macOS 被控自动锁屏守护脚本"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--diag", action="store_true", help="实时诊断进程、日志体积变化与脱敏网络摘要")
    group.add_argument("--test", action="store_true", help="立即测试一次 macOS 系统锁屏")
    group.add_argument("--stop", action="store_true", help="写入 .stop_signal 让守护在 1 秒内优雅退出")
    parser.add_argument(
        "--idle-reset",
        type=float,
        default=IDLE_RESET_SEC,
        help=f"断开后连续安静多少秒重新布防（默认: {IDLE_RESET_SEC:.0f}）",
    )
    args = parser.parse_args(argv)

    if args.idle_reset <= 0:
        parser.error("--idle-reset 必须大于 0")
    if args.test:
        return cmd_test()
    if args.stop:
        return cmd_stop()
    if args.diag:
        return cmd_diag()
    return cmd_daemon(idle_reset_sec=args.idle_reset)


if __name__ == "__main__":
    sys.exit(main())
