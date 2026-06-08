"""Optional lightweight probe helpers for template-provided test IPs."""
from __future__ import annotations

import socket
import time
from typing import Any


def tcp_connect(host: str, port: int, timeout: float = 3.0) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            return {"host": host, "port": port, "open": True, "latency_ms": elapsed_ms}
    except OSError as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return {"host": host, "port": port, "open": False, "latency_ms": elapsed_ms, "error": str(exc)}
