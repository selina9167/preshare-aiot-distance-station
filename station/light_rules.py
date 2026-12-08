"""照度狀態規則（與 firmware/light_station/light_rules.h 同步）以及感測站輸出解析。

只使用標準函式庫。tests/test_light_station.py 會比對本檔與 C 標頭的判定結果。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Optional

DARK_BELOW_LUX = 200.0
BRIGHT_ABOVE_LUX = 2000.0
DEBOUNCE_COUNT = 3
STATES = ("DARK", "OK", "BRIGHT", "ERROR")


def classify(lux: float) -> str:
    """單筆判定：200 與 2000 兩端點都算 OK。"""
    if lux < DARK_BELOW_LUX:
        return "DARK"
    if lux > BRIGHT_ABOVE_LUX:
        return "BRIGHT"
    return "OK"


class Debouncer:
    """與 C 版 LightDebouncer 相同的去抖動邏輯。"""

    def __init__(self) -> None:
        self.stable = "ERROR"
        self.candidate = "ERROR"
        self.count = 0
        self.initialized = False

    def update(self, lux: float) -> str:
        now = classify(lux)
        if not self.initialized or self.stable == "ERROR":
            self.stable = self.candidate = now
            self.count = 0
            self.initialized = True
            return self.stable
        if now == self.stable:
            self.candidate = now
            self.count = 0
            return self.stable
        if now == self.candidate:
            self.count += 1
        else:
            self.candidate = now
            self.count = 1
        if self.count >= DEBOUNCE_COUNT:
            self.stable = now
            self.count = 0
        return self.stable

    def error(self) -> str:
        self.stable = self.candidate = "ERROR"
        self.count = 0
        self.initialized = True
        return self.stable


@dataclass
class Reading:
    """一筆感測站輸出。recv_ts 是主機收到的時間（板子沒有 RTC，以主機時間判斷新鮮度）。"""

    seq: int
    uptime_ms: int
    lux: Optional[float]
    state: str
    src: str
    raw: Optional[int] = None
    err: Optional[str] = None
    recv_ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "seq": self.seq, "up": self.uptime_ms, "raw": self.raw, "lux": self.lux,
            "st": self.state, "src": self.src, "err": self.err, "recv_ts": round(self.recv_ts, 3),
        }

    @classmethod
    def from_dict(cls, d: dict, recv_ts: Optional[float] = None) -> "Reading":
        state = d.get("st")
        if state not in STATES:
            raise ValueError(f"unknown state: {state!r}")
        lux = d.get("lux")
        if state == "ERROR":
            lux = None  # ERROR 一律不帶數值
        elif not isinstance(lux, (int, float)):
            raise ValueError("non-ERROR reading without numeric lux")
        ts = recv_ts if recv_ts is not None else d.get("recv_ts", time.time())
        return cls(
            seq=int(d.get("seq", 0)), uptime_ms=int(d.get("up", 0)),
            lux=None if lux is None else float(lux), state=state,
            src=str(d.get("src", "sensor")), raw=d.get("raw"), err=d.get("err"), recv_ts=float(ts),
        )


def parse_line(line: str, recv_ts: Optional[float] = None) -> Optional[Reading]:
    """解析韌體輸出的一行；# 開頭的提示行、空行或格式錯誤回傳 None。"""
    line = line.strip()
    if not line or line.startswith("#") or not line.startswith("{"):
        return None
    try:
        return Reading.from_dict(json.loads(line), recv_ts=recv_ts)
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
