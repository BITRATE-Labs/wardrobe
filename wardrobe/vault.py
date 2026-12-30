"""Keep the connection separate from catalog exports, SQLite backups and logs."""

import ctypes
from pathlib import Path
import secrets
import sys

from . import model as m
from .remote import SyncError, check_token


def _protect(value, decrypt=False):
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.addressof(buffer))
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    action = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    action.restype = w.BOOL
    action.argtypes = [ctypes.POINTER(Blob)] + [ctypes.c_void_p] * 4 + [w.DWORD, ctypes.POINTER(Blob)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    # Per-user Windows DPAPI. Disable OS prompts, never set machine-wide access.
    if not action(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise SyncError("Could not access this Windows account’s saved connection.", 0)
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(output.data, 0, output.size)
        kernel.LocalFree(output.data)


def _keyring():
    try:
        import keyring
        provider = keyring.get_keyring()
        supported = ("keyring.backends.macOS", "keyring.backends.SecretService", "keyring.backends.kwallet")
        if type(provider).__module__ in supported:
            return provider
        for candidate in getattr(provider, "backends", []):
            if type(candidate).__module__ in supported:
                return candidate
    except (ImportError, RuntimeError):
        pass
    raise SyncError("Install keyring with an unlocked system keychain to connect.", 0)


def _path(folder, name):
    m.require(isinstance(name, str) and len(name) == 32 and all(c in "0123456789abcdef" for c in name),
              "Invalid local connection")
    return Path(folder) / ("connection-" + name + ".secret")


def save(folder, token):
    name = secrets.token_hex(16)
    check_token(token)
    if sys.platform == "win32":
        encrypted = _protect(token.encode("ascii"))
        with _path(folder, name).open("xb") as out:
            out.write(encrypted)
    else:
        _keyring().set_password("Wardrobe", name, token)
    return name


def load(folder, name):
    path = _path(folder, name)
    if sys.platform == "win32":
        if not path.is_file():
            raise SyncError("Reconnect to VRDex on this computer.", 0)
        return check_token(_protect(path.read_bytes(), True).decode("ascii"))
    return check_token(_keyring().get_password("Wardrobe", name))


def drop(folder, name):
    if not name:
        return
    path = _path(folder, name)
    if sys.platform == "win32":
        path.unlink(missing_ok=True)
    else:
        _keyring().delete_password("Wardrobe", name)
