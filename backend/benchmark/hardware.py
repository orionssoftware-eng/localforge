"""Raccolta del profilo hardware con sola libreria standard (nessuna dipendenza esterna)."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import subprocess
import sys


def _run_probe(command: list, timeout: float = 3.0) -> str | None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _total_memory_bytes() -> int | None:
    if sys.platform == "win32":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
        except Exception:
            return None
    if sys.platform == "darwin":
        output = _run_probe(["sysctl", "-n", "hw.memsize"])
        if output:
            try:
                return int(output)
            except ValueError:
                pass
        return None
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return int(parts[1]) * 1024
    except OSError:
        pass
    return None


def _cpu_model() -> str | None:
    if sys.platform == "win32":
        output = _run_probe(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name",
            ]
        )
        if output:
            return output.strip()
    else:
        output = _run_probe(["lscpu"])
        if output:
            for line in output.splitlines():
                if line.lower().startswith("model name:"):
                    return line.split(":", 1)[1].strip()
    return platform.processor() or None


def _gpus() -> list[dict]:
    """Rileva GPU NVIDIA (nome + VRAM) e, in fallback, schede video generiche su Windows."""
    nvidia = _run_probe(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
    )
    if nvidia:
        gpus = []
        for line in nvidia.splitlines():
            parts = [part.strip() for part in line.split(",")]
            if not parts or not parts[0]:
                continue
            entry = {"name": parts[0], "vram_mb": None}
            if len(parts) > 1:
                try:
                    entry["vram_mb"] = int(float(parts[1]))
                except ValueError:
                    pass
            gpus.append(entry)
        if gpus:
            return gpus

    if sys.platform == "win32":
        output = _run_probe(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_VideoController).Name",
            ]
        )
        if output:
            return [{"name": name.strip(), "vram_mb": None} for name in output.splitlines() if name.strip()]
    return []


def get_hardware_profile() -> dict:
    """Restituisce un riassunto hardware stabile e serializzabile per i benchmark."""
    total_bytes = _total_memory_bytes()
    total_gb = round(total_bytes / (1024 ** 3), 2) if total_bytes else None
    model = _cpu_model()
    if model:
        model = re.sub(r"\s+", " ", model).strip()
    return {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "cpu": {
            "model": model,
            "logical_cores": os.cpu_count(),
        },
        "memory": {
            "total_gb": total_gb,
        },
        "gpus": _gpus(),
    }
