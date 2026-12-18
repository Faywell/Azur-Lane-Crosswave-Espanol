"""Lectura de recursos RCDATA sin ejecutar el instalador."""

import ctypes
import hashlib
from ctypes import wintypes


def recursos_del_exe(ruta, identificadores, salidas=None, tipo=10):
    win = ctypes.WinDLL("kernel32", use_last_error=True)
    win.LoadLibraryExW.argtypes = (wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD)
    win.LoadLibraryExW.restype = wintypes.HMODULE
    win.FindResourceW.argtypes = (wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p)
    win.FindResourceW.restype = wintypes.HRSRC
    win.LoadResource.argtypes = (wintypes.HMODULE, wintypes.HRSRC)
    win.LoadResource.restype = wintypes.HGLOBAL
    win.SizeofResource.argtypes = (wintypes.HMODULE, wintypes.HRSRC)
    win.SizeofResource.restype = wintypes.DWORD
    win.LockResource.argtypes = (wintypes.HGLOBAL,)
    win.LockResource.restype = ctypes.c_void_p
    win.FreeLibrary.argtypes = (wintypes.HMODULE,)
    win.FreeLibrary.restype = wintypes.BOOL
    modulo = win.LoadLibraryExW(str(ruta), None, 0x22)
    if not modulo:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        resultados = {}
        for identificador in identificadores:
            recurso = win.FindResourceW(modulo, identificador, tipo)
            if not recurso:
                raise ctypes.WinError(ctypes.get_last_error())
            bytes_recurso = win.SizeofResource(modulo, recurso)
            datos = win.LockResource(win.LoadResource(modulo, recurso))
            if not datos or not bytes_recurso:
                raise ctypes.WinError(ctypes.get_last_error())
            vistas = (ctypes.c_ubyte * bytes_recurso).from_address(datos)
            if salidas and identificador in salidas:
                salidas[identificador].write_bytes(vistas)
            resultados[identificador] = {
                "bytes": bytes_recurso, "sha256": hashlib.sha256(vistas).hexdigest()
            }
        return resultados
    finally:
        win.FreeLibrary(modulo)
