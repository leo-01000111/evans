"""
The OpenRouter key in the system's own password store: Credential Manager on
Windows, the login keychain on a Mac.

*Connect OpenRouter* (:mod:`.connect`) puts it there; it is never written to
Evans's settings or to a file. Elsewhere :func:`available` is False and the key
lasts until Evans closes. None of these functions raises, and none of them
puts the key in a message or on a command line.
"""

from __future__ import annotations

import subprocess
import sys

SERVICE = "Evans OpenRouter key"
ACCOUNT = "evans"
#: Seconds to wait for the Mac's ``security`` tool.
_PATIENCE = 20


def available() -> bool:
    return sys.platform in ("win32", "darwin")


def save(key: str, service: str = SERVICE) -> bool:
    """Store ``key``, over an earlier one; whether it worked."""
    if not key or not key.isascii() or not key.isprintable() or " " in key \
            or '"' in key or "\\" in key:
        return False
    if sys.platform == "win32":
        return _win_save(key, service)
    if sys.platform == "darwin":
        # Read from its standard input: a command line can be seen by every
        # program on the computer.
        _security("-i", stdin=f'add-generic-password -U -a "{ACCOUNT}" '
                              f'-s "{service}" -w "{key}"\n')
        return load(service) == key
    return False


def load(service: str = SERVICE) -> str | None:
    if sys.platform == "win32":
        return _win_load(service)
    if sys.platform == "darwin":
        done = _security("find-generic-password", "-a", ACCOUNT,
                         "-s", service, "-w")
        if done is not None and done.returncode == 0:
            return done.stdout.strip() or None
    return None


def forget(service: str = SERVICE) -> bool:
    """Take the key out; whether none is left."""
    if sys.platform == "win32":
        _win_forget(service)
    elif sys.platform == "darwin":
        _security("delete-generic-password", "-a", ACCOUNT, "-s", service)
    return load(service) is None


def _security(*args: str, stdin: str | None = None):
    try:
        return subprocess.run(["/usr/bin/security", *args], input=stdin,
                              capture_output=True, text=True, timeout=_PATIENCE)
    except (OSError, subprocess.SubprocessError):
        return None


# ── Windows ───────────────────────────────────────────────────────

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _GENERIC = 1                       # CRED_TYPE_GENERIC
    _THIS_COMPUTER = 2                 # CRED_PERSIST_LOCAL_MACHINE

    class _Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    _PCredential = ctypes.POINTER(_Credential)
    _api = ctypes.WinDLL("advapi32", use_last_error=True)
    _api.CredWriteW.argtypes = [_PCredential, wintypes.DWORD]
    _api.CredWriteW.restype = wintypes.BOOL
    _api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.POINTER(_PCredential)]
    _api.CredReadW.restype = wintypes.BOOL
    _api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    _api.CredDeleteW.restype = wintypes.BOOL
    _api.CredFree.argtypes = [ctypes.c_void_p]
    _api.CredFree.restype = None

    def _win_save(key: str, service: str) -> bool:
        blob = ctypes.create_string_buffer(key.encode("ascii"), len(key))
        entry = _Credential(
            Type=_GENERIC, TargetName=service, UserName=ACCOUNT,
            CredentialBlobSize=len(key),
            CredentialBlob=ctypes.cast(blob, ctypes.POINTER(ctypes.c_char)),
            Persist=_THIS_COMPUTER)
        return bool(_api.CredWriteW(ctypes.byref(entry), 0))

    def _win_load(service: str) -> str | None:
        found = _PCredential()
        if not _api.CredReadW(service, _GENERIC, 0, ctypes.byref(found)):
            return None
        try:
            entry = found.contents
            raw = ctypes.string_at(entry.CredentialBlob, entry.CredentialBlobSize)
        finally:
            _api.CredFree(found)
        try:
            return raw.decode("ascii").strip() or None
        except UnicodeDecodeError:     # not one that Evans wrote
            return None

    def _win_forget(service: str) -> None:
        _api.CredDeleteW(service, _GENERIC, 0)
