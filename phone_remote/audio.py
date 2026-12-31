"""Mute or unmute the receiver's playback of mirrored iPhone audio."""
from __future__ import annotations

import sys
from pathlib import Path

from .paths import DATA

RECEIVER_PID = DATA / "receiver.pid"


class AudioError(RuntimeError):
    pass


def receiver_pids() -> list[int]:
    pids: list[int] = []
    try:
        raw = RECEIVER_PID.read_text(encoding="utf-8").strip()
        if raw:
            pids.append(int(raw))
    except (OSError, ValueError):
        pass
    for pid in _named_pids("uxplay.exe" if sys.platform == "win32" else "uxplay"):
        if pid not in pids:
            pids.append(pid)
    return pids


def muted() -> bool:
    states = _session_mutes()
    if not states:
        raise AudioError("no mirrored audio session is playing")
    return all(states)


def set_muted(mute: bool) -> bool:
    changed = _set_session_mutes(bool(mute))
    if not changed:
        raise AudioError("no mirrored audio session is playing")
    return bool(mute)


def toggle() -> bool:
    return set_muted(not muted())


def _named_pids(name: str) -> list[int]:
    if sys.platform == "win32":
        return _windows_pids(name)
    found: list[int] = []
    proc = Path("/proc")
    if not proc.is_dir():
        return found
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if comm == name:
            found.append(int(entry.name))
    return found


def _windows_pids(name: str) -> list[int]:
    import ctypes
    from ctypes import wintypes

    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.windll.kernel32
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return []
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    found: list[int] = []
    try:
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return []
        while True:
            if entry.szExeFile.lower() == name.lower():
                found.append(int(entry.th32ProcessID))
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snap)
    return found


def _session_mutes() -> list[bool]:
    if sys.platform == "win32":
        return [mute for _pid, mute, _set in _windows_sessions()]
    return _linux_mutes()


def _set_session_mutes(mute: bool) -> int:
    if sys.platform == "win32":
        changed = 0
        for _pid, _mute, setter in _windows_sessions():
            setter(mute)
            changed += 1
        return changed
    return _linux_set_mutes(mute)


def _windows_sessions():
    import ctypes
    from ctypes import HRESULT, POINTER, byref, c_int, c_void_p
    from ctypes.wintypes import BOOL, DWORD

    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

        def __init__(self, text: str):
            import uuid

            parsed = uuid.UUID(text)
            super().__init__(
                parsed.time_low,
                parsed.time_mid,
                parsed.time_hi_version,
                (ctypes.c_ubyte * 8).from_buffer_copy(parsed.bytes[8:]),
            )

    def vt(obj, index, restype, *argtypes):
        vtbl = ctypes.cast(obj, POINTER(c_void_p))[0]
        func = ctypes.cast(vtbl, POINTER(c_void_p))[index]
        proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
        return proto(func)

    CLSCTX_ALL = 23
    eRender = 0
    eMultimedia = 1
    wanted = set(receiver_pids())
    if not wanted:
        return []

    enumerator = c_void_p()
    hr = ole32.CoCreateInstance(
        byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")),
        None,
        CLSCTX_ALL,
        byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")),
        byref(enumerator),
    )
    if hr:
        raise AudioError("could not open the Windows audio device list")

    device = c_void_p()
    hr = vt(enumerator, 4, HRESULT, c_int, c_int, POINTER(c_void_p))(
        enumerator, eRender, eMultimedia, byref(device)
    )
    if hr:
        raise AudioError("could not open the default playback device")

    manager = c_void_p()
    iid_manager = GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
    hr = vt(device, 3, HRESULT, POINTER(GUID), DWORD, c_void_p, POINTER(c_void_p))(
        device, byref(iid_manager), CLSCTX_ALL, None, byref(manager)
    )
    if hr:
        raise AudioError("could not open the playback sessions")

    sessions = c_void_p()
    hr = vt(manager, 5, HRESULT, POINTER(c_void_p))(manager, byref(sessions))
    if hr:
        raise AudioError("could not list playback sessions")

    count = ctypes.c_int()
    vt(sessions, 3, HRESULT, POINTER(ctypes.c_int))(sessions, byref(count))
    found = []
    iid_volume = GUID("87CE5498-68D6-44E5-9215-6DA47EF883D8")
    for index in range(count.value):
        control = c_void_p()
        if vt(sessions, 4, HRESULT, ctypes.c_int, POINTER(c_void_p))(sessions, index, byref(control)):
            continue
        control2 = c_void_p()
        iid_control2 = GUID("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
        if vt(control, 0, HRESULT, POINTER(GUID), POINTER(c_void_p))(
            control, byref(iid_control2), byref(control2)
        ):
            continue
        pid = DWORD()
        if vt(control2, 14, HRESULT, POINTER(DWORD))(control2, byref(pid)):
            continue
        if int(pid.value) not in wanted:
            continue
        volume = c_void_p()
        if vt(control, 0, HRESULT, POINTER(GUID), POINTER(c_void_p))(
            control, byref(iid_volume), byref(volume)
        ):
            continue
        muted_flag = BOOL()
        vt(volume, 6, HRESULT, POINTER(BOOL))(volume, byref(muted_flag))

        def setter(mute: bool, vol=volume) -> None:
            vt(vol, 5, HRESULT, BOOL, c_void_p)(vol, BOOL(mute), None)

        found.append((int(pid.value), bool(muted_flag.value), setter))
    return found


def _linux_sink_inputs() -> list[tuple[int, bool]]:
    import subprocess

    try:
        text = subprocess.check_output(["pactl", "list", "sink-inputs"], text=True, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        return []
    wanted = set(receiver_pids())
    current = None
    mute = False
    pid = None
    found: list[tuple[int, bool]] = []
    for line in text.splitlines() + ["Sink Input #"]:
        if line.startswith("Sink Input #"):
            if current is not None and pid in wanted:
                found.append((current, mute))
            current = int(line.split("#", 1)[1])
            mute = False
            pid = None
            continue
        stripped = line.strip()
        if stripped.startswith("Mute:"):
            mute = stripped.split(":", 1)[1].strip().lower() == "yes"
        elif "application.process.id" in stripped:
            try:
                pid = int(stripped.split("=", 1)[1].strip().strip('"'))
            except (IndexError, ValueError):
                pid = None
    return found


def _linux_mutes() -> list[bool]:
    return [mute for _idx, mute in _linux_sink_inputs()]


def _linux_set_mutes(mute: bool) -> int:
    import subprocess

    changed = 0
    flag = "1" if mute else "0"
    for idx, _mute in _linux_sink_inputs():
        subprocess.check_call(
            ["pactl", "set-sink-input-mute", str(idx), flag],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        changed += 1
    return changed
