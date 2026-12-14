"""Protect the Windows distribution before PyInstaller replaces it."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import hashlib
from pathlib import Path
import stat
import subprocess


def _kernel():
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    api.CreateMutexW.restype = wintypes.HANDLE
    api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    api.CreateFileW.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    return api


@contextmanager
def build_lock(dist: Path):
    api = _kernel()
    key = hashlib.sha256(str(dist).casefold().encode()).hexdigest()
    ctypes.set_last_error(0)
    handle = api.CreateMutexW(None, False, 'Local\\ebook2mp4-build-' + key)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        if error == 183:  # ERROR_ALREADY_EXISTS
            raise RuntimeError('已有封裝程序正在使用正式成品路徑。')
        yield
    finally:
        api.CloseHandle(handle)


def _check_running(executable):
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
         "Get-Process | Where-Object ProcessName -eq 'ebook2mp4' "
         "| ForEach-Object { [Console]::WriteLine(([string]$_.Id + '|' + $_.Path)) }"],
        check=True, capture_output=True, encoding='utf-8', errors='strict',
    )
    for process in result.stdout.splitlines():
        pid, _, image = process.partition('|')
        if not image or Path(image).resolve() == executable:
            raise RuntimeError(f'請先正常關閉 ebook2mp4（PID {pid}）再封裝。')


def _attributes(path):
    attributes = path.lstat().st_file_attributes
    if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError(f'成品路徑包含重新解析點：{path}')
    return attributes


def _locking_processes(path):
    try:
        rstrtmgr = ctypes.WinDLL('rstrtmgr')
    except OSError:
        return []

    class RM_UNIQUE_PROCESS(ctypes.Structure):
        _fields_ = [('dwProcessId', wintypes.DWORD), ('ProcessStartTime', wintypes.FILETIME)]

    class RM_PROCESS_INFO(ctypes.Structure):
        _fields_ = [
            ('Process', RM_UNIQUE_PROCESS),
            ('strAppName', wintypes.WCHAR * 256),
            ('strServiceShortName', wintypes.WCHAR * 64),
            ('ApplicationType', wintypes.DWORD),
            ('AppStatus', wintypes.DWORD),
            ('TSSessionId', wintypes.DWORD),
            ('bRestartable', wintypes.BOOL),
        ]

    session = wintypes.DWORD()
    key = ctypes.create_unicode_buffer(64)
    if rstrtmgr.RmStartSession(ctypes.byref(session), 0, key) != 0:
        return []
    try:
        resources = (wintypes.LPCWSTR * 1)(str(path))
        if rstrtmgr.RmRegisterResources(session, 1, resources, 0, None, 0, None) != 0:
            return []
        needed = wintypes.UINT(0)
        count = wintypes.UINT(0)
        reasons = wintypes.DWORD(0)
        res = rstrtmgr.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), None, ctypes.byref(reasons))
        if res == 234 and needed.value > 0:
            infos = (RM_PROCESS_INFO * needed.value)()
            count = wintypes.UINT(needed.value)
            if rstrtmgr.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), infos, ctypes.byref(reasons)) == 0:
                return [f'{infos[i].strAppName} (PID {infos[i].Process.dwProcessId})' for i in range(count.value)]
        return []
    finally:
        rstrtmgr.RmEndSession(session)


def _check_available(api, path, attributes):
    # Files require exclusive access (no sharing). Directories allow FILE_SHARE_R|W|D so
    # passive folder viewers (e.g. File Explorer's ReadDirectoryChangesW) do not false-fail,
    # while still catching processes whose CWD or non-delete-sharing handle blocks rmtree.
    is_dir = bool(attributes & stat.FILE_ATTRIBUTE_DIRECTORY)
    flags = 0x02000000 if is_dir else 0
    share = 0x07 if is_dir else 0
    handle = api.CreateFileW(str(path), 0x80010000, share, None, 3, flags, None)
    if handle == wintypes.HANDLE(-1).value:
        error = ctypes.get_last_error()
        if is_dir:
            raise RuntimeError(f'成品目錄正被其他程序作為工作目錄或獨占使用：{path}（Windows 錯誤 {error}）')
        holders = _locking_processes(path)
        detail = f'；占用程序：{", ".join(holders)}' if holders else ''
        raise RuntimeError(f'成品無法獨占開啟：{path}（Windows 錯誤 {error}{detail}）')
    api.CloseHandle(handle)


def check_distribution(root):
    dist = root / 'dist'
    product = dist / 'ebook2mp4'
    for directory in (dist, product):
        try:
            attributes = _attributes(directory)
        except FileNotFoundError:
            break
        if not attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
            raise RuntimeError(f'成品目錄路徑不是資料夾：{directory}')

    _check_running(product / 'ebook2mp4.exe')
    api = _kernel()
    pending = [product] if product.exists() else []
    while pending:
        path = pending.pop()
        attributes = _attributes(path)
        _check_available(api, path, attributes)
        if attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
            pending.extend(path.iterdir())
