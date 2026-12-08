// 在電腦上編譯 distance_station.ino，以假 HC-SR04 模擬各種距離與故障。
// 軟體模擬，不可當作硬體實測。
#include "Arduino.h"

unsigned long g_millis = 0;
unsigned long g_micros = 0;
int g_pins[64] = {0};
FakeSerial Serial;

// 假 HC-SR04：Trig 下降緣後 200 µs Echo 變 HIGH，持續 cm*58 µs
struct { bool connected = true; float cm = 50; unsigned long trigFall = 0; bool armed = false; } g_hc;
void digitalWrite(int pin, int v) {
  if (pin == 2 && g_pins[2] == 1 && v == 0) { g_hc.trigFall = g_micros; g_hc.armed = true; }
  g_pins[pin] = v;
}
int digitalRead(int pin) {
  g_micros += 1;  // 每次讀取消耗 1 µs
  if (pin != 1 || !g_hc.connected || !g_hc.armed) return 0;
  unsigned long t = g_micros - g_hc.trigFall;
  unsigned long w = (unsigned long)(g_hc.cm * 58.0f);
  return (t >= 200 && t < 200 + w) ? 1 : 0;
}

// 與 Arduino pulseIn 相同語意：等待脈衝開始、量測寬度，逾時回傳 0
unsigned long pulseIn(int pin, int state, unsigned long timeout) {
  unsigned long t0 = g_micros;
  while (digitalRead(pin) == state) if (g_micros - t0 > timeout) return 0;
  while (digitalRead(pin) != state) if (g_micros - t0 > timeout) return 0;
  unsigned long r = g_micros;
  while (digitalRead(pin) == state) if (g_micros - t0 > timeout) return 0;
  return g_micros - r;
}
#define LED_G 20
#define LED_B 21
#include "../../firmware/distance_station/distance_station.ino"

static int failures = 0;
static std::string lastJson() {
  const std::string &o = Serial.out;
  size_t e = o.rfind("{\"seq\"");
  return e == std::string::npos ? "" : o.substr(e, o.find('\n', e) - e);
}
static void runFor(unsigned long ms) {
  unsigned long until = g_millis + ms;
  while (g_millis < until) { loop(); g_millis += 10; g_micros += 10000; }
}
static void expect(const char *id, const char *st, int ok, int warn) {
  std::string j = lastJson();
  bool pass = j.find(std::string("\"st\":\"") + st + "\"") != std::string::npos &&
              g_pins[LED_G] == ok && (warn < 0 || g_pins[LED_B] == warn);
  printf("%s %-5s want=%-5s %s\n", pass ? "PASS" : "FAIL", id, st, j.c_str());
  if (!pass) failures++;
}

int main() {
  setup();
  g_hc.cm = 50;  runFor(2000);  expect("OK",    "OK", 1, 0);
  g_hc.cm = 15;  runFor(2500);  expect("NEAR",  "NEAR", 0, 1);
  g_hc.cm = 180; runFor(2500);  expect("FAR",   "FAR", 0, 1);
  g_hc.cm = 650; runFor(2500);  expect("NOOBJ", "FAR", 0, 1);
  g_hc.connected = false; runFor(1000); expect("ERR", "ERROR", 0, -1);
  g_hc.connected = true; g_hc.cm = 60; runFor(1000); expect("RECOV", "OK", 1, 0);
  Serial.in = "inject 30\n";  runFor(1000); expect("B30",  "OK", 1, 0);
  Serial.in = "inject 100\n"; runFor(1000); expect("B100", "OK", 1, 0);
  Serial.in = "inject 29.9\n"; runFor(1000); expect("B29",  "NEAR", 0, 1);
  Serial.in = "inject off\n"; runFor(1500); expect("OFF",  "OK", 1, 0);
  printf("%s: %d failure(s)\n", failures ? "FAILED" : "ALL PASS", failures);
  return failures ? 1 : 0;
}
