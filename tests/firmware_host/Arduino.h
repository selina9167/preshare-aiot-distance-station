// 主機端最小 Arduino API 替身：只為了在電腦上編譯並模擬 light_station.ino。
// 這不是 Ameba SDK，通過模擬不代表已在 AMB82 MINI 上板驗證。
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
#define LED_BUILTIN 13
#define HEX 16

extern unsigned long g_millis;
extern int g_pins[64];
inline unsigned long millis() { return g_millis; }
inline void delay(unsigned long ms) { g_millis += ms; }
inline void pinMode(int, int) {}
extern unsigned long g_micros;
inline unsigned long micros() { return g_micros; }
inline void delayMicroseconds(unsigned int us) { g_micros += us; }
void digitalWrite(int pin, int v);
int digitalRead(int pin);
unsigned long pulseIn(int pin, int state, unsigned long timeout);

class FakeSerial {
 public:
  std::string out, in;
  void begin(unsigned long) {}
  int available() { return (int)in.size(); }
  int read() { if (in.empty()) return -1; int c = (unsigned char)in[0]; in.erase(0, 1); return c; }
  void print(const char *s) { out += s; }
  void print(int v) { out += std::to_string(v); }
  void print(int v, int base) { char b[16]; snprintf(b, sizeof b, base == HEX ? "%X" : "%d", v); out += b; }
  void println(const char *s) { out += s; out += "\n"; }
  void println(int v) { out += std::to_string(v); out += "\n"; }
  void println() { out += "\n"; }
};
extern FakeSerial Serial;
