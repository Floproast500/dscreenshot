import threading
import time
import numpy as np
from datetime import datetime
from pathlib import Path
from PIL import Image
import mss

try:
    import win32gui
    import win32api
    import win32con
    WINDOWS = True
except ImportError:
    WINDOWS = False

# Window titles to skip (exact match, lowercased)
_SKIP_EXACT = frozenset([
    '', 'program manager', 'task manager', 'task switching',
    'windows default lock screen', 'start', 'search',
    'steam', 'epic games launcher', 'gog galaxy client',
])

# Substrings that identify non-game windows (lowercased)
_SKIP_SUB = [
    'google chrome', 'mozilla firefox', 'microsoft edge', 'opera browser',
    'visual studio code', 'cursor - ', 'windows explorer', 'file explorer',
    'notepad', 'cmd.exe', 'windows powershell', 'windows terminal',
    'discord', 'slack', 'zoom', 'microsoft teams', 'spotify',
    'claude', 'chatgpt', 'copilot',
    'dscreenshot',  # don't capture ourselves
]

_SMALL = (320, 180)


class CaptureManager:
    def __init__(self, screenshots_dir: Path, thumbs_dir: Path):
        self.screenshots_dir = screenshots_dir
        self.thumbs_dir = thumbs_dir
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._current_game: str | None = None
        self._last_screenshot: str | None = None
        self._session_count = 0
        self._total_count = self._count_existing()
        self._sensitivity = 30.0
        self._cooldown = 5.0
        self._status = 'Idle'

    def _count_existing(self) -> int:
        if self.screenshots_dir.exists():
            return sum(1 for _ in self.screenshots_dir.rglob('*.png'))
        return 0

    # ── Public API ────────────────────────────────────────────────────────────

    def get_status(self) -> dict:
        with self._lock:
            return {
                'running': self._running,
                'game': self._current_game,
                'last': self._last_screenshot,
                'total': self._total_count,
                'session': self._session_count,
                'status': self._status,
            }

    def start(self, sensitivity: float = 30.0, cooldown: float = 5.0):
        with self._lock:
            if self._running:
                self._sensitivity = sensitivity
                self._cooldown = cooldown
                return
            self._sensitivity = sensitivity
            self._cooldown = cooldown
            self._running = True
            self._session_count = 0
            self._status = 'Starting…'
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        with self._lock:
            self._running = False
            self._current_game = None
            self._status = 'Stopped'

    def capture_now(self) -> bool:
        """Force-save a screenshot of the current game window. Returns True on success."""
        with self._lock:
            game = self._current_game
        if not game:
            return False
        try:
            hwnd = self._get_foreground_hwnd()
            with mss.mss() as sct:
                mon = self._game_monitor(sct, hwnd)
                raw = sct.grab(mon)
                frame = np.array(raw)[:, :, :3][:, :, ::-1]
                img = Image.fromarray(frame)
            self._save(img, game)
            return True
        except Exception:
            return False

    # ── Window detection ──────────────────────────────────────────────────────

    def _get_foreground_hwnd(self):
        if WINDOWS:
            try:
                return win32gui.GetForegroundWindow()
            except Exception:
                pass
        return None

    def _get_window_title(self, hwnd) -> str:
        if WINDOWS and hwnd:
            try:
                return win32gui.GetWindowText(hwnd) or ''
            except Exception:
                pass
        return ''

    def _classify(self, title: str) -> str | None:
        """Return sanitised game name, or None if not a game window."""
        if not title:
            return None
        tl = title.lower()
        if tl in _SKIP_EXACT:
            return None
        for sub in _SKIP_SUB:
            if sub in tl:
                return None
        # Sanitise for filesystem
        clean = title
        for ch in '<>:"/\\|?*':
            clean = clean.replace(ch, '_')
        return clean.strip() or None

    def _game_monitor(self, sct, hwnd) -> dict:
        """Return the mss monitor dict for the window's display."""
        if WINDOWS and hwnd:
            try:
                mh = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
                info = win32api.GetMonitorInfo(mh)
                m = info['Monitor']  # (left, top, right, bottom)
                return {'top': m[1], 'left': m[0],
                        'width': m[2] - m[0], 'height': m[3] - m[1]}
            except Exception:
                pass
        # Fallback: primary monitor
        return sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]

    # ── Transition detection ──────────────────────────────────────────────────

    @staticmethod
    def _score(a: np.ndarray, b: np.ndarray) -> float:
        """Weighted MAD: 60% luminance, 40% colour."""
        diff = np.abs(a.astype(np.float32) - b.astype(np.float32))
        lum = (diff * np.array([0.299, 0.587, 0.114], dtype=np.float32)).sum(axis=2)
        return float(0.6 * lum.mean() + 0.4 * diff.mean())

    # ── Capture loop ──────────────────────────────────────────────────────────

    def _loop(self):
        prev_small: np.ndarray | None = None
        last_capture = 0.0

        with mss.mss() as sct:
            with self._lock:
                self._status = 'Running'

            while True:
                with self._lock:
                    if not self._running:
                        break
                    sensitivity = self._sensitivity
                    cooldown = self._cooldown

                hwnd = self._get_foreground_hwnd()
                title = self._get_window_title(hwnd)
                game = self._classify(title)

                with self._lock:
                    self._current_game = game
                    self._status = (f'Watching: {game}' if game
                                    else f'Idle ({(title or "no window")[:40]})')

                if game is None:
                    prev_small = None
                    time.sleep(1.0)
                    continue

                try:
                    mon = self._game_monitor(sct, hwnd)
                    raw = sct.grab(mon)
                    frame = np.array(raw)[:, :, :3][:, :, ::-1]  # BGRA→RGB
                    img = Image.fromarray(frame)
                    small = np.array(img.resize(_SMALL, Image.BILINEAR))

                    now = time.time()
                    if prev_small is not None:
                        if (self._score(prev_small, small) >= sensitivity
                                and (now - last_capture) >= cooldown):
                            self._save(img, game)
                            last_capture = now

                    prev_small = small

                except Exception as e:
                    with self._lock:
                        self._status = f'Error: {e}'

                time.sleep(0.5)

    # ── Saving ────────────────────────────────────────────────────────────────

    def _save(self, img: Image.Image, game: str):
        date_str = datetime.now().strftime('%Y-%m-%d')
        ts = datetime.now().strftime('%H-%M-%S-%f')[:15]
        save_dir = self.screenshots_dir / game / date_str
        save_dir.mkdir(parents=True, exist_ok=True)
        path = save_dir / f'{ts}.png'
        img.save(path, 'PNG', optimize=True)
        rel = path.relative_to(self.screenshots_dir).as_posix()
        with self._lock:
            self._last_screenshot = rel
            self._total_count += 1
            self._session_count += 1
