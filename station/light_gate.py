"""光線閘門：光線不合格時不把來源照片送進 SSAT++（報告第四節加分項目）。

子指令
  check                    取目前讀值判斷能否拍攝／送模型
  capture PHOTO            拍照當下把光線狀態綁定到照片（以 SHA-256 識別，不複製照片）
  run [--photo P] -- CMD   先檢查，合格才執行 CMD（例如 ai_snapshot/run_image.py）

讀值來源（--source）
  file  讀 serial_bridge.py 寫出的 latest.json（預設，USB 連線即可）
  mqtt  直接訂閱 MQTT，等待一筆新讀值（需要 paho-mqtt）

結束碼：0 = 合格／已執行；2 = 光線不合格（DARK/BRIGHT/ERROR）；3 = 沒有新鮮讀值；
run 合格時回傳 CMD 本身的結束碼。

範例
  python station/light_gate.py check
  python station/light_gate.py capture my_photo.jpg
  python station/light_gate.py run -- python ai_snapshot/run_image.py --source my_photo.jpg --style s.jpg --bare b.png

注意：照度合格只代表環境照度在暫定範圍內，不代表照片品質、妝容自然度或隱私防護效果。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
from light_rules import Reading  # noqa: E402

DEFAULT_LOG_DIR = Path(__file__).resolve().parent / "logs"
EXIT_OK, EXIT_BLOCKED, EXIT_NO_DATA = 0, 2, 3
CAPTURE_FIELDS = ["photo_name", "photo_sha256", "recorded_at", "lux", "state", "src", "seq", "decision", "reason"]


@dataclass
class Decision:
    allowed: bool
    code: int
    reason: str


def decide(reading: Optional[Reading], now: float, max_age_s: float, allow_inject: bool = False) -> Decision:
    """純函式：依讀值決定是否放行。"""
    if reading is None:
        return Decision(False, EXIT_NO_DATA, "no reading from light station")
    age = now - reading.recv_ts
    if age > max_age_s:
        return Decision(False, EXIT_NO_DATA, f"reading is stale ({age:.1f}s old > {max_age_s:.0f}s)")
    if reading.src != "sensor" and not allow_inject:
        return Decision(False, EXIT_BLOCKED,
                        f"reading source is '{reading.src}' (injected/simulated test value, not a measurement)")
    if reading.state != "OK":
        detail = f"{reading.lux:.1f} lx" if reading.lux is not None else (reading.err or "no value")
        return Decision(False, EXIT_BLOCKED, f"light state {reading.state} ({detail})")
    return Decision(True, EXIT_OK, f"light OK ({reading.lux:.1f} lx)")


def decide_recorded(row: dict) -> Decision:
    """拍照時已綁定的紀錄：以當時狀態為準，不看現在的光線。"""
    if row.get("state") == "OK" and row.get("src") == "sensor":
        return Decision(True, EXIT_OK, f"recorded at capture: OK ({row.get('lux')} lx, {row.get('recorded_at')})")
    return Decision(False, EXIT_BLOCKED,
                    f"recorded at capture: {row.get('state')} src={row.get('src')} ({row.get('recorded_at')})")


# ---------- 讀值來源 ----------

def read_latest_file(log_dir: Path) -> Optional[Reading]:
    path = log_dir / "latest.json"
    try:
        return Reading.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def read_mqtt(host: str, port: int, topic: str, wait_s: float) -> Optional[Reading]:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise SystemExit("--source mqtt needs paho-mqtt: pip install -r station/requirements.txt")
    got: list[Reading] = []

    def on_message(_c, _u, msg):
        try:
            r = Reading.from_dict(json.loads(msg.payload.decode("utf-8")), recv_ts=time.time())
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            return
        if not msg.retain:  # 保留訊息可能是很久以前的，不採用
            got.append(r)

    client = _make_mqtt_client(mqtt, "preshare-gate")
    client.on_message = on_message
    client.connect(host, port, keepalive=30)
    client.subscribe(topic)
    deadline = time.time() + wait_s
    client.loop_start()
    try:
        while not got and time.time() < deadline:
            time.sleep(0.1)
    finally:
        client.loop_stop()
        client.disconnect()
    return got[-1] if got else None


def _make_mqtt_client(mqtt, prefix: str):
    cid = f"{prefix}-{int(time.time() * 1000) % 100000}"
    try:  # paho-mqtt 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
    except AttributeError:  # paho-mqtt 1.x
        return mqtt.Client(client_id=cid)


def get_reading(args) -> Optional[Reading]:
    if args.source == "mqtt":
        return read_mqtt(args.mqtt_host, args.mqtt_port, args.mqtt_topic, args.wait)
    deadline = time.time() + args.wait
    while True:
        r = read_latest_file(args.log_dir)
        if r is not None and time.time() - r.recv_ts <= args.max_age:
            return r
        if time.time() >= deadline:
            return r
        time.sleep(0.2)


# ---------- 照片綁定 ----------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def append_capture(log_dir: Path, photo: Path, reading: Optional[Reading], decision: Decision) -> dict:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "captures.csv"
    row = {
        "photo_name": photo.name, "photo_sha256": sha256_file(photo),
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "lux": "" if reading is None or reading.lux is None else f"{reading.lux:.1f}",
        "state": "NO_DATA" if reading is None else reading.state,
        "src": "" if reading is None else reading.src,
        "seq": "" if reading is None else reading.seq,
        "decision": "allow" if decision.allowed else "block", "reason": decision.reason,
    }
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAPTURE_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


def find_capture(log_dir: Path, photo: Path) -> Optional[dict]:
    path = log_dir / "captures.csv"
    if not path.exists():
        return None
    digest = sha256_file(photo)
    found = None
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("photo_sha256") == digest:
                found = row  # 取最後一筆
    return found


def photo_from_command(cmd: Sequence[str]) -> Optional[Path]:
    """從 run_image.py 的參數找 --source。"""
    for i, tok in enumerate(cmd):
        if tok == "--source" and i + 1 < len(cmd):
            return Path(cmd[i + 1])
        if tok.startswith("--source="):
            return Path(tok.split("=", 1)[1])
    return None


# ---------- CLI ----------

def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", choices=["file", "mqtt"], default="file")
    p.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    p.add_argument("--max-age", type=float, default=10.0, help="讀值最舊可接受秒數（預設 10）")
    p.add_argument("--wait", type=float, default=5.0, help="等待新讀值的秒數（預設 5）")
    p.add_argument("--allow-inject", action="store_true", help="允許 inject/sim 測試值通過（只用於測試）")
    p.add_argument("--mqtt-host", default="broker.emqx.io")
    p.add_argument("--mqtt-port", type=int, default=1883)
    p.add_argument("--mqtt-topic", default="preshare12/light")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    pc = sub.add_parser("capture")
    pc.add_argument("photo", type=Path)
    pr = sub.add_parser("run")
    pr.add_argument("--photo", type=Path, help="要檢查的來源照片；省略時取 CMD 中的 --source")
    pr.add_argument("--force", action="store_true", help="光線不合格仍執行（輸出會標示 override）")
    pr.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args(argv)

    if args.cmd == "check":
        r = get_reading(args)
        d = decide(r, time.time(), args.max_age, args.allow_inject)
        print(("PASS: " if d.allowed else "BLOCK: ") + d.reason)
        return d.code

    if args.cmd == "capture":
        if not args.photo.is_file():
            raise SystemExit(f"photo not found: {args.photo}")
        r = get_reading(args)
        d = decide(r, time.time(), args.max_age, args.allow_inject)
        row = append_capture(args.log_dir, args.photo, r, d)
        print(f"{'PASS' if d.allowed else 'BLOCK'}: {d.reason}")
        print(f"recorded {row['photo_name']} sha256={row['photo_sha256'][:12]}... -> {args.log_dir / 'captures.csv'}")
        return d.code

    # run
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise SystemExit("usage: light_gate.py run [--photo P] -- <command ...>")
    photo = args.photo or photo_from_command(cmd)
    recorded = find_capture(args.log_dir, photo) if photo and photo.is_file() else None
    if recorded is not None:
        d = decide_recorded(recorded)
    else:
        if photo is not None:
            print("note: no capture record for this photo; using the live reading (assumes it is shot now)")
        d = decide(get_reading(args), time.time(), args.max_age, args.allow_inject)
    print(("PASS: " if d.allowed else "BLOCK: ") + d.reason)
    if not d.allowed and not args.force:
        print("SSAT++ not started. Fix the lighting and re-shoot, or use --force to override.")
        return d.code
    if not d.allowed:
        print("override: --force given, running anyway")
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
