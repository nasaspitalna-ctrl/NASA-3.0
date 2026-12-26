"""
NASA 3.0 Resource Monitor 1.1
Read-only CPU, RAM and process monitoring.
"""

import ctypes
import json
import math
import os
import platform
import threading
import time

from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path


VERSION = "1.1"


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class ResourceMonitor:

    def __init__(self):
        self._windows = platform.system() == "Windows"
        self._kernel32 = None
        self._psapi = None

        if self._windows:
            self._kernel32 = ctypes.WinDLL(
                "kernel32", use_last_error=True
            )
            self._psapi = ctypes.WinDLL(
                "psapi", use_last_error=True
            )

            self._kernel32.GetSystemTimes.argtypes = [
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
            ]
            self._kernel32.GetSystemTimes.restype = wintypes.BOOL

            self._kernel32.GlobalMemoryStatusEx.argtypes = [
                ctypes.POINTER(MEMORYSTATUSEX)
            ]
            self._kernel32.GlobalMemoryStatusEx.restype = wintypes.BOOL

            self._kernel32.GetCurrentProcess.argtypes = []
            self._kernel32.GetCurrentProcess.restype = wintypes.HANDLE

            self._psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            self._psapi.GetProcessMemoryInfo.restype = wintypes.BOOL

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_interval(interval):
        if (
            not isinstance(interval, (int, float))
            or isinstance(interval, bool)
            or not math.isfinite(interval)
            or not 0.1 <= interval <= 10
        ):
            raise ValueError(
                "interval must be between 0.1 and 10 seconds"
            )

    @staticmethod
    def _validate_threshold(value, name):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or not 0 <= value <= 100
        ):
            raise ValueError(
                "{} must be between 0 and 100".format(name)
            )

    def _windows_cpu_times(self):
        idle = FILETIME()
        kernel = FILETIME()
        user = FILETIME()

        ok = self._kernel32.GetSystemTimes(
            ctypes.byref(idle),
            ctypes.byref(kernel),
            ctypes.byref(user),
        )

        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        def to_int(value):
            return (
                (value.dwHighDateTime << 32)
                | value.dwLowDateTime
            )

        return to_int(idle), to_int(kernel), to_int(user)

    def _cpu_percent(self, interval):
        if self._windows:
            first = self._windows_cpu_times()
            time.sleep(interval)
            second = self._windows_cpu_times()

            idle_delta = second[0] - first[0]
            kernel_delta = second[1] - first[1]
            user_delta = second[2] - first[2]

            total = kernel_delta + user_delta

            if total <= 0:
                return 0.0

            busy = total - idle_delta

            return round(
                max(0.0, min(100.0, busy * 100.0 / total)),
                2,
            )

        return None

    def _memory(self):
        if self._windows:
            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)

            if not self._kernel32.GlobalMemoryStatusEx(
                ctypes.byref(status)
            ):
                raise ctypes.WinError(ctypes.get_last_error())

            total = int(status.ullTotalPhys)
            available = int(status.ullAvailPhys)
            used = total - available

            return {
                "total_bytes": total,
                "available_bytes": available,
                "used_bytes": used,
                "usage_percent": round(
                    used * 100.0 / total, 2
                ) if total else 0.0,
            }

        if hasattr(os, "sysconf"):
            try:
                page_size = os.sysconf("SC_PAGE_SIZE")
                total_pages = os.sysconf("SC_PHYS_PAGES")
                available_pages = os.sysconf("SC_AVPHYS_PAGES")

                total = page_size * total_pages
                available = page_size * available_pages
                used = total - available

                return {
                    "total_bytes": total,
                    "available_bytes": available,
                    "used_bytes": used,
                    "usage_percent": round(
                        used * 100.0 / total, 2
                    ) if total else 0.0,
                }
            except (OSError, ValueError):
                return None

        return None

    def _process_memory(self):
        if not self._windows:
            return None

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)

        handle = self._kernel32.GetCurrentProcess()

        ok = self._psapi.GetProcessMemoryInfo(
            handle,
            ctypes.byref(counters),
            counters.cb,
        )

        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        return {
            "working_set_bytes": int(counters.WorkingSetSize),
            "peak_working_set_bytes": int(
                counters.PeakWorkingSetSize
            ),
            "pagefile_bytes": int(counters.PagefileUsage),
        }

    def snapshot(self, interval=1.0):
        self._validate_interval(interval)

        cpu = self._cpu_percent(float(interval))

        return {
            "monitor_version": VERSION,
            "timestamp": self._timestamp(),
            "platform": platform.platform(),
            "cpu": {
                "usage_percent": cpu,
                "logical_processors": os.cpu_count(),
            },
            "memory": self._memory(),
            "process": {
                "pid": os.getpid(),
                "memory": self._process_memory(),
            },
        }

    def quick_snapshot(self):
        return {
            "monitor_version": VERSION,
            "timestamp": self._timestamp(),
            "platform": platform.platform(),
            "cpu": {
                "usage_percent": None,
                "logical_processors": os.cpu_count(),
            },
            "memory": self._memory(),
            "process": {
                "pid": os.getpid(),
                "memory": self._process_memory(),
            },
        }

    @staticmethod
    def _append_history(path, sample):
        if path is None:
            return

        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        with target.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(sample, ensure_ascii=False) + "\n"
            )

    def monitor(
        self,
        duration_seconds,
        interval=1.0,
        history_path=None,
        cpu_threshold=85.0,
        memory_threshold=90.0,
        stop_event=None,
    ):
        if (
            not isinstance(duration_seconds, (int, float))
            or isinstance(duration_seconds, bool)
            or not math.isfinite(duration_seconds)
            or not 0.1 <= duration_seconds <= 3600
        ):
            raise ValueError(
                "duration_seconds must be between 0.1 and 3600"
            )

        self._validate_interval(interval)
        self._validate_threshold(cpu_threshold, "cpu_threshold")
        self._validate_threshold(
            memory_threshold, "memory_threshold"
        )

        if stop_event is not None and not callable(
            getattr(stop_event, "is_set", None)
        ):
            raise ValueError("stop_event must provide is_set()")

        started = time.monotonic()
        samples = []
        alerts = []

        while time.monotonic() - started < duration_seconds:
            if stop_event is not None and stop_event.is_set():
                break

            remaining = duration_seconds - (
                time.monotonic() - started
            )

            sample_interval = min(float(interval), 10.0)

            if remaining < sample_interval:
                break

            sample = self.snapshot(interval=sample_interval)
            samples.append(sample)

            cpu = sample["cpu"]["usage_percent"]
            memory = sample["memory"]
            memory_usage = (
                memory.get("usage_percent")
                if isinstance(memory, dict) else None
            )

            sample_alerts = []

            if cpu is not None and cpu >= cpu_threshold:
                sample_alerts.append({
                    "type": "high_cpu",
                    "value": cpu,
                    "threshold": cpu_threshold,
                })

            if (
                memory_usage is not None
                and memory_usage >= memory_threshold
            ):
                sample_alerts.append({
                    "type": "high_memory",
                    "value": memory_usage,
                    "threshold": memory_threshold,
                })

            sample["alerts"] = sample_alerts
            alerts.extend(sample_alerts)

            self._append_history(history_path, sample)

            if stop_event is not None and stop_event.is_set():
                break

        cpu_values = [
            item["cpu"]["usage_percent"]
            for item in samples
            if item["cpu"]["usage_percent"] is not None
        ]

        memory_values = [
            item["memory"]["usage_percent"]
            for item in samples
            if isinstance(item.get("memory"), dict)
            and item["memory"].get("usage_percent") is not None
        ]

        process_values = [
            item["process"]["memory"]["working_set_bytes"]
            for item in samples
            if isinstance(item["process"].get("memory"), dict)
        ]

        elapsed = time.monotonic() - started

        return {
            "monitor_version": VERSION,
            "status": "stopped" if (
                stop_event is not None and stop_event.is_set()
            ) else "completed",
            "started_at": (
                samples[0]["timestamp"] if samples else None
            ),
            "finished_at": self._timestamp(),
            "duration_seconds": round(elapsed, 4),
            "samples_count": len(samples),
            "statistics": {
                "cpu": {
                    "average_percent": round(
                        sum(cpu_values) / len(cpu_values), 2
                    ) if cpu_values else None,
                    "peak_percent": max(cpu_values) if cpu_values else None,
                },
                "memory": {
                    "average_percent": round(
                        sum(memory_values) / len(memory_values), 2
                    ) if memory_values else None,
                    "peak_percent": (
                        max(memory_values) if memory_values else None
                    ),
                },
                "process": {
                    "peak_working_set_bytes": (
                        max(process_values) if process_values else None
                    ),
                },
            },
            "alerts_count": len(alerts),
            "alerts": alerts,
            "history_path": (
                str(Path(history_path).resolve())
                if history_path is not None else None
            ),
        }