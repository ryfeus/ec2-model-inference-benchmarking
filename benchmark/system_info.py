from __future__ import annotations

import platform
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any


def _load_nvml():
    try:
        import pynvml
    except ImportError:
        return None
    return pynvml


def collect_system_info(ort_module: Any) -> dict[str, Any]:
    return {
        "platform": platform.system().lower(),
        "platform_release": platform.release(),
        "machine": platform.machine(),
        "python_version": sys.version.split()[0],
        "onnxruntime_version": getattr(ort_module, "__version__", "unknown"),
        "available_providers": list(ort_module.get_available_providers()),
    }


def detect_gpu_info() -> dict[str, Any]:
    pynvml = _load_nvml()
    if pynvml is None:
        return {
            "available": False,
            "name": None,
            "utilization_percent_avg": None,
            "memory_used_mb_max": None,
        }

    try:
        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        name = pynvml.nvmlDeviceGetName(handle)
        return {
            "available": True,
            "name": name.decode("utf-8") if isinstance(name, bytes) else str(name),
            "utilization_percent_avg": None,
            "memory_used_mb_max": None,
        }
    except Exception:
        return {
            "available": False,
            "name": None,
            "utilization_percent_avg": None,
            "memory_used_mb_max": None,
        }
    finally:
        try:
            pynvml.nvmlShutdown()
        except Exception:
            pass


@dataclass
class GpuMonitor:
    poll_interval_seconds: float = 0.5

    def __post_init__(self) -> None:
        self._samples: list[tuple[int, int]] = []
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._gpu_name: str | None = None

    def start(self) -> None:
        pynvml = _load_nvml()
        if pynvml is None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        pynvml = _load_nvml()
        if pynvml is None:
            return
        try:
            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(handle)
            self._gpu_name = name.decode("utf-8") if isinstance(name, bytes) else str(name)
            while not self._stop_event.is_set():
                utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
                memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
                self._samples.append((int(utilization.gpu), int(memory.used / (1024 * 1024))))
                time.sleep(self.poll_interval_seconds)
        except Exception:
            self._samples.clear()
            self._gpu_name = None
        finally:
            try:
                pynvml.nvmlShutdown()
            except Exception:
                pass

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def snapshot(self) -> dict[str, Any]:
        if not self._samples:
            return {
                "available": self._gpu_name is not None,
                "name": self._gpu_name,
                "utilization_percent_avg": None,
                "memory_used_mb_max": None,
            }

        avg_util = sum(sample[0] for sample in self._samples) / len(self._samples)
        max_memory = max(sample[1] for sample in self._samples)
        return {
            "available": True,
            "name": self._gpu_name,
            "utilization_percent_avg": avg_util,
            "memory_used_mb_max": max_memory,
        }
