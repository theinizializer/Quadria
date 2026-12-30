"""Small Windows adapters. Imported only on Windows, including portable builds."""
import ctypes
import base64
import json
from ctypes import wintypes
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import time


class DataBlob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.c_void_p)]


def _dpapi(data, *, decrypt=False):
    """Use the current Windows user account. Never silently fall back to plaintext."""
    api = ctypes.WinDLL('crypt32', use_last_error=True)
    operation = api.CryptUnprotectData if decrypt else api.CryptProtectData
    buf = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.addressof(buf))
    result = DataBlob()
    # CRYPTPROTECT_UI_FORBIDDEN, no machine-wide protection.
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def protect_services(services):
    raw = json.dumps(services, ensure_ascii=False).encode('utf-8')
    return base64.b64encode(_dpapi(raw)).decode('ascii')


def load_services(path):
    try:
        encrypted = base64.b64decode(path.read_bytes(), validate=True)
        services = json.loads(_dpapi(encrypted, decrypt=True))
        if not isinstance(services, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                                     for k,v in services.items()):
            raise ValueError()
        return services
    except (OSError, ValueError) as exc:
        raise ValueError('Impossibile leggere services.dpapi. Verifica di usare il profilo Windows originale.') from exc


@lru_cache(maxsize=1)
def system_dir():
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise OSError('Cartella di sistema di Windows non disponibile.')
    return Path(buffer.value)


def diagnostic_argv(command):
    """Match complete requests only. No user-supplied arguments enter cmd."""
    if any(ch in command for ch in '\0\r\n'):
        return None
    key = command.strip().lower()
    binaries = {'whoami': 'whoami.exe', 'hostname': 'hostname.exe'}
    if key in binaries:
        return [str(system_dir() / binaries[key])]
    fixed = {'ver': ['ver'], 'cd': ['cd'], 'date /t': ['date', '/t'], 'time /t': ['time', '/t']}
    if key in fixed:
        return [str(system_dir() / 'cmd.exe'), '/d', '/c', *fixed[key]]
    return None


def command_options(command, diagnostic, environment):
    """Use a fixed executable and disable cmd AutoRun, including after approval."""
    options = dict(shell=False, encoding='oem', errors='replace')
    if diagnostic:
        directory = system_dir()
        options['env'] = {'SYSTEMROOT': str(directory.parent), 'WINDIR': str(directory.parent),
                          'PATH': str(directory)}
        return diagnostic, options
    executable = str(system_dir() / 'cmd.exe')
    options.update(executable=executable, env=environment)
    return f'"{executable}" /d /s /c "{command}"', options


def memory_info():
    try:
        import psutil
        memory = psutil.virtual_memory()
        return memory.total, memory.available
    except (ImportError, OSError):
        return None


def uptime():
    ticks = ctypes.windll.kernel32.GetTickCount64
    ticks.restype = ctypes.c_ulonglong
    return ticks() / 1000


def cpu_percent():
    try:
        import psutil
        return psutil.cpu_percent()
    except (ImportError, OSError):
        return None


class MonitorInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('bounds', wintypes.RECT),
                ('work', wintypes.RECT), ('flags', wintypes.DWORD)]


