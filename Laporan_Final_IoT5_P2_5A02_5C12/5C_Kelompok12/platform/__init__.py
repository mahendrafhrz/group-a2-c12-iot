"""Paket utama Platform Kelas 5C.

Sekaligus meneruskan atribut modul standar Python `platform` agar nama direktori
`platform/` (sesuai struktur arsip wajib 5C) tidak membentrokkan pustaka pihak ketiga
seperti pytest/uvicorn/httpx saat dijalankan dari akar repositori.
"""

from __future__ import annotations

import importlib.util
import os
import sysconfig

_stdlib_platform = os.path.join(sysconfig.get_path("stdlib"), "platform.py")
if os.path.exists(_stdlib_platform):
    _spec = importlib.util.spec_from_file_location("_stdlib_platform", _stdlib_platform)
    if _spec is not None and _spec.loader is not None:
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        for _name, _val in _mod.__dict__.items():
            if not _name.startswith("__"):
                globals()[_name] = _val
