// 在電腦上編譯真正的 light_station.ino，並以假 BH1750 模擬測試計畫 H02–H07。
// 這是軟體模擬，不可填入 hardware/test-results-template.csv 當作實測。
#include "Arduino.h"
#include "Wire.h"

unsigned long g_millis = 0;
int g_pins[64] = {0};
unsigned long g_micros = 0;
void digitalWrite(int pin, int v) { g_pins[pin] = v; }
int digitalRead(int pin) { return g_pins[pin]; }
unsigned long pulseIn(int, int, unsigned long) { return 0; }
FakeSerial Serial;
FakeWire Wire;
FakeBH1750 g_bh;

#include "../../firmware/light_station/light_station.ino"

static int failures = 0;

static std::string lastJson() {
  const std::string &o = Serial.out;
  size_t end = o.size();
  while (end > 0) {
    size_t start = o.rfind('\n', end - 2);
    start = (start == std::string::npos) ? 0 : start + 1;
    std::string line = o.substr(start, end - start);
    if (!line.empty() && line[0] == '{') {
      if (line.back() == '\n') line.pop_back();
      return line;
    }
    if (start == 0) break;
    end = start;
  }
  return "";
}

static void runFor(unsigned long ms) {
  unsigned long until = g_millis + ms;
  while (g_millis < until) { loop(); g_millis += 10; }
}

static void expect(const char *id, const char *wantState, int green, int redSolid) {
  std::string j = lastJson();
  std::string needle = std::string("\"st\":\"") + wantState + "\"";
  bool ok = j.find(needle) != std::string::npos && g_pins[PIN_LED_GREEN] == green;
  if (redSolid >= 0) ok = ok && g_pins[PIN_LED_RED] == redSolid;
  printf("%s %-4s want=%-6s green=%d red=%d  %s\n", ok ? "PASS" : "FAIL", id, wantState,
         g_pins[PIN_LED_GREEN], g_pins[PIN_LED_RED], j.c_str());
  if (!ok) failures++;
}

static void expectContains(const char *id, const char *needle) {
  std::string j = lastJson();
  bool ok = j.find(needle) != std::string::npos;
  printf("%s %-4s contains %-22s %s\n", ok ? "PASS" : "FAIL", id, needle, j.c_str());
  if (!ok) failures++;
}

int main() {
  setup();

  g_bh.lux = 600; runFor(3500);
  expect("H03", "OK", 1, 0);

  g_bh.lux = 50; runFor(4500);          // 去抖動需連續 3 筆
  expect("H02", "DARK", 0, 1);

  g_bh.lux = 8000; runFor(4500);
  expect("H04", "BRIGHT", 0, 1);

  g_bh.connected = false; runFor(1500);  // 拔掉 SDA
  expect("H05", "ERROR", 0, -1);         // 紅燈閃爍，不檢查瞬間值
  expectContains("H05", "\"lux\":null");

  g_bh.connected = true; g_bh.lux = 700; runFor(2500);  // 重新接線
  expect("H07", "OK", 1, 0);

  g_bh.floating = true; runFor(1500);
  expectContains("BUS", "suspect_bus_float");
  g_bh.floating = false; runFor(2500);

  Serial.in = "inject 200\n"; runFor(1500);
  expect("H06a", "OK", 1, 0);
  expectContains("H06a", "\"src\":\"inject\"");
  Serial.in = "inject 2000\n"; runFor(1500);
  expect("H06b", "OK", 1, 0);
  Serial.in = "inject 199.9\n"; runFor(1500);
  expect("H06c", "DARK", 0, 1);
  Serial.in = "inject 2000.1\n"; runFor(1500);
  expect("H06d", "BRIGHT", 0, 1);
  Serial.in = "inject off\n"; runFor(2500);
  expectContains("INJ", "\"src\":\"sensor\"");

  // 門檻附近抖動：單筆跨界不應改變狀態
  g_bh.lux = 600; runFor(4500);
  g_bh.lux = 150; runFor(1000);
  g_bh.lux = 600; runFor(1000);
  expect("DEB", "OK", 1, 0);

  printf("%s: %d failure(s)\n", failures ? "FAILED" : "ALL PASS", failures);
  return failures ? 1 : 0;
}