class ProcessJob:
    """Group a command and its descendants for timeouts and the Stop button."""
    def __init__(self, process):
        self.process = process
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        if self.handle and not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            self.close()

    def stop(self):
        if self.handle and self.api.TerminateJobObject(self.handle, 1):
            return
        # Some parent jobs disallow nested jobs. Fall back to the system tool.
        if self.process.poll() is None:
            try:
                subprocess.run([str(system_dir() / 'taskkill.exe'), '/T', '/F', '/PID', str(self.process.pid)],
                               timeout=3, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            except (OSError, subprocess.TimeoutExpired):
                pass
            if self.process.poll() is None:
                self.process.kill()

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def foreground_info():
    """Only observe process ID and bounds. Never show the core over fullscreen."""
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetDesktopWindow.restype = wintypes.HWND
    user.GetShellWindow.restype = wintypes.HWND
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None, 0
    pid = wintypes.DWORD()
    rect = wintypes.RECT()
    handle = wintypes.HWND(hwnd)
    user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    if hwnd in (user.GetDesktopWindow(), user.GetShellWindow()):
        return False, pid.value
    if not user.GetWindowRect(handle, ctypes.byref(rect)):
        return None, pid.value
    user.MonitorFromWindow.restype = wintypes.HANDLE
    monitor = user.MonitorFromWindow(handle, 2)

    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    if not monitor or not user.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
        return None, pid.value
    full = (rect.left <= info.bounds.left and rect.top <= info.bounds.top and
            rect.right >= info.bounds.right and rect.bottom >= info.bounds.bottom)
    return full, pid.value


class WindowsSatellite:
    """Reuse the HUD on a transparent Tk window without Qt, D-Bus or a console."""
    def __init__(self, root, config):
        import queue
        import tkinter as tk
        self.events = queue.Queue()
        self.pid = os.getpid()
        self.config = config
        self.visible = False
        self.mode = self.theme = None
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes('-topmost', True)
        self.window.geometry('157x157-24-76')
        self.canvas = tk.Canvas(self.window, highlightthickness=0, cursor='hand2')
        self.canvas.pack(fill='both', expand=True)
        from quadria_graphics import Dial
        # Keep the dial clickable even when glow is zero and its fill is
        # exactly the app background. Only the outside and gaps are keyed.
        self.dial = Dial(157, transparent=False, color_key='#010203')
        self.canvas.configure(bg=self.dial.color_key)
        self.window.attributes('-transparentcolor', self.dial.color_key)
        self._photo = self._timer = None
        self._frame = self.canvas.create_image(0, 0, anchor='nw')
        self.canvas.bind('<Button-1>', lambda _: self._send('standby' if self.mode == 'voice' else 'compose'))
        self.menu = tk.Menu(self.window, tearoff=False)
        self.language = None
        self.menu.add_command(label='Apri Quadria', command=lambda: self._send('open'))
        self.menu.add_command(label='Zittisci', command=lambda: self._send('stop'))
        self.canvas.bind('<Button-3>', lambda e: self.menu.tk_popup(e.x_root, e.y_root))

    def _send(self, action):
        self.events.put({'type': action})

    def update(self, *, visible, mode, state, level, theme, motion=None, language='en'):
        if not visible:
            if self.visible:
                self.visible = False
                if self._timer is not None:
                    self.window.after_cancel(self._timer)
                    self._timer = None
                self.window.withdraw()
            return
        self.mode, self.state, self.level = mode, state, level
        if language != self.language:
            from ui_language import translate
            self.language = language
            self.menu.entryconfigure(0, label=translate(language, 'Apri Quadria'))
            self.menu.entryconfigure(1, label=translate(language, 'Zittisci'))
        self.motion = motion or self.config.get('motion', 'full')
        self.theme = theme
        if not self.visible:
            self.visible = True
            self._animate()
            self.window.deiconify()
        elif self._timer is None:
            self._animate()

    def _animate(self):
        from ambient_ui import _photo
        self._timer = None
        if not self.visible:
            return
        now = time.monotonic()
        if self.dial.draw(now, self.mode, self.state, self.level, self.theme, self.motion):
            self._photo = _photo(self.canvas, self.dial.surface, self._photo)
            self.canvas.itemconfigure(self._frame, image=self._photo)
        if self.motion == 'full':
            delay = max(4, round(16.67 - (time.monotonic()-now)*1000))
            self._timer = self.window.after(delay, self._animate)

    def close(self):
        if self.window.winfo_exists():
            self.visible = False
            if self._timer is not None:
                self.window.after_cancel(self._timer)
                self._timer = None
            self.window.destroy()
