"""USB Serial 橋接：讀取感測站每行 JSON，留下拍攝光線紀錄，並可轉送 MQTT。

輸出（預設 station/logs/，已列入 .gitignore）
  latest.json            最新一筆（給 light_gate.py 使用），原子寫入
  readings-YYYYMMDD.csv  每筆讀值，含主機時間

用法
  python station/serial_bridge.py --list                     列出序列埠
  python station/serial_bridge.py --port COM5                Windows
  python station/serial_bridge.py --port /dev/ttyUSB0 --mqtt 同時轉送 MQTT（給 Dashboard）
  python station/serial_bridge.py --simulate                 沒有板子時產生模擬讀值（標記 src=sim）

板子本身可以直接發 MQTT（韌體 ENABLE_MQTT=1）；Wi-Fi 不方便時改用本程式從 USB 轉送，Dashboard 不用改。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import Iterator, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from light_rules import Debouncer, Reading, parse_line  # noqa: E402

DEFAULT_LOG_DIR = Path(__file__).resolve().parent / "logs"
CSV_FIELDS = ["recv_iso", "recv_ts", "seq", "uptime_ms", "raw", "lux", "state", "src", "err"]


def write_latest(log_dir: Path, r: Reading) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    tmp = log_dir / "latest.json.tmp"
    tmp.write_text(json.dumps(r.to_dict()), encoding="utf-8")
    os.replace(tmp, log_dir / "latest.json")


def append_csv(log_dir: Path, r: Reading) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / time.strftime("readings-%Y%m%d.csv", time.localtime(r.recv_ts))
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(CSV_FIELDS)
        w.writerow([
            time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(r.recv_ts)), f"{r.recv_ts:.3f}",
            r.seq, r.uptime_ms, "" if r.raw is None else r.raw,
            "" if r.lux is None else f"{r.lux:.1f}", r.state, r.src, r.err or "",
        ])


def serial_lines(port: str, baud: int) -> Iterator[str]:
    try:
        import serial  # pyserial
    except ImportError:
        raise SystemExit("needs pyserial: pip install -r station/requirements.txt")
    with serial.Serial(port, baud, timeout=1) as ser:
        print(f"# reading {port} @ {baud}", file=sys.stderr)
        while True:
            b = ser.readline()
            if b:
                yield b.decode("utf-8", errors="replace")


def simulated_lines(interval: float) -> Iterator[str]:
    """模擬韌體輸出：照度緩慢循環經過 DARK → OK → BRIGHT，偶爾插入 ERROR。"""
    deb = Debouncer()
    seq = 0
    t0 = time.time()
    while True:
        seq += 1
        t = time.time() - t0
        up = int(t * 1000)
        if seq % 40 == 0:
            st = deb.error()
            yield json.dumps({"seq": seq, "up": up, "raw": None, "lux": None, "st": st,
                              "err": "i2c_nack", "src": "sim"})
        else:
            lux = max(1.0, 900 + 1400 * math.sin(t / 8.0) + random.uniform(-40, 40))
            st = deb.update(lux)
            yield json.dumps({"seq": seq, "up": up, "raw": int(lux * 1.2), "lux": round(lux, 1),
                              "st": st, "src": "sim"})
        time.sleep(interval)


def list_ports() -> None:
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        raise SystemExit("needs pyserial: pip install -r station/requirements.txt")
    for p in lp.comports():
        print(f"{p.device}\t{p.description}")


class MqttForwarder:
    def __init__(self, host: str, port: int, topic: str):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            raise SystemExit("--mqtt needs paho-mqtt: pip install -r station/requirements.txt")
        cid = f"preshare-bridge-{int(time.time() * 1000) % 100000}"
        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        except AttributeError:
            self.client = mqtt.Client(client_id=cid)
        self.topic = topic
        self.client.connect_async(host, port, keepalive=30)
        self.client.loop_start()
        print(f"# mqtt -> {host}:{port} topic={topic}", file=sys.stderr)

    def publish(self, r: Reading) -> None:
        d = r.to_dict()
        d.pop("recv_ts", None)
        d = {k: v for k, v in d.items() if v is not None or k in ("lux", "raw")}
        self.client.publish(self.topic, json.dumps(d, separators=(",", ":")))


def run(lines: Iterator[str], log_dir: Path, forwarder: Optional[MqttForwarder], quiet: bool,
        limit: Optional[int] = None) -> int:
    n = 0
    for line in lines:
        r = parse_line(line, recv_ts=time.time())
        if r is None:
            if line.strip() and not quiet:
                print(line.rstrip())  # 韌體的 # 提示行原樣顯示
            continue
        write_latest(log_dir, r)
        append_csv(log_dir, r)
        if forwarder:
            forwarder.publish(r)
        if not quiet:
            lux = "  --  " if r.lux is None else f"{r.lux:7.1f}"
            extra = f" ({r.err})" if r.err else ""
            print(f"{time.strftime('%H:%M:%S')}  seq={r.seq:<5} {lux} lx  {r.state:<6} src={r.src}{extra}")
        n += 1
        if limit and n >= limit:
            break
    return n


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="序列埠，例如 COM5 或 /dev/ttyUSB0")
    src.add_argument("--simulate", action="store_true", help="無硬體模擬（src=sim，閘門預設不放行）")
    src.add_argument("--list", action="store_true", help="列出序列埠")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    p.add_argument("--interval", type=float, default=1.0, help="模擬模式的輸出間隔秒數")
    p.add_argument("--limit", type=int, help="處理幾筆後結束（測試用）")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--mqtt", action="store_true", help="轉送到 MQTT")
    p.add_argument("--mqtt-host", default="broker.emqx.io")
    p.add_argument("--mqtt-port", type=int, default=1883)
    p.add_argument("--mqtt-topic", default="preshare12/light")
    a = p.parse_args(argv)
    if a.list:
        list_ports()
        return 0
    fwd = MqttForwarder(a.mqtt_host, a.mqtt_port, a.mqtt_topic) if a.mqtt else None
    lines = simulated_lines(a.interval) if a.simulate else serial_lines(a.port, a.baud)
    try:
        run(lines, a.log_dir, fwd, a.quiet, a.limit)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
