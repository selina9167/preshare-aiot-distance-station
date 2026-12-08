"""感測站軟體測試：規則、C/Python 一致性、韌體主機模擬、閘門與 Serial 橋接。

全部是軟體測試，不是硬體驗證；硬體結果另記於 hardware/test-results-template.csv。
gcc/g++ 不存在時，相關測試自動略過。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATION = ROOT / "station"
HOST = ROOT / "tests" / "firmware_host"
sys.path.insert(0, str(STATION))

import light_gate  # noqa: E402
import serial_bridge  # noqa: E402
from light_rules import Debouncer, Reading, classify, parse_line  # noqa: E402

SEQUENCE = ["600", "50", "50", "50", "199.99", "200", "200", "200", "2000", "2000.01", "2000.01",
            "2000.01", "E", "150", "150", "600", "150", "600", "1", "65535", "E", "E", "300"]


def py_dump(seq):
    d, out = Debouncer(), []
    for v in seq:
        if v == "E":
            out.append(f"ERROR {d.error()}")
        else:
            out.append(f"{classify(float(v))} {d.update(float(v))}")
    return out


class RulesTest(unittest.TestCase):
    def test_boundaries_inclusive(self):
        self.assertEqual(classify(199.9), "DARK")
        self.assertEqual(classify(200), "OK")
        self.assertEqual(classify(2000), "OK")
        self.assertEqual(classify(2000.1), "BRIGHT")

    def test_debounce_needs_three(self):
        d = Debouncer()
        self.assertEqual(d.update(600), "OK")
        self.assertEqual(d.update(50), "OK")
        self.assertEqual(d.update(50), "OK")
        self.assertEqual(d.update(50), "DARK")

    def test_error_immediate_and_recovery_immediate(self):
        d = Debouncer()
        d.update(600)
        self.assertEqual(d.error(), "ERROR")
        self.assertEqual(d.update(50), "DARK")

    def test_parse_line(self):
        r = parse_line('{"seq":3,"up":100,"raw":720,"lux":600.0,"st":"OK","src":"sensor"}', recv_ts=1.0)
        self.assertEqual((r.state, r.lux, r.recv_ts), ("OK", 600.0, 1.0))
        e = parse_line('{"seq":4,"up":1,"raw":null,"lux":123,"st":"ERROR","err":"i2c_nack","src":"sensor"}')
        self.assertIsNone(e.lux)  # ERROR 不得帶數值
        self.assertIsNone(parse_line("# state OK -> DARK"))
        self.assertIsNone(parse_line('{"st":"OK","lux":null}'))
        self.assertIsNone(parse_line("garbage"))


@unittest.skipUnless(shutil.which("gcc"), "gcc not available")
class CParityTest(unittest.TestCase):
    def test_c_and_python_rules_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "dump"
            subprocess.run(["gcc", "-std=c99", "-Wall", "-Werror", "-o", str(exe),
                            str(HOST / "rules_dump.c")], check=True)
            out = subprocess.run([str(exe)], input="\n".join(SEQUENCE) + "\n", text=True,
                                 capture_output=True, check=True).stdout.split("\n")[:-1]
        self.assertEqual(out, py_dump(SEQUENCE))


@unittest.skipUnless(shutil.which("g++"), "g++ not available")
class FirmwareHostSimTest(unittest.TestCase):
    def test_sketch_compiles_and_scenarios_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "sim"
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                            "-I", str(HOST), "-o", str(exe), str(HOST / "sim_main.cpp")], check=True)
            res = subprocess.run([str(exe)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("ALL PASS", res.stdout)


@unittest.skipUnless(shutil.which("g++"), "g++ not available")
class DistanceFirmwareHostSimTest(unittest.TestCase):
    def test_distance_sketch_compiles_and_scenarios_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "dist"
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                            "-I", str(HOST), "-o", str(exe), str(HOST / "sim_distance.cpp")], check=True)
            res = subprocess.run([str(exe)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("ALL PASS", res.stdout)


def reading(state="OK", lux=600.0, src="sensor", age=0.0, now=1000.0):
    return Reading(seq=1, uptime_ms=1, lux=None if state == "ERROR" else lux, state=state, src=src,
                   recv_ts=now - age)


class GateDecisionTest(unittest.TestCase):
    def test_ok_passes(self):
        self.assertTrue(light_gate.decide(reading(), 1000, 10).allowed)

    def test_blocks(self):
        cases = [(None, light_gate.EXIT_NO_DATA), (reading(age=11), light_gate.EXIT_NO_DATA),
                 (reading("DARK", 50), light_gate.EXIT_BLOCKED), (reading("BRIGHT", 5000), light_gate.EXIT_BLOCKED),
                 (reading("ERROR"), light_gate.EXIT_BLOCKED), (reading(src="inject"), light_gate.EXIT_BLOCKED),
                 (reading(src="sim"), light_gate.EXIT_BLOCKED)]
        for r, code in cases:
            d = light_gate.decide(r, 1000, 10)
            self.assertFalse(d.allowed, d.reason)
            self.assertEqual(d.code, code)

    def test_allow_inject_flag(self):
        self.assertTrue(light_gate.decide(reading(src="inject"), 1000, 10, allow_inject=True).allowed)

    def test_photo_from_command(self):
        self.assertEqual(light_gate.photo_from_command(["python", "x.py", "--source", "a.jpg"]), Path("a.jpg"))
        self.assertEqual(light_gate.photo_from_command(["--source=b.png"]), Path("b.png"))
        self.assertIsNone(light_gate.photo_from_command(["--style", "s.jpg"]))


class BridgeAndGateEndToEndTest(unittest.TestCase):
    """模擬板子輸出 → serial_bridge → latest.json / CSV → light_gate CLI。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "logs"
        self.photo = Path(self.tmp.name) / "photo.jpg"
        self.photo.write_bytes(b"not really a jpeg")

    def tearDown(self):
        self.tmp.cleanup()

    def feed(self, *lines):
        serial_bridge.run(iter(lines), self.log, None, quiet=True)

    def gate(self, *args):
        return light_gate.main(["--log-dir", str(self.log), "--wait", "0", *args])

    def test_flow(self):
        self.assertEqual(self.gate("check"), light_gate.EXIT_NO_DATA)

        self.feed("# boot", '{"seq":1,"up":1000,"raw":720,"lux":600.0,"st":"OK","src":"sensor"}')
        latest = json.loads((self.log / "latest.json").read_text())
        self.assertEqual(latest["st"], "OK")
        self.assertEqual(len(list(self.log.glob("readings-*.csv"))), 1)
        self.assertEqual(self.gate("check"), light_gate.EXIT_OK)

        # 拍照當下記錄 OK，之後光線變暗也仍以拍照時的紀錄為準
        self.assertEqual(self.gate("capture", str(self.photo)), light_gate.EXIT_OK)
        self.feed('{"seq":2,"up":2000,"raw":60,"lux":50.0,"st":"DARK","src":"sensor"}')
        self.assertEqual(self.gate("check"), light_gate.EXIT_BLOCKED)
        ok_cmd = [sys.executable, "-c", "import sys; sys.exit(0)", "--source", str(self.photo)]
        self.assertEqual(self.gate("run", "--", *ok_cmd), 0)

        # 沒有拍照紀錄的照片 → 用現在的讀值（DARK）→ 不執行
        other = Path(self.tmp.name) / "other.jpg"
        other.write_bytes(b"different")
        marker = Path(self.tmp.name) / "ran"
        cmd = [sys.executable, "-c", f"open({str(marker)!r},'w').write('x')", "--source", str(other)]
        self.assertEqual(self.gate("run", "--", *cmd), light_gate.EXIT_BLOCKED)
        self.assertFalse(marker.exists())
        self.assertEqual(self.gate("run", "--force", "--", *cmd), 0)
        self.assertTrue(marker.exists())

        # ERROR 與過期讀值
        self.feed('{"seq":3,"up":3000,"raw":null,"lux":null,"st":"ERROR","err":"i2c_nack","src":"sensor"}')
        self.assertEqual(self.gate("check"), light_gate.EXIT_BLOCKED)
        self.feed('{"seq":4,"up":4000,"raw":720,"lux":600.0,"st":"OK","src":"sensor"}')
        data = json.loads((self.log / "latest.json").read_text())
        data["recv_ts"] = time.time() - 60
        (self.log / "latest.json").write_text(json.dumps(data))
        self.assertEqual(self.gate("check"), light_gate.EXIT_NO_DATA)


if __name__ == "__main__":
    unittest.main()
